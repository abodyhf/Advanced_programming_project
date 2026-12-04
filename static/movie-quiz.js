(() => {
  "use strict";

  const questions = [
    {
      key: "mood", label: "Mood", title: "What are you in the mood for?",
      hint: "Choose the kind of story you feel like watching.",
      options: [
        ["light", "Light & funny", "Comedies, family films and animation"],
        ["adventure", "Big adventure", "Action, fantasy and science fiction"],
        ["thoughtful", "Something thoughtful", "Drama, history and documentaries"],
        ["suspense", "Edge of my seat", "Thrillers, mystery, horror and crime"],
        ["romantic", "A love story", "Romance in any genre"],
        ["any", "Surprise me", "Any genre goes"],
      ],
    },
    {
      key: "max_runtime", label: "Runtime", title: "How much time do you have?",
      hint: "Pick the longest movie you have time for.",
      options: [
        [95, "95 minutes or less", "A quick watch"],
        [120, "Up to 2 hours", "A standard movie night"],
        [150, "Up to 2½ hours", "Time for a longer story"],
        [null, "No time limit", "Any running time"],
      ],
    },
    {
      key: "era", label: "Era", title: "Which era feels right?",
      hint: "Choose when the movie was first released.",
      options: [
        ["classic", "Before 1990", "Classics from earlier decades"],
        ["1990s", "The ’90s", "1990–1999"],
        ["2000s", "The 2000s", "2000–2009"],
        ["2010s", "The 2010s", "2010–2019"],
        ["2020s", "The 2020s", "2020 onward"],
        ["any", "Any era", "Keep every decade in play"],
      ],
    },
    {
      key: "discovery", label: "Discovery", title: "A familiar hit or a discovery?",
      hint: "When available, Wikimedia coverage helps rank how well-known a film is.",
      options: [
        ["popular", "Familiar hits", "Start with widely covered films"],
        ["hidden", "Hidden gems", "Look for less widely known films"],
        ["any", "No preference", "Start with the strongest mood matches"],
      ],
    },
  ];
  const fallbackArt = {
    Comedy: "comedy", Romance: "romance", Animation: "animation", Thriller: "thriller",
    "Science fiction": "science-fiction", Adventure: "adventure", Action: "adventure",
  };
  const storageKey = "watchtogether.quiz.saved";
  const element = (id) => document.getElementById(id);
  const form = element("quiz-form");
  const fieldset = element("quiz-question");
  const exclusions = element("quiz-exclusions");
  const exclusionOptions = [...exclusions.querySelectorAll("input")];
  const ratingFilter = element("quiz-rating-filter");
  const ratingControls = element("quiz-rating-controls");
  const minimumRating = element("quiz-min-rating");
  const highestRated = element("quiz-highest-rated");
  const title = element("question-title");
  const options = element("quiz-options");
  const back = element("quiz-back");
  const next = form.querySelector('button[type="submit"]');
  const status = element("quiz-status");
  const summary = element("quiz-answers");
  const results = element("quiz-results");
  const resultsTitle = element("results-title");
  const films = element("quiz-films");
  const reroll = element("quiz-reroll");
  const previous = element("quiz-previous");
  const suggestions = element("quiz-suggestions");
  const savedDialog = element("quiz-saved");
  const savedList = element("saved-films");
  const savedNote = element("saved-note");

  let answers = {};
  let step = 0;
  let pending = null;
  let nextOffset = null;
  let previousOffset = null;
  let saved = readSaved();

  function create(tag, text, className) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (className) item.className = className;
    return item;
  }

  function renderAnswers() {
    summary.replaceChildren(...questions.map((question, index) => {
      const answer = question.options.find(([value]) => answers[question.key] === value);
      const item = create("li");
      const button = create("button", "", "quiz-answer");
      const number = create("span", String(index + 1), "quiz-step-dot");
      const label = create("span", question.label, "quiz-answer-name");
      number.setAttribute("aria-hidden", "true");
      label.append(create("small", answer ? answer[1] : "Waiting for answer"));
      button.type = "button";
      button.disabled = !answer && index !== step;
      if (index === step) button.setAttribute("aria-current", "step");
      button.toggleAttribute("data-answered", Boolean(answer));
      button.append(number, label);
      button.addEventListener("click", () => showQuestion(index));
      item.append(button);
      return item;
    }));
  }

  function renderQuestion() {
    const question = questions[step];
    element("quiz-step-label").textContent = `Question ${step + 1} of ${questions.length}`;
    element("quiz-progress").value = step + 1;
    title.textContent = question.title;
    element("question-hint").textContent = question.hint;
    options.replaceChildren(...question.options.map(([value, name, hint]) => {
      const label = create("label", "", "quiz-option");
      const control = create("input");
      const radio = create("span", "", "quiz-radio");
      const copy = create("span");
      control.type = "radio";
      control.name = question.key;
      control.checked = answers[question.key] === value;
      control.addEventListener("change", () => {
        answers[question.key] = value;
        next.disabled = false;
        renderAnswers();
      });
      radio.setAttribute("aria-hidden", "true");
      copy.append(create("strong", name), create("small", hint));
      label.append(control, radio, copy);
      return label;
    }));
    back.hidden = step === 0;
    element("quiz-next-label").textContent = step === questions.length - 1 ? "Show my picks" : "Continue";
    next.disabled = !Object.hasOwn(answers, question.key);
    renderAnswers();
  }

  function showQuestion(index) {
    pending?.abort();
    pending = null;
    status.textContent = "";
    step = index;
    form.hidden = false;
    results.hidden = true;
    fieldset.disabled = false;
    exclusions.disabled = false;
    ratingControls.disabled = false;
    renderQuestion();
    title.focus();
  }

  function addArtwork(art, film) {
    const scene = film.genres.map((genre) => fallbackArt[genre]).find(Boolean) || "adventure";
    const image = create("img");
    image.alt = "";
    image.loading = "lazy";
    image.className = "quiz-film-placeholder";
    image.src = `/static/cut-room/images/${scene}.webp`;
    art.prepend(image);
    if (film.image) {
      const poster = create("img");
      poster.alt = "";
      poster.loading = "lazy";
      poster.addEventListener("error", () => poster.remove(), { once: true });
      poster.src = film.image;
      art.append(poster);
    }
  }

  function filmCard(film) {
    const card = element("quiz-film").content.firstElementChild.cloneNode(true);
    const text = (selector, value) => { card.querySelector(selector).textContent = value; };
    card.dataset.filmId = film.id;
    text("h3", film.title);
    text(".quiz-film-meta", [film.year, film.runtime ? `${film.runtime} min` : ""].filter(Boolean).join(" · "));
    text(".quiz-film-genres", film.genres.join(" · "));
    text(".quiz-film-directors", film.directors.length ? `Directed by ${film.directors.join(", ")}` : "");
    if (film.artwork_credit) {
      const credit = card.querySelector(".quiz-film-artwork-credit");
      const link = credit.querySelector("a");
      credit.hidden = false;
      link.href = film.artwork_credit.url;
      link.textContent = film.artwork_credit.text;
    }
    if (film.imdb) {
      const rating = card.querySelector(".quiz-film-rating");
      const link = rating.querySelector("a");
      rating.hidden = false;
      link.href = `https://www.imdb.com/title/${film.imdb.id}/`;
      link.textContent = `IMDb ${film.imdb.score.toFixed(1)}/10`;
      link.title = `${film.imdb.votes.toLocaleString()} IMDb votes`;
    }
    card.querySelector(".quiz-film-reasons").append(...film.reasons.map((reason) => create("li", reason)));
    const save = card.querySelector(".quiz-save-film");
    save.textContent = "Save film";
    save.setAttribute("aria-label", `Save film: ${film.title}`);
    save.addEventListener("click", () => {
      saved = saved.some((item) => item.id === film.id)
        ? saved.filter((item) => item.id !== film.id)
        : [{ id: film.id, title: film.title, year: film.year }, ...saved];
      storeSaved();
    });
    addArtwork(card.querySelector(".quiz-film-art"), film);
    return card;
  }

  function renderResults(data, offset) {
    step = questions.length;
    nextOffset = data.next_offset;
    previousOffset = data.previous_offset;
    form.hidden = true;
    results.hidden = false;
    renderAnswers();
    const plural = data.total === 1 ? "film" : "films";
    resultsTitle.textContent = data.total ? "Tonight’s shortlist" : "No films match yet";
    element("results-count").textContent = data.total
      ? `Showing ${offset + 1}–${offset + data.films.length} of ${data.total.toLocaleString()} matching ${plural}.`
      : "Adjust an answer to widen your search.";
    const excluded = new Set(answers.excluded_genres);
    const excludedLabels = exclusionOptions.filter((option) => excluded.has(option.value))
      .map((option) => option.labels[0].textContent.trim());
    const resultsExclusions = element("results-exclusions");
    resultsExclusions.hidden = excludedLabels.length === 0;
    resultsExclusions.textContent = `Leaving out ${excludedLabels.join(", ")}`;
    const ratingSummary = element("results-rating");
    const ratingLabel = ratingDescription(answers.min_imdb_rating, answers.highest_rated);
    ratingSummary.hidden = !ratingLabel;
    ratingSummary.textContent = ratingLabel;
    element("quiz-imdb-credit").hidden = !data.films.some((film) => film.imdb);
    element("quiz-tmdb-credit").hidden = !data.films.some((film) => film.image?.startsWith("https://image.tmdb.org/"));
    reroll.hidden = nextOffset === null;
    previous.hidden = previousOffset === null;
    element("quiz-coverage").hidden = !data.total || data.has_coverage || answers.discovery === "any";
    films.replaceChildren(...data.films.map(filmCard));
    element("quiz-adjustments").hidden = data.suggestions.length === 0;
    suggestions.replaceChildren(...data.suggestions.map((suggestion) => {
      const label = `${suggestion.label} · ${suggestion.count.toLocaleString()} films`;
      const button = create("button", label, "button secondary small");
      button.type = "button";
      button.addEventListener("click", () => loadResults({ ...answers, [suggestion.field]: suggestion.value }));
      return button;
    }));
    renderSaved();
    resultsTitle.focus();
  }

  function setBusy(busy) {
    fieldset.disabled = busy;
    exclusions.disabled = busy;
    ratingControls.disabled = busy;
    next.disabled = busy || !Object.hasOwn(answers, questions[step]?.key);
    reroll.disabled = busy;
    previous.disabled = busy;
    for (const button of suggestions.querySelectorAll("button")) button.disabled = busy;
  }

  async function loadResults(preferences, offset = 0) {
    if (pending) return;
    const request = new AbortController();
    pending = request;
    const trigger = document.activeElement;
    setBusy(true);
    status.textContent = "Finding your picks…";
    try {
      const response = await fetch("/api/movie-quiz", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...preferences, offset }),
        signal: request.signal,
      });
      if (!response.ok) throw new Error("Recommendation request failed");
      const data = await response.json();
      if (pending !== request) return;
      answers = preferences;
      status.textContent = "";
      renderResults(data, offset);
    } catch {
      if (pending !== request) return;
      status.textContent = "Couldn’t load your picks. Please try again.";
    } finally {
      if (pending === request) {
        pending = null;
        setBusy(false);
        if (document.activeElement === document.body && trigger?.isConnected) trigger.focus();
      }
    }
  }

  function readSaved() {
    try {
      const items = JSON.parse(localStorage.getItem(storageKey) || "[]");
      return Array.isArray(items)
        ? items.filter((item) => item && typeof item.id === "string"
          && typeof item.title === "string" && Number.isInteger(item.year))
        : [];
    } catch {
      return [];
    }
  }

  function storeSaved() {
    try {
      localStorage.setItem(storageKey, JSON.stringify(saved));
      savedNote.textContent = "Available in this browser whenever you come back.";
    } catch {
      savedNote.textContent = "Browser storage is unavailable. These saves last until you leave or reload the page.";
    }
    renderSaved();
  }

  function renderSaved() {
    element("quiz-saved-count").textContent = saved.length;
    element("saved-empty").hidden = saved.length > 0;
    const ids = new Set(saved.map((film) => film.id));
    for (const card of films.children) {
      card.querySelector(".quiz-save-film").setAttribute("aria-pressed", String(ids.has(card.dataset.filmId)));
    }
    savedList.replaceChildren(...saved.map((film, index) => {
      const item = create("li");
      const remove = create("button", "Remove", "quiz-text-button");
      remove.type = "button";
      remove.setAttribute("aria-label", `Remove ${film.title} from saved films`);
      remove.addEventListener("click", () => {
        saved = saved.filter((item) => item.id !== film.id);
        storeSaved();
        const row = savedList.children[Math.min(index, saved.length - 1)];
        (row?.querySelector("button") ?? element("saved-title")).focus();
      });
      item.append(create("span", `${film.title} · ${film.year}`), remove);
      return item;
    }));
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!Object.hasOwn(answers, questions[step].key)) return;
    if (step === questions.length - 1) {
      const unanswered = questions.findIndex(({ key }) => !Object.hasOwn(answers, key));
      if (unanswered === -1) {
        const excludedGenres = exclusionOptions.filter((option) => option.checked).map((option) => option.value);
        loadResults({
          ...answers,
          excluded_genres: excludedGenres,
          min_imdb_rating: Number(minimumRating.value) || null,
          highest_rated: highestRated.checked,
        });
      } else {
        showQuestion(unanswered);
      }
    } else {
      showQuestion(step + 1);
    }
  });
  back.addEventListener("click", () => showQuestion(step - 1));
  reroll.addEventListener("click", () => loadResults(answers, nextOffset));
  previous.addEventListener("click", () => loadResults(answers, previousOffset));
  element("quiz-edit").addEventListener("click", () => showQuestion(0));
  function updateExclusionCount() {
    const count = exclusionOptions.filter((option) => option.checked).length;
    element("quiz-avoid-count").textContent = count ? `${count} selected` : "Optional";
  }

  exclusions.addEventListener("change", updateExclusionCount);
  function ratingDescription(minimum, highest) {
    const floor = minimum ? `IMDb ${Number(minimum).toFixed(1)}+` : "";
    return [floor, highest ? "Sorted by mood fit, then IMDb rating" : ""].filter(Boolean).join(" · ");
  }

  function updateRatingSummary() {
    element("quiz-rating-summary").textContent = ratingDescription(minimumRating.value, highestRated.checked) || "Optional";
  }

  ratingControls.addEventListener("change", updateRatingSummary);
  element("quiz-reset").addEventListener("click", () => {
    answers = {};
    for (const option of exclusionOptions) option.checked = false;
    element("quiz-avoid").open = false;
    updateExclusionCount();
    minimumRating.value = "";
    highestRated.checked = false;
    ratingFilter.open = false;
    updateRatingSummary();
    showQuestion(0);
  });
  element("quiz-open-saved").addEventListener("click", () => savedDialog.showModal());
  window.addEventListener("storage", (event) => {
    if (event.key === storageKey || event.key === null) {
      saved = readSaved();
      renderSaved();
    }
  });

  renderQuestion();
  renderSaved();
  fetch("/api/movie-quiz/options")
    .then((response) => response.ok ? response.json() : null)
    .then((data) => { ratingFilter.hidden = !data?.imdb_available; })
    .catch(() => {});
})();
