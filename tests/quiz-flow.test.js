const assert = require("node:assert/strict");
const test = require("node:test");

const {
  calculateQuizResults,
  validateQuizResponse,
} = require("../frontend/quiz-flow.js");

function makeQuestions(count) {
  return Array.from({ length: count }, (_, index) => ({
    question: `Question ${index + 1}?`,
    options: ["Option A", "Option B", "Option C", "Option D"],
    correct_answer: index % 4,
    explanation: `Explanation ${index + 1}.`,
  }));
}

test("validates the generated quiz response shape and requested count", () => {
  const questions = makeQuestions(5);

  assert.equal(validateQuizResponse({ questions }, 5).length, 5);
  assert.throws(
    () => validateQuizResponse({ questions: questions.slice(0, 4) }, 5),
    /response was invalid/,
  );
  assert.throws(
    () => validateQuizResponse({
      questions: [
        { ...questions[0], options: ["Same", "Same", "C", "D"] },
        ...questions.slice(1),
      ],
    }, 5),
    /response was invalid/,
  );
});

test("scores correct and incorrect answers as a percentage", () => {
  const questions = makeQuestions(5);
  const result = calculateQuizResults(questions, [0, 0, 1, 3, 1]);

  assert.deepEqual(result, {
    totalQuestions: 5,
    correctAnswers: 2,
    incorrectAnswers: 3,
    percentage: 40,
  });
});

test("rejects quiz submission with unanswered questions", () => {
  assert.throws(
    () => calculateQuizResults(makeQuestions(5), [0, 1, null, 3, 0]),
    /Answer question 3/,
  );
});
