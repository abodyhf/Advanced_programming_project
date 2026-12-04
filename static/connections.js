const form = document.querySelector("#connection-form");
const submit = form.querySelector("button[type=submit]");
const example = document.querySelector("#connection-example");
const status = document.querySelector("#connection-status");
const pathList = document.querySelector("#connection-path");
const pathRegion = document.querySelector("#connection-scroll");
const selected = new Map();
let pendingPath;
let pendingExample;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function icon(name) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(namespace, "use");
  use.setAttribute("href", `/static/connections-icons.svg#${name}`);
  svg.append(use);
  return svg;
}

function filmCard(film, showCredit = false) {
  const card = element("span", "film-card");
  const poster = element("span", "film-poster");
  poster.append(icon("film"));
  if (film.image) {
    const image = element("img");
    image.alt = "";
    image.loading = "lazy";
    image.addEventListener("error", () => image.remove(), { once: true });
    image.src = film.image;
    poster.append(image);
  }
  const copy = element("span", "film-copy");
  const [year, directors] = film.detail.split(" · ");
  copy.append(element("strong", "film-title", film.label), element("span", "film-detail", year));
  if (directors) copy.append(element("span", "film-detail film-director", `Directed by ${directors}`));
  if (showCredit && film.artwork_credit) {
    const credit = element("a", "film-detail", film.artwork_credit.text);
    credit.href = film.artwork_credit.url;
    copy.append(credit);
  }
  card.append(poster, copy);
  return card;
}

async function getJSON(url, signal) {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error("Request failed");
  return response.json();
}

function searchFilms(title, signal) {
  const params = new URLSearchParams({ q: title, kind: "film", limit: 8 });
  return getJSON(`/api/catalog?${params}`, signal);
}

function resetPath() {
  pendingPath?.abort();
  status.textContent = "";
  pathList.replaceChildren();
  pathRegion.hidden = true;
  submit.disabled = selected.size !== 2;
}

const pickers = [...form.querySelectorAll("input")].map((input) => {
  const picker = input.closest(".film-picker");
  const matches = picker.querySelector(".film-matches");
  const searchStatus = picker.querySelector(".search-status");
  let timer;
  let pendingSearch;

  function clearSearch() {
    clearTimeout(timer);
    pendingSearch?.abort();
    matches.replaceChildren();
    searchStatus.textContent = "";
    searchStatus.classList.remove("film-selected");
  }

  function select(film) {
    clearSearch();
    selected.set(input.id, film.id);
    input.value = film.label;
    searchStatus.classList.add("film-selected");
    searchStatus.append(icon("check"), element("span", "", `Selected · ${film.detail.split(" · ")[0]}`));
    resetPath();
  }

  input.addEventListener("input", () => {
    pendingExample?.abort();
    example.disabled = false;
    selected.delete(input.id);
    resetPath();
    clearSearch();
    const title = input.value.trim();
    if (!title) return;

    const request = new AbortController();
    pendingSearch = request;
    timer = setTimeout(async () => {
      searchStatus.textContent = "Searching…";
      try {
        const { items, has_more } = await searchFilms(title, request.signal);
        if (request.signal.aborted) return;
        searchStatus.textContent = items.length
          ? (has_more ? "Showing 8 matches. Keep typing to narrow the list." : "Choose a film below.")
          : "No films match that title.";
        for (const film of items) {
          const row = element("li");
          const option = element("button");
          option.type = "button";
          option.append(filmCard(film));
          option.addEventListener("click", () => {
            pendingExample?.abort();
            example.disabled = false;
            select(film);
            input.focus();
          });
          row.append(option);
          matches.append(row);
        }
      } catch {
        if (!request.signal.aborted) searchStatus.textContent = "Search failed. Edit the title to try again.";
      }
    }, 200);
  });

  return { select };
});

function renderPath(path) {
  const count = path.links.length;
  status.textContent = count === 0 ? "Both selections are the same film."
    : `Shortest path · ${count} ${count === 1 ? "connection" : "connections"}`;
  for (const [index, film] of path.films.entries()) {
    const row = element("li", "path-film");
    row.append(filmCard(film, true));
    pathList.append(row);
    const link = path.links[index];
    if (link) {
      const bridge = element("li", "path-person");
      const avatar = element("span", "person-icon");
      avatar.append(icon("person"));
      const from = element("span", "person-credit", link.from_roles.join(" / "));
      const to = element("span", "person-credit", link.to_roles.join(" / "));
      const roles = element("div", "person-roles");
      roles.append(from, icon("arrow"), to);
      const name = element("strong", "person-name", link.person);
      bridge.append(avatar, name, roles);
      bridge.setAttribute("aria-label", `${link.person}, ${from.textContent} in ${film.label} and ${to.textContent} in ${path.films[index + 1].label}`);
      pathList.append(bridge);
    }
  }
  pathRegion.hidden = false;
  pathRegion.scrollLeft = 0;
}

async function findConnection() {
  if (selected.size !== 2) return;
  resetPath();
  const request = new AbortController();
  pendingPath = request;
  submit.disabled = true;
  status.textContent = "Finding a connection…";
  const params = new URLSearchParams({
    start: selected.get("start-film"),
    end: selected.get("end-film"),
  });
  try {
    const { path } = await getJSON(`/api/connections?${params}`, request.signal);
    if (request.signal.aborted) return;
    if (path) renderPath(path);
    else status.textContent = "No connection found in this catalogue. Try a different pair.";
  } catch {
    if (!request.signal.aborted) status.textContent = "Could not find a connection right now. Try again.";
  } finally {
    if (!request.signal.aborted) submit.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  pendingExample?.abort();
  example.disabled = false;
  findConnection();
});

example.addEventListener("click", async () => {
  resetPath();
  const request = new AbortController();
  pendingExample = request;
  example.disabled = true;
  submit.disabled = true;
  status.textContent = "Loading the example…";
  try {
    const films = [["The Life Aquatic with Steve Zissou", "2004"], ["The Royal Tenenbaums", "2001"]];
    const pair = await Promise.all(films.map(async ([title, year]) => {
      const { items } = await searchFilms(title, request.signal);
      return items.find((film) => film.label === title && film.detail.split(" · ")[0] === year);
    }));
    if (request.signal.aborted) return;
    if (!pair.every(Boolean)) {
      status.textContent = "This example is unavailable in the active catalogue.";
      return;
    }
    pair.forEach((film, index) => pickers[index].select(film));
    await findConnection();
  } catch {
    if (!request.signal.aborted) status.textContent = "Could not load the example. Try again.";
  } finally {
    if (!request.signal.aborted) {
      example.disabled = false;
      submit.disabled = selected.size !== 2;
    }
  }
});
