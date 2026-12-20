const planDialog = document.querySelector("#planDialog");
const planForm = document.querySelector("#planForm");
const tutorDialog = document.querySelector("#tutorDialog");
const tutorForm = document.querySelector("#tutorForm");
const toast = document.querySelector("#toast");
const pdfInput = document.querySelector("#pdfInput");

const pdfUploadButton = document.querySelector("#uploadPdfButton");


let uploadedPdfData = null;

const generateSmartNotesButton = document.querySelector(
  "#generateSmartNotesButton"
);



const smartNotesMessage = document.querySelector("#smartNotesMessage");
const smartNotesResult = document.querySelector("#smartNotesResult");

const smartNotesContent = document.querySelector("#smartNotesContent");
const flashcardForm = document.querySelector("#flashcardForm");
const flashcardTopic = document.querySelector("#flashcardTopic");
const flashcardResults = document.querySelector("#flashcardResults");
const flashcardList = document.querySelector("#flashcardList");
const flashcardMessage = document.querySelector("#flashcardMessage");
const generateFlashcardsButton = document.querySelector(
  "#generateFlashcardsButton"
);

const pdfUploadMessage = document.querySelector("#pdfUploadMessage");
const pdfUploadLoading = document.querySelector("#pdfUploadLoading");
const pdfUploadResult = document.querySelector("#pdfUploadResult");
const quizForm = document.querySelector("#quizForm");
const quizSetup = document.querySelector("#quizSetup");
const quizTake = document.querySelector("#quizTake");
const quizResults = document.querySelector("#quizResults");
const quizMessage = document.querySelector("#quizMessage");
const quizAnswerMessage = document.querySelector("#quizAnswerMessage");
const quizOptions = document.querySelector("#quizOptions");
const progressLoadStatus = document.querySelector("#progressLoadStatus");
const progressError = document.querySelector("#progressError");
const progressEmptyState = document.querySelector("#progressEmptyState");
const progressAnalytics = document.querySelector("#progressAnalytics");
const recentActivityPanel = document.querySelector("#recentActivityPanel");
const quizHistoryPanel = document.querySelector("#quizHistoryPanel");
const MAX_PDF_SIZE_BYTES = 10 * 1024 * 1024;
let toastTimer;
let currentQuiz = null;
let quizAnswers = [];
let currentQuizQuestion = 0;
let currentQuizAttemptId = null;
let currentQuizDetails = null;
let quizResultSaved = false;
let quizSubmissionPending = false;
let progressRefreshVersion = 0;

function updateCalendarLabels() {
  const today = new Date();
  document.querySelector("#currentDate").textContent =
    new Intl.DateTimeFormat("en-US", {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    }).format(today).toUpperCase();

  const isoDate = new Date(Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()));
  const dayOfWeek = isoDate.getUTCDay() || 7;
  isoDate.setUTCDate(isoDate.getUTCDate() + 4 - dayOfWeek);
  const yearStart = new Date(Date.UTC(isoDate.getUTCFullYear(), 0, 1));
  const weekNumber = Math.ceil(((isoDate - yearStart) / 86400000 + 1) / 7);
  document.querySelector("#weekNumber").textContent = String(weekNumber);

  const monday = new Date(today);
  monday.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  document.querySelectorAll("[data-day-offset]").forEach((dayElement) => {
    const date = new Date(monday);
    date.setDate(monday.getDate() + Number(dayElement.dataset.dayOffset));
    dayElement.textContent = String(date.getDate());
  });
  document.querySelectorAll("[data-weekday-offset]").forEach((dayElement) => {
    const date = new Date(monday);
    date.setDate(monday.getDate() + Number(dayElement.dataset.weekdayOffset));
    dayElement.textContent = new Intl.DateTimeFormat("en-US", { weekday: "short" })
      .format(date)
      .toUpperCase();
  });
}

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.setAttribute("role", isError ? "alert" : "status");
  toast.classList.add("is-visible");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove("is-visible"), 3200);
}

async function postJson(path, payload) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error("Cannot reach the StudyPilot API. Open the dashboard through the local FastAPI server.");
  }

  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error("The StudyPilot API returned an invalid response.");
  }

  if (!response.ok) {
    const validationMessages = Array.isArray(result.detail)
      ? result.detail
        .map((item) => (item && typeof item.msg === "string" ? item.msg : ""))
        .filter(Boolean)
        .join(" ")
      : "";
    const detail = typeof result.detail === "string"
      ? result.detail
      : validationMessages || "Please check your input and try again.";
    throw new Error(detail);
  }
  return result;
}

