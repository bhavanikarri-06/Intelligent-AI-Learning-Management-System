(function (root) {
  function createTutorRequest(mode, values) {
    let endpoint;
    if (mode === "general") {
      endpoint = "/api/tutor";
    } else if (mode === "pdf") {
      endpoint = "/api/rag/chat";
    } else {
      return null;
    }

    return {
      endpoint,
      body: {
        subject: values.subject.trim(),
        question: values.question.trim(),
        skill_level: values.skill_level,
      },
    };
  }

  const api = Object.freeze({ createTutorRequest });
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.StudyPilotTutorRouting = api;
  }
})(globalThis);
