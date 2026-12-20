(function (root) {
  function validateQuizResponse(result, expectedCount) {
    if (
      !result
      || typeof result !== "object"
      || !Array.isArray(result.questions)
      || result.questions.length !== expectedCount
      || result.questions.some(
        (question) => !question
          || typeof question.question !== "string"
          || !question.question.trim()
          || !Array.isArray(question.options)
          || question.options.length !== 4
          || question.options.some(
            (option) => typeof option !== "string" || !option.trim(),
          )
          || new Set(question.options.map((option) => option.trim().toLowerCase())).size !== 4
          || !Number.isInteger(question.correct_answer)
          || question.correct_answer < 0
          || question.correct_answer > 3
          || typeof question.explanation !== "string"
          || !question.explanation.trim(),
      )
    ) {
      throw new Error("The generated quiz response was invalid. Please try again.");
    }

    return result.questions;
  }

  function calculateQuizResults(questions, answers) {
    if (
      !Array.isArray(questions)
      || questions.length === 0
      || !Array.isArray(answers)
      || answers.length !== questions.length
    ) {
      throw new Error("The quiz answers are incomplete.");
    }

    const unansweredIndex = answers.findIndex(
      (answer) => !Number.isInteger(answer) || answer < 0 || answer > 3,
    );
    if (unansweredIndex !== -1) {
      throw new Error(`Answer question ${unansweredIndex + 1} before submitting.`);
    }

    const correctAnswers = questions.reduce(
      (total, question, index) => total + Number(answers[index] === question.correct_answer),
      0,
    );
    return {
      totalQuestions: questions.length,
      correctAnswers,
      incorrectAnswers: questions.length - correctAnswers,
      percentage: Math.round((correctAnswers / questions.length) * 100),
    };
  }

  const api = Object.freeze({ validateQuizResponse, calculateQuizResults });
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.StudyPilotQuizFlow = api;
  }
})(globalThis);