async function getJson(path) {
  let response;
  try {
    response = await fetch(path);
  } catch {
    throw new Error("Cannot reach the StudyPilot API. Open the dashboard through the local FastAPI server.");
  }

  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error("The StudyPilot API returned an invalid response.");
  }

  if (!response.ok) {
    const detail = typeof result.detail === "string"
      ? result.detail
      : "Progress data could not be loaded. Please try again.";
    throw new Error(detail);
  }
  return result;
}

updateCalendarLabels();

function openPlanDialog() {
  planDialog.showModal();
  document.querySelector("#subjectInput").focus();
}

document.querySelectorAll("[data-open-plan]").forEach((button) => {
  button.addEventListener("click", openPlanDialog);
});

document.querySelectorAll("[data-close-dialog]").forEach((button) => {
  button.addEventListener("click", () => planDialog.close());
});

planDialog.addEventListener("click", (event) => {
  if (event.target === planDialog) planDialog.close();
});

planForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submitStudyPlan();
});

async function submitStudyPlan() {
  if (!planForm.reportValidity()) return;
  const formData = new FormData(planForm);
  const subject = String(formData.get("subject")).trim();
  const submitButton = planForm.querySelector('button[type="submit"]');
  const originalLabel = submitButton.innerHTML;
  submitButton.disabled = true;
  submitButton.classList.add("button-loading");
  submitButton.setAttribute("aria-busy", "true");
  submitButton.textContent = "Generating plan...";

  try {
    const result = await postJson("/api/planner", {
      subject,
      skill_level: String(formData.get("level")),
      available_minutes: Number(formData.get("time")),
    });
    document.querySelector("#draftTitle").textContent = `${result.subject} study plan`;
    document.querySelector("#draftDetails").textContent = result.plan;
    document.querySelector("#planDraft").hidden = false;
    planDialog.close();
    planForm.reset();
    navigateToPage("planner");
    showToast("Your AI study plan is ready.");
    document.querySelector("#planDraft").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    showToast(
      error instanceof Error ? error.message : "The study plan could not be generated.",
      true,
    );
  } finally {
    submitButton.disabled = false;
    submitButton.classList.remove("button-loading");
    submitButton.removeAttribute("aria-busy");
    submitButton.innerHTML = originalLabel;
  }
}

document.querySelectorAll("[data-open-tutor]").forEach((button) => {
  button.addEventListener("click", () => {
    tutorDialog.showModal();
    document.querySelector("#tutorSubject").focus();
  });
});

document.querySelectorAll("[data-close-tutor]").forEach((button) => {
  button.addEventListener("click", () => tutorDialog.close());
});

tutorDialog.addEventListener("click", (event) => {
  if (event.target === tutorDialog) tutorDialog.close();
});

tutorForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submitTutorQuestion();
});

async function submitTutorQuestion() {
  if (!tutorForm.reportValidity()) return;
  const formData = new FormData(tutorForm);
  const tutorMode = document.querySelector("#tutorMode").value;
  const tutorRequest = StudyPilotTutorRouting.createTutorRequest(tutorMode, {
    subject: String(formData.get("subject")),
    question: String(formData.get("question")),
    skill_level: String(formData.get("level")),
  });
  if (!tutorRequest) {
    showToast("Choose a valid tutor mode.", true);
    return;
  }
  const isPdfTutor = tutorRequest.endpoint === "/api/rag/chat";

  const submitButton = tutorForm.querySelector('button[type="submit"]');
  const originalLabel = submitButton.innerHTML;
  submitButton.disabled = true;
  submitButton.classList.add("button-loading");
  submitButton.setAttribute("aria-busy", "true");
  submitButton.textContent = "Tutor is thinking...";
  const answer = document.querySelector("#tutorAnswer");
  const answerText = document.querySelector("#tutorAnswerText");
  const sourcesSection = document.querySelector("#tutorSourcesSection");
  const sourceList = document.querySelector("#tutorSources");
  const noSources = document.querySelector("#tutorNoSources");
  answer.hidden = true;
  answerText.textContent = "";
  sourcesSection.hidden = true;
  sourceList.replaceChildren();
  noSources.hidden = true;

  try {
    const result = await postJson(tutorRequest.endpoint, tutorRequest.body);
    console.log("PDF TUTOR RESULT:", result);
    StudyPilotTutorResponse.renderTutorResponse(
      result,
      isPdfTutor,
      { answer, answerText, sourcesSection, sources: sourceList, noSources },
      (tagName) => document.createElement(tagName),
    );
  } catch (error) {
    showToast(
      error instanceof Error ? error.message : "The tutor could not answer right now.",
      true,
    );
  } finally {
    submitButton.disabled = false;
    submitButton.classList.remove("button-loading");
    submitButton.removeAttribute("aria-busy");
    submitButton.innerHTML = originalLabel;
  }
}

