(() => {
  const form = document.querySelector("#finder-form");
  const query = document.querySelector("#finder-query");
  const submit = form.querySelector("button[type=submit]");
  const status = document.querySelector("#finder-status");
  const results = document.querySelector("#finder-results");
  const heading = document.querySelector("#finder-heading");
  const filters = document.querySelector("#finder-filters");
  const storyPanel = document.querySelector("#finder-story");
  const notes = document.querySelector("#finder-notes");
  const adjustments = document.querySelector("#finder-adjustments");
  const suggestions = document.querySelector("#finder-suggestions");
  const films = document.querySelector("#finder-films");
  const more = document.querySelector("#finder-more");
  const template = document.querySelector("#finder-film-template");
  let currentFilters = [];
  let currentStory = "";
  let currentNotes = [];
  let activeRequest;

  function button(label, action) {
    const item = document.createElement("button");
    item.type = "button";
    item.textContent = label;
    item.addEventListener("click", action);
    return item;
  }

  function listItem(text) {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }

  function showSource(card, selector, url, prefix) {
    const link = card.querySelector(selector);
    if (url?.startsWith(prefix)) {
      link.href = url;
      link.hidden = false;
    }
  }

  function displayCredits(card, film) {
    if (!film.credits?.length) return;
    const details = card.querySelector(".finder-credits");
    const list = details.querySelector("dl");
    for (const { label, names } of film.credits) {
      const role = document.createElement("dt");
      const people = document.createElement("dd");
      role.textContent = label;
      people.textContent = names.join(", ");
      list.append(role, people);
    }
    showSource(details, ".finder-credit-source", film.credit_source, "https://www.wikidata.org/wiki/");
    showSource(details, ".finder-supplement-source", film.supplemental_credit_source, "https://www.youtube.com/watch");
    details.hidden = false;
  }

  function filmCard(film) {
    const card = template.content.cloneNode(true);
    if (film.image) {
      const image = document.createElement("img");
      image.alt = "";
      image.loading = "lazy";
      image.addEventListener("error", () => image.remove(), { once: true });
      image.src = film.image;
      card.querySelector(".finder-art").append(image);
    }
    const meta = [film.year, film.runtime ? `${film.runtime} min` : null].filter(Boolean);
    card.querySelector(".finder-film-meta").textContent = meta.join(" · ");
    card.querySelector("h3").textContent = film.title;
    card.querySelector(".finder-film-director").textContent = film.directors.join(", ");
    card.querySelector(".finder-film-genres").textContent = film.genres.join(" · ");
    if (film.artwork_credit) {
      const credit = card.querySelector(".finder-artwork-credit");
      credit.hidden = false;
      credit.firstElementChild.href = film.artwork_credit.url;
      credit.firstElementChild.textContent = film.artwork_credit.text;
    }
    const clues = card.querySelector(".finder-film-clues");
    if (film.story_clues.length) {
      clues.textContent = film.story_clues[0] === "Film title"
        ? "Title match" : `Story clues: ${film.story_clues.join(", ")}`;
      clues.hidden = false;
    }
    const source = card.querySelector(".finder-story-source");
    if (film.story_source?.startsWith("https://en.wikipedia.org/wiki/") && film.story_clues[0] !== "Film title") {
      source.href = film.story_source;
      source.hidden = false;
    }
    card.querySelector("details").hidden = !film.reasons.length && source.hidden;
    card.querySelector(".finder-reasons").append(...film.reasons.map(listItem));
    displayCredits(card, film);
    return card;
  }

  function revise(nextFilters, story = currentStory) {
    search({ filters: nextFilters, story }, true);
  }

  function render(data, append) {
    if (!append) {
      filters.replaceChildren();
      storyPanel.replaceChildren();
      storyPanel.hidden = !data.story;
      if (data.story) {
        const clueText = document.createElement("p");
        clueText.textContent = data.story;
        storyPanel.append(clueText, button("Clear story clues", () => revise(currentFilters, "")));
      }
      for (const [index, filter] of data.filters.entries()) {
        const chip = button(`${filter.label} ×`, () =>
          revise(currentFilters.filter((_, position) => position !== index)));
        chip.setAttribute("aria-label", `Remove filter: ${filter.label}`);
        filters.append(chip);
      }
      if (!data.filters.length) filters.textContent = "No filters applied.";
      notes.replaceChildren(...currentNotes.map(listItem));
      heading.textContent = data.total ? (data.story ? "Possible matches" : "Matching films") : "No matches";
      adjustments.hidden = !data.suggestions.length;
      suggestions.replaceChildren(...data.suggestions.map((suggestion) => {
        const count = `${suggestion.count} ${suggestion.count === 1 ? "film" : "films"}`;
        return button(`${suggestion.label} · ${count}`, () => revise(suggestion.filters));
      }));
      films.replaceChildren();
    }
    films.append(...data.films.map(filmCard));
    more.hidden = films.children.length >= data.total;
    results.hidden = false;
    if (data.unresolved_credit) {
      status.textContent = "Check the name or role in your search. See the credit it couldn’t identify below.";
    }
    else if (!data.total && data.story && !data.suggestions.length) {
      status.textContent = `No match across ${data.indexed_plots.toLocaleString()} indexed plots. Try a distinctive scene, character, or event.`;
    }
    else if (!data.total && !data.filters.length) status.textContent = "Try a plot clue, film title, genre, or credited person.";
    else if (!data.total) status.textContent = data.suggestions.length
      ? "These adjustments keep your excluded genres in place." : "Try adjusting or removing a filter.";
    else status.textContent = `Showing ${films.children.length} of ${data.total.toLocaleString()} matching films.`;
  }

  async function search(payload, focusResults = false) {
    activeRequest?.abort();
    const request = new AbortController();
    activeRequest = request;
    submit.disabled = true;
    more.disabled = true;
    status.textContent = "Searching the catalogue…";
    try {
      const response = await fetch("/api/movie-finder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: request.signal,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check your request and try again.");
      if (request.signal.aborted) return;
      currentFilters = data.filters.map(({ kind, value }) => ({ kind, value }));
      currentStory = data.story;
      if (payload.query) currentNotes = data.notes;
      render(data, Boolean(payload.offset));
      if (focusResults) heading.focus();
    } catch (error) {
      if (!request.signal.aborted) status.textContent =
        error instanceof TypeError ? "Could not reach the catalogue. Try again." : error.message;
    } finally {
      if (!request.signal.aborted) {
        submit.disabled = false;
        more.disabled = false;
      }
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const text = query.value.trim();
    if (!text) {
      status.textContent = "Describe the movie you want to find.";
      query.focus();
      return;
    }
    search({ query: text });
  });
  for (const example of form.querySelectorAll("[data-query]")) {
    example.addEventListener("click", () => {
      query.value = example.dataset.query;
      search({ query: query.value });
    });
  }
  more.addEventListener("click", () => search({ filters: currentFilters, story: currentStory, offset: films.children.length }));
})();
