(function (root) {
  function renderTutorResponse(result, isPdfTutor, elements, createElement) {
    if (
      !result
      || typeof result.answer !== "string"
      || (
        isPdfTutor
        && (
          !Array.isArray(result.sources)
          || result.sources.some(
            (source) => !source
              || typeof source.filename !== "string"
              || !Number.isInteger(source.page_number)
              || source.page_number < 1
              || typeof source.passage !== "string"
              || !source.passage.trim(),
          )
        )
      )
    ) {
      throw new Error("The StudyPilot API returned an invalid tutor response.");
    }

    elements.answerText.innerHTML = marked.parse(result.answer);
    elements.sources.replaceChildren();
    const sources = isPdfTutor ? result.sources : [];
    sources.forEach((source) => {
      const item = createElement("li");
      const reference = createElement("strong");
      const passage = createElement("p");
      reference.textContent = `${source.filename} · Page ${source.page_number}`;
      passage.textContent = source.passage;
      item.append(reference, passage);
      elements.sources.append(item);
    });
    elements.sourcesSection.hidden = !isPdfTutor;
    elements.noSources.hidden = sources.length > 0;
    elements.answer.hidden = false;
  }

  const api = Object.freeze({ renderTutorResponse });
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.StudyPilotTutorResponse = api;
  }
})(globalThis);