document.querySelectorAll("[data-open-upload]").forEach((button) => {
  button.addEventListener("click", () => pdfInput.click());
});

function showPdfUploadMessage(message, isError = false) {
  pdfUploadMessage.textContent = message;
  pdfUploadMessage.classList.toggle("is-error", isError);
  pdfUploadMessage.setAttribute("role", isError ? "alert" : "status");
  pdfUploadMessage.hidden = false;
}

function resetPdfOutputDetails() {
  document.querySelector("#pdfPageTexts").replaceChildren();
  document.querySelector("#pdfChunkDetails").replaceChildren();
}

pdfInput.addEventListener("change", () => {
  const file = pdfInput.files && pdfInput.files[0];
  pdfUploadResult.hidden = true;
  resetPdfOutputDetails();
  pdfUploadMessage.hidden = true;
  document.querySelector("#libraryStatus").textContent = "No files added yet";

  if (!file) {
    pdfUploadButton.disabled = true;
    document.querySelector("#selectedPdfName").textContent = "No file selected";
    return;
  }

  document.querySelector("#selectedPdfName").textContent = file.name;
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    pdfInput.value = "";
    pdfUploadButton.disabled = true;
    document.querySelector("#selectedPdfName").textContent = "No valid PDF selected";
    showPdfUploadMessage("Choose a file with a .pdf extension.", true);
    return;
  }
  if (file.size > MAX_PDF_SIZE_BYTES) {
    pdfInput.value = "";
    pdfUploadButton.disabled = true;
    document.querySelector("#selectedPdfName").textContent = "No valid PDF selected";
    showPdfUploadMessage("The PDF exceeds the 10 MB upload limit.", true);
    return;
  }

  document.querySelector("#libraryStatus").textContent = file.name;
  pdfUploadButton.disabled = false;
});

