const assert = require("node:assert/strict");
const test = require("node:test");

const { createTutorRequest } = require("../frontend/tutor-routing.js");
const { renderTutorResponse } = require("../frontend/tutor-response.js");

test("general mode targets the general tutor endpoint", () => {
  assert.deepEqual(
    createTutorRequest("general", {
      subject: " Biology ",
      question: " What is a cell? ",
      skill_level: "Beginner",
    }),
    {
      endpoint: "/api/tutor",
      body: {
        subject: "Biology",
        question: "What is a cell?",
        skill_level: "Beginner",
      },
    },
  );
});

test("PDF mode targets RAG with the tutor request fields", () => {
  assert.deepEqual(
    createTutorRequest("pdf", {
      subject: " Biology ",
      question: " What is a cell? ",
      skill_level: "Beginner",
    }),
    {
      endpoint: "/api/rag/chat",
      body: {
        subject: "Biology",
        question: "What is a cell?",
        skill_level: "Beginner",
      },
    },
  );
});

test("unsupported tutor mode has no endpoint", () => {
  assert.equal(
    createTutorRequest("unknown", {
      subject: "Biology",
      question: "What is a cell?",
      skill_level: "Beginner",
    }),
    null,
  );
});

test("PDF tutor renders the RAG answer and its PDF source", () => {
  const elements = {
    answer: { hidden: true },
    answerText: { textContent: "" },
    sourcesSection: { hidden: true },
    sources: createElementList(),
    noSources: { hidden: false },
  };
  const ragResponse = {
    answer: "querySelectorAll() returns all matching elements as a NodeList.",
    sources: [
      {
        filename: "DOM_Notes_Part1.pdf",
        page_number: 6,
        passage: "Use querySelectorAll() to select every element matching a CSS selector.",
      },
    ],
  };

  renderTutorResponse(ragResponse, true, elements, createMockElement);

  assert.equal(elements.answer.hidden, false);
  assert.equal(
    elements.answerText.textContent,
    "querySelectorAll() returns all matching elements as a NodeList.",
  );
  assert.equal(elements.sourcesSection.hidden, false);
  assert.equal(elements.noSources.hidden, true);
  assert.equal(elements.sources.children.length, 1);
  assert.deepEqual(elements.sources.children[0].children.map((child) => child.textContent), [
    "DOM_Notes_Part1.pdf · Page 6",
    "Use querySelectorAll() to select every element matching a CSS selector.",
  ]);
});

function createElementList() {
  return {
    children: [],
    replaceChildren() {
      this.children = [];
    },
    append(element) {
      this.children.push(element);
    },
  };
}

function createMockElement() {
  return {
    children: [],
    textContent: "",
    append(...elements) {
      this.children.push(...elements);
    },
  };
}