pdfUploadButton.addEventListener("click", async () => {
  const file = pdfInput.files && pdfInput.files[0];
  if (!file) {
    showPdfUploadMessage("Choose a PDF file before uploading.", true);
    return;
  }

  const originalLabel = pdfUploadButton.textContent;
  pdfUploadButton.disabled = true;
  pdfUploadButton.classList.add("button-loading");
  pdfUploadButton.setAttribute("aria-busy", "true");
  pdfUploadButton.textContent = "Uploading PDF...";
  pdfUploadLoading.hidden = false;
  pdfUploadMessage.hidden = true;
  pdfUploadResult.hidden = true;

  try {
    const formData = new FormData();
    formData.append("file", file, file.name);
    const response = await fetch("/api/upload-pdf", {
      method: "POST",
      body: formData,
    });

    let result;
    try {
      result = await response.json();
    } catch {
      throw new Error("The StudyPilot API returned an invalid response.");
    }

    if (!response.ok) {
      throw new Error(
        typeof result.detail === "string"
          ? result.detail
          : "The PDF could not be uploaded.",
      );
    }

    if (
      typeof result.filename !== "string"
      || !Number.isInteger(result.total_pages)
      || typeof result.extracted_text !== "string"
      || !Array.isArray(result.pages)
      || !Number.isInteger(result.total_chunks)
      || !Array.isArray(result.chunks)
      || result.total_chunks !== result.chunks.length
      || result.pages.some(
        (page) => !page
          || !Number.isInteger(page.page_number)
          || typeof page.text !== "string",
      )
      || result.chunks.some(
        (chunk) => !chunk
          || typeof chunk.chunk_id !== "string"
          || typeof chunk.filename !== "string"
          || !Number.isInteger(chunk.page_number)
          || typeof chunk.chunk_text !== "string"
          || !chunk.chunk_text.trim(),
      )
    ) {
      throw new Error("The StudyPilot API returned an invalid PDF result.");
    }

    document.querySelector("#uploadedPdfFilename").textContent = result.filename;
    document.querySelector("#uploadedPdfPageCount").textContent = String(result.total_pages);
    document.querySelector("#uploadedPdfChunkCount").textContent = String(result.total_chunks);
    document.querySelector("#pdfExtractedText").textContent = result.extracted_text;
    const pageTextContainer = document.querySelector("#pdfPageTexts");
    pageTextContainer.replaceChildren();
    result.pages.forEach((page) => {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      const pageText = document.createElement("pre");
      summary.textContent = `Page ${page.page_number}`;
      pageText.textContent = page.text || "No text found on this page.";
      details.append(summary, pageText);
      pageTextContainer.append(details);
    });
    const chunkContainer = document.querySelector("#pdfChunkDetails");
    chunkContainer.replaceChildren();
    result.chunks.forEach((chunk, index) => {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      const source = document.createElement("p");
      const chunkText = document.createElement("pre");
      summary.textContent = `Chunk ${index + 1} · ${chunk.chunk_id}`;
      source.textContent = `${chunk.filename} · Page ${chunk.page_number}`;
      chunkText.textContent = chunk.chunk_text;
      details.append(summary, source, chunkText);
      chunkContainer.append(details);
    });

    pdfUploadResult.hidden = false;
    uploadedPdfData = {
    filename: result.filename,
    extracted_text: result.extracted_text,
  };

generateSmartNotesButton.disabled = !result.extracted_text.trim();
smartNotesResult.hidden = true;
smartNotesMessage.hidden = true;
    document.querySelector("#libraryStatus").textContent = result.filename;
    document.querySelector("#selectedPdfName").textContent = result.filename;
    showPdfUploadMessage(
      `${result.filename} uploaded successfully. Extracted ${result.total_pages} page(s) and created ${result.total_chunks} chunk(s).`,
    );
    pdfInput.value = "";
  } catch (error) {
    showPdfUploadMessage(
      error instanceof Error ? error.message : "The PDF could not be uploaded.",
      true,
    );
  } finally {
    pdfUploadButton.classList.remove("button-loading");
    pdfUploadButton.removeAttribute("aria-busy");
    pdfUploadButton.textContent = originalLabel;
    pdfUploadButton.disabled = !(pdfInput.files && pdfInput.files[0]);
    pdfUploadLoading.hidden = true;
  }
});

document.querySelectorAll("[data-coming-soon]").forEach((button) => {
  button.addEventListener("click", () => {
    showToast(`${button.dataset.comingSoon} is Coming Soon.`);
  });
});

document.querySelectorAll("[data-open-quiz]").forEach((button) => {
  button.addEventListener("click", () => navigateToPage("quizzes"));
});

quizForm.addEventListener("submit", (event) => {
  event.preventDefault();
  generateQuiz();
});

quizOptions.addEventListener("change", (event) => {
  if (!(event.target instanceof HTMLInputElement) || event.target.name !== "quiz-answer") {
    return;
  }
  quizAnswers[currentQuizQuestion] = Number(event.target.value);
  quizAnswerMessage.hidden = true;
});

document.querySelector("#quizPrevious").addEventListener("click", () => {
  if (currentQuizQuestion > 0) {
    currentQuizQuestion -= 1;
    renderQuizQuestion();
  }
});

document.querySelector("#quizNext").addEventListener("click", () => {
  if (currentQuiz && currentQuizQuestion < currentQuiz.length - 1) {
    currentQuizQuestion += 1;
    renderQuizQuestion();
  }
});

document.querySelector("#quizSubmit").addEventListener("click", submitQuiz);
document.querySelector("#quizRetake").addEventListener("click", retakeQuiz);
document.querySelector("#quizNew").addEventListener("click", startNewQuiz);

async function generateQuiz() {
  if (!quizForm.reportValidity()) return;

  const formData = new FormData(quizForm);
  const questionCount = Number(formData.get("question_count"));
  const subject = String(formData.get("subject")).trim();
  const skillLevel = String(formData.get("skill_level"));
  const submitButton = document.querySelector("#quizGenerateButton");
  const originalLabel = submitButton.innerHTML;
  submitButton.disabled = true;
  submitButton.classList.add("button-loading");
  submitButton.setAttribute("aria-busy", "true");
  submitButton.textContent = "Generating quiz...";
  showQuizMessage(quizMessage, "Gemini is preparing your questions.");

  try {
    const result = await postJson("/api/quiz/generate", {
      subject,
      skill_level: skillLevel,
      question_count: questionCount,
    });
    currentQuiz = StudyPilotQuizFlow.validateQuizResponse(result, questionCount);
    quizAnswers = Array(currentQuiz.length).fill(null);
    currentQuizQuestion = 0;
    currentQuizAttemptId = crypto.randomUUID();
    currentQuizDetails = { subject, skill_level: skillLevel };
    quizResultSaved = false;
    quizSubmissionPending = false;
    quizSetup.hidden = true;
    quizResults.hidden = true;
    quizTake.hidden = false;
    quizAnswerMessage.hidden = true;
    renderQuizQuestion();
  } catch (error) {
    showQuizMessage(
      quizMessage,
      error instanceof Error ? error.message : "The quiz could not be generated.",
      true,
    );
  } finally {
    submitButton.disabled = false;
    submitButton.classList.remove("button-loading");
    submitButton.removeAttribute("aria-busy");
    submitButton.innerHTML = originalLabel;
  }
}

function showQuizMessage(element, message, isError = false) {
  element.textContent = message;
  element.classList.toggle("is-error", isError);
  element.setAttribute("role", isError ? "alert" : "status");
  element.hidden = false;
}

function renderQuizQuestion() {
  const question = currentQuiz[currentQuizQuestion];
  const questionNumber = currentQuizQuestion + 1;
  document.querySelector("#quizQuestionCounter").textContent =
    `QUESTION ${questionNumber} OF ${currentQuiz.length}`;
  document.querySelector("#quizProgress").max = currentQuiz.length;
  document.querySelector("#quizProgress").value = questionNumber;
  document.querySelector("#quizQuestionText").textContent = question.question;
  document.querySelector("#quizPrevious").disabled =
    quizSubmissionPending || currentQuizQuestion === 0;
  document.querySelector("#quizNext").disabled = quizSubmissionPending;
  quizOptions.disabled = quizSubmissionPending;
  document.querySelector("#quizNext").hidden = questionNumber === currentQuiz.length;

  const legend = quizOptions.querySelector("legend");
  quizOptions.replaceChildren(legend);
  question.options.forEach((option, optionIndex) => {
    const label = document.createElement("label");
    const input = document.createElement("input");
    const optionText = document.createElement("span");
    label.className = "quiz-option";
    input.type = "radio";
    input.name = "quiz-answer";
    input.value = String(optionIndex);
    input.checked = quizAnswers[currentQuizQuestion] === optionIndex;
    optionText.className = "quiz-option-text";
    optionText.textContent = option;
    label.append(input, optionText);
    quizOptions.append(label);
  });
}

async function submitQuiz() {
  if (!currentQuiz || quizResultSaved) return;

  let score;
  try {
    score = StudyPilotQuizFlow.calculateQuizResults(currentQuiz, quizAnswers);
  } catch (error) {
    showQuizMessage(
      quizAnswerMessage,
      error instanceof Error ? error.message : "Answer every question before submitting.",
      true,
    );
    return;
  }

  quizSubmissionPending = true;
  quizOptions.disabled = true;
  document.querySelector("#quizPrevious").disabled = true;
  document.querySelector("#quizNext").disabled = true;
  const submitButton = document.querySelector("#quizSubmit");
  submitButton.disabled = true;
  submitButton.setAttribute("aria-busy", "true");
  showQuizMessage(quizAnswerMessage, "Saving your completed quiz...");
  try {
    await postJson("/api/progress/results", {
      attempt_id: currentQuizAttemptId,
      subject: currentQuizDetails.subject,
      skill_level: currentQuizDetails.skill_level,
      total_questions: score.totalQuestions,
      correct_answers: score.correctAnswers,
    });
    quizResultSaved = true;
    quizAnswerMessage.hidden = true;
    renderQuizResults(score);
    void refreshProgressDashboard();
  } catch (error) {
    showQuizMessage(
      quizAnswerMessage,
      `The quiz is complete, but its result could not be saved. ${error instanceof Error ? error.message : "Please try submitting again."}`,
      true,
    );
  } finally {
    submitButton.disabled = false;
    submitButton.removeAttribute("aria-busy");
  }
}

function renderQuizResults(score) {
  document.querySelector("#quizResultTotal").textContent = String(score.totalQuestions);
  document.querySelector("#quizResultCorrect").textContent = String(score.correctAnswers);
  document.querySelector("#quizResultIncorrect").textContent = String(score.incorrectAnswers);
  document.querySelector("#quizScore").textContent = `${score.percentage}%`;
  const reviewList = document.querySelector("#quizReviewList");
  reviewList.replaceChildren();
  currentQuiz.forEach((question, index) => {
    const isCorrect = quizAnswers[index] === question.correct_answer;
    const item = document.createElement("li");
    const title = document.createElement("h3");
    const outcome = document.createElement("p");
    const correctAnswer = document.createElement("p");
    const explanation = document.createElement("p");
    item.className = `quiz-review-item ${isCorrect ? "is-correct" : "is-incorrect"}`;
    title.textContent = `Question ${index + 1}: ${question.question}`;
    outcome.textContent = isCorrect
      ? `Your answer: ${question.options[quizAnswers[index]]} — Correct`
      : `Your answer: ${question.options[quizAnswers[index]]} — Incorrect`;
    correctAnswer.textContent =
      `Correct answer: ${question.options[question.correct_answer]}`;
    explanation.textContent = `Explanation: ${question.explanation}`;
    item.append(title, outcome, correctAnswer, explanation);
    reviewList.append(item);
  });

  quizTake.hidden = true;
  quizResults.hidden = false;
}

function retakeQuiz() {
  if (!currentQuiz) return;
  quizAnswers = Array(currentQuiz.length).fill(null);
  currentQuizQuestion = 0;
  currentQuizAttemptId = crypto.randomUUID();
  quizResultSaved = false;
  quizSubmissionPending = false;
  quizAnswerMessage.hidden = true;
  quizResults.hidden = true;
  quizTake.hidden = false;
  renderQuizQuestion();
}

function startNewQuiz() {
  currentQuiz = null;
  quizAnswers = [];
  currentQuizQuestion = 0;
  currentQuizAttemptId = null;
  currentQuizDetails = null;
  quizResultSaved = false;
  quizSubmissionPending = false;
  quizForm.reset();
  quizMessage.hidden = true;
  quizAnswerMessage.hidden = true;
  quizResults.hidden = true;
  quizTake.hidden = true;
  quizSetup.hidden = false;
  document.querySelector("#quizSubject").focus();
}

function formatQuizCompletedAt(value) {
  const completedAt = new Date(value);
  if (Number.isNaN(completedAt.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(completedAt);
}

function renderProgressDashboard(progress) {
  if (
    !progress
    || !progress.statistics
    || !Array.isArray(progress.history)
    || !Array.isArray(progress.performance_over_time)
    || !Array.isArray(progress.subject_performance)
    || !Array.isArray(progress.recent_activity)
  ) {
    throw new Error("The StudyPilot API returned invalid progress data.");
  }

  const statistics = progress.statistics;
  document.querySelector("#progressTotalQuizzes").textContent =
    String(statistics.total_quizzes_completed);
  document.querySelector("#progressTotalQuestions").textContent =
    String(statistics.total_questions_attempted);
  document.querySelector("#progressTotalCorrect").textContent =
    String(statistics.total_correct_answers);
  document.querySelector("#progressAccuracy").textContent =
    `${Number(statistics.accuracy_percentage).toFixed(1)}%`;
  document.querySelector("#progressAverageScore").textContent =
    `${Number(statistics.average_quiz_score).toFixed(1)}%`;

  const hasHistory = progress.history.length > 0;
  progressEmptyState.hidden = hasHistory;
  progressAnalytics.hidden = !hasHistory;
  recentActivityPanel.hidden = !hasHistory;
  quizHistoryPanel.hidden = !hasHistory;

  const performanceChart = document.querySelector("#performanceChart");
  performanceChart.replaceChildren();
  const performanceLabels = [];
  progress.performance_over_time.forEach((result, index) => {
    const column = document.createElement("div");
    const value = document.createElement("span");
    const bar = document.createElement("span");
    const label = document.createElement("span");
    column.className = "progress-chart-column";
    value.className = "progress-chart-value";
    bar.className = "progress-chart-bar";
    label.className = "progress-chart-label";
    value.textContent = `${result.score_percentage}%`;
    bar.style.setProperty(
      "--score-height",
      `${Math.max(0, Math.min(100, Number(result.score_percentage)))}%`,
    );
    label.textContent = `Q${index + 1}`;
    column.title = `${result.subject}: ${result.score_percentage}% · ${formatQuizCompletedAt(result.completed_at)}`;
    column.append(value, bar, label);
    performanceChart.append(column);
    performanceLabels.push(
      `${result.subject} ${result.score_percentage}% on ${formatQuizCompletedAt(result.completed_at)}`,
    );
  });
  performanceChart.setAttribute(
    "aria-label",
    `Quiz scores from oldest to newest: ${performanceLabels.join("; ")}`,
  );

  const subjectList = document.querySelector("#subjectPerformanceList");
  subjectList.replaceChildren();
  progress.subject_performance.forEach((subject) => {
    const row = document.createElement("div");
    const heading = document.createElement("div");
    const name = document.createElement("strong");
    const summary = document.createElement("span");
    const barTrack = document.createElement("div");
    const bar = document.createElement("span");
    row.className = "subject-performance-row";
    heading.className = "subject-performance-heading";
    name.textContent = subject.subject;
    summary.textContent = `${subject.accuracy_percentage.toFixed(1)}% · ${subject.quizzes_completed} quiz${subject.quizzes_completed === 1 ? "" : "zes"}`;
    barTrack.className = "subject-performance-track";
    barTrack.setAttribute("role", "progressbar");
    barTrack.setAttribute("aria-label", `${subject.subject} accuracy`);
    barTrack.setAttribute("aria-valuemin", "0");
    barTrack.setAttribute("aria-valuemax", "100");
    barTrack.setAttribute("aria-valuenow", String(subject.accuracy_percentage));
    bar.className = "subject-performance-bar";
    bar.style.width = `${Math.max(0, Math.min(100, subject.accuracy_percentage))}%`;
    heading.append(name, summary);
    barTrack.append(bar);
    row.append(heading, barTrack);
    subjectList.append(row);
  });

  const recentActivityList = document.querySelector("#recentActivityList");
  recentActivityList.replaceChildren();
  progress.recent_activity.forEach((result) => {
    const item = document.createElement("li");
    const details = document.createElement("div");
    const subject = document.createElement("strong");
    const summary = document.createElement("span");
    const score = document.createElement("strong");
    item.className = "recent-activity-item";
    details.className = "recent-activity-details";
    subject.textContent = result.subject;
    summary.textContent =
      `${result.skill_level} · ${result.correct_answers}/${result.total_questions} correct · ${formatQuizCompletedAt(result.completed_at)}`;
    score.className = "recent-activity-score";
    score.textContent = `${result.score_percentage}%`;
    details.append(subject, summary);
    item.append(details, score);
    recentActivityList.append(item);
  });

  const historyBody = document.querySelector("#quizHistoryBody");
  historyBody.replaceChildren();
  progress.history.forEach((result) => {
    const row = document.createElement("tr");
    const values = [
      result.subject,
      result.skill_level,
      String(result.total_questions),
      String(result.correct_answers),
      String(result.incorrect_answers),
      `${result.score_percentage}%`,
      formatQuizCompletedAt(result.completed_at),
    ];
    values.forEach((value) => {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    });
    historyBody.append(row);
  });

  progressLoadStatus.hidden = true;
  progressError.hidden = true;
}

async function refreshProgressDashboard() {
  const requestVersion = ++progressRefreshVersion;
  progressLoadStatus.textContent = "Loading quiz progress...";
  progressLoadStatus.hidden = false;
  progressError.hidden = true;
  try {
    const progress = await getJson("/api/progress");
    if (requestVersion !== progressRefreshVersion) return;
    renderProgressDashboard(progress);
  } catch (error) {
    if (requestVersion !== progressRefreshVersion) return;
    progressLoadStatus.hidden = true;
    progressError.textContent = error instanceof Error
      ? error.message
      : "Progress data could not be loaded. Please try again.";
    progressError.hidden = false;
  }
}

const pageViews = new Map(
  Array.from(document.querySelectorAll(".page-view"), (section) => [section.id, section]),
);
const sidebarLinks = document.querySelectorAll(".nav-list [data-nav]");

function updateCurrentPage() {
  let pageId = window.location.hash.slice(1) || "dashboard";
  if (!pageViews.has(pageId)) {
    pageId = "dashboard";
    window.history.replaceState(
      null,
      "",
      `${window.location.pathname}${window.location.search}#dashboard`,
    );
  }

  

  pageViews.forEach((section, id) => {
    const isActive = id === pageId;
    section.hidden = !isActive;
    section.classList.toggle("is-active", isActive);
  });

  sidebarLinks.forEach((link) => {
    const isActive = link.getAttribute("href") === `#${pageId}`;
    link.classList.toggle("is-active", isActive);
    if (isActive) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });

  document.querySelector("#currentPageTitle").textContent =
    pageViews.get(pageId).dataset.pageTitle;
  window.scrollTo(0, 0);
  if (pageId === "progress") {
    void refreshProgressDashboard();
  }
}

function navigateToPage(pageId) {
  if (!pageViews.has(pageId)) {
    throw new Error(`Unknown StudyPilot page: ${pageId}`);
  }
  if (window.location.hash === `#${pageId}`) {
    updateCurrentPage();
    return;
  }
  window.location.hash = pageId;
}

window.addEventListener("hashchange", updateCurrentPage);
updateCurrentPage();


document.addEventListener("click", async (event) => {
  const clickedButton = event.target.closest("#generateSmartNotesButton");
  if (!clickedButton) return;
  
    
  if (!uploadedPdfData) {
    smartNotesMessage.textContent = "Please upload a PDF first.";
    smartNotesMessage.hidden = false;
    return;
  }
  clickedButton.disabled = true;
  clickedButton.textContent = "Generating notes...";
  smartNotesMessage.hidden = true;
  smartNotesResult.hidden = true;

  try {
    const response = await fetch("/api/smart-notes", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        filename: uploadedPdfData.filename,
        extracted_text: uploadedPdfData.extracted_text,
        skill_level: "Beginner",
      }),
    });

    const result = await response.json();

    if (!response.ok) {
      throw new Error(result.detail || "Could not generate notes.");
    }

    smartNotesContent.innerHTML = DOMPurify.sanitize(
    marked.parse(result.notes)
    );
    smartNotesResult.hidden = false;
    smartNotesMessage.textContent = "Smart notes generated successfully!";
    smartNotesMessage.hidden = false;

  } catch (error) {
    smartNotesMessage.textContent =
      error instanceof Error ? error.message : "Something went wrong.";
    smartNotesMessage.hidden = false;

  } finally {
    clickedButton.disabled = false;
    clickedButton.textContent = "✨ Generate Smart Notes";
  }
});




if (flashcardForm) {
  flashcardForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const topic = flashcardTopic.value.trim();

    if (!topic) {
      showToast("Please enter a topic.", true);
      return;
    }

    generateFlashcardsButton.disabled = true;
    generateFlashcardsButton.textContent = "Generating...";

    flashcardMessage.hidden = false;
    flashcardMessage.textContent = "Creating your flashcards...";

    try {
      const result = await postJson("/api/flashcards/generate", {
        topic: topic,
        skill_level: "Beginner",
        card_count: 5
      });

      flashcardList.innerHTML = "";

      result.cards.forEach((card, index) => {
        const cardElement = document.createElement("article");
        cardElement.className = "flashcard-item";

        const question = document.createElement("h3");
        question.textContent = `Card ${index + 1}: ${card.front}`;

        const answer = document.createElement("p");
        answer.textContent = card.back;

        cardElement.append(question, answer);
        flashcardList.appendChild(cardElement);
      });

      flashcardResults.hidden = false;
      flashcardMessage.textContent = "Your flashcards are ready!";

    } catch (error) {
      flashcardMessage.textContent =
        error.message || "Unable to generate flashcards.";
    } finally {
      generateFlashcardsButton.disabled = false;
      generateFlashcardsButton.textContent = "Generate Flashcards →";
    }
  });
}