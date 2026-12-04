const { readFile } = require("node:fs/promises");
const { test, expect } = require("@playwright/test");

const pageErrors = new WeakMap();
const posterSelector = 'img[src^="https://image.tmdb.org/"]';

async function expectPoster(surface) {
  const poster = surface.locator(posterSelector).first();
  await expect(poster).toBeVisible();
  await expect.poll(() => poster.evaluate(image => image.naturalWidth)).toBeGreaterThan(0);
  return poster;
}

async function breakPoster(poster) {
  await poster.dispatchEvent("error");
  await expect(poster).toHaveCount(0);
}

test.beforeEach(async ({ page }) => {
  const errors = [];
  pageErrors.set(page, errors);
  page.on("pageerror", error => errors.push(error.message));
  // Use the real poster URLs from the app and a deterministic image response.
  await page.route("https://**/*", route => route.abort());
  await page.route("https://image.tmdb.org/**", route => route.fulfill({
    contentType: "image/svg+xml",
    body: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="24"><rect width="16" height="24" fill="#432"/></svg>',
  }));
});

test.afterEach(({ page }) => {
  expect(pageErrors.get(page)).toEqual([]);
});

test("home shows its navigation and opens collection details", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("One great film");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  for (const [label, path] of [
    ["Movie Finder", "/movie-finder"], ["Help Me Pick", "/help-me-pick"],
    ["Plan a movie night", "/plan"], ["Movie connections", "/connections"],
  ]) {
    await expect(nav.getByRole("link", { name: label })).toHaveAttribute("href", path);
  }
  await nav.getByRole("button", { name: "How it works" }).click();
  await expect(page.getByRole("dialog", { name: "How it works" })).toBeVisible();
  await page.getByRole("button", { name: "Got it" }).click();
  const film = page.locator(".collection-film").first();
  await expect(film).toBeVisible();
  await expectPoster(film);
  const title = await film.locator(".collection-film-title").innerText();
  await film.click();
  const details = page.getByRole("dialog", { name: title, exact: true });
  await expect(details.getByRole("heading", { name: title, exact: true })).toBeVisible();
  await breakPoster(await expectPoster(details));
  await expect(details.locator(".collection-fallback-title")).toHaveText(title);
  await details.getByRole("button", { name: "Close film details" }).click();
  await expect(details).toBeHidden();
});

test("a sample room builds a shortlist, accepts a vote and records its winner", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try a sample group" }).click();
  await expect(page).toHaveURL(/\/g\/[^/]+$/);
  await expect(page.locator("#sample-label")).toBeVisible();
  await page.locator("#shortlist-button").click();
  await expect(page.locator("#ballot-view")).toBeVisible();
  const choice = page.locator(".ballot-film").first();
  const title = await choice.getByRole("heading").innerText();
  await expectPoster(choice);
  await choice.getByRole("button", { name: `Vote for ${title}` }).click();
  await expect(page.locator("#final-feature")).toContainText(title);
  await breakPoster(await expectPoster(page.locator("#final-feature")));
  await expect(page.locator("#final-feature").getByRole("heading", { name: title, exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Past rounds" }).click();
  await expect(page.locator("#rounds-list")).toContainText(title);
});

test("the planner creates, confirms and exports a time", async ({ page }) => {
  await page.goto("/plan");
  await page.getByLabel("Plan name").fill("Weekend film night");
  await page.getByLabel("Your nickname").fill("Jamie");
  await page.getByRole("button", { name: "Create plan" }).click();
  await expect(page).toHaveURL(/\/plan\/[^/]+$/);
  const date = new Date(Date.now() + 2 * 86400000).toISOString().slice(0, 16);
  await page.getByLabel("Date and time").fill(date);
  await page.getByRole("button", { name: "Add to plan" }).click();
  await page.getByRole("button", { name: "I can make it" }).click();
  await expect(page.locator("#slots")).toContainText("1 of 1 available");
  await page.getByRole("button", { name: "Confirm time" }).click();
  await expect(page.getByRole("heading", { name: "Time confirmed" })).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download calendar event" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/\.ics$/);
  const calendar = await readFile(await download.path(), "utf-8");
  expect(calendar).toContain("BEGIN:VEVENT");
  expect(calendar).toContain("SUMMARY:Weekend film night");

  const id = new URL(page.url()).pathname.split("/").at(-1);
  await page.goto(`/g/${id}/plan`);
  await expect(page.getByRole("heading", { name: "Time confirmed" })).toBeVisible();
});

test("Movie Connections shows a path through a shared director", async ({ page }) => {
  await page.goto("/connections");
  await expect(page.getByRole("button", { name: "Find connection" })).toBeDisabled();
  await page.getByRole("button", { name: "Try two Wes Anderson films" }).click();
  const path = page.locator("#connection-path");
  await expect(path).toContainText("The Life Aquatic with Steve Zissou");
  await expect(path).toContainText("Wes Anderson");
  await expect(path).toContainText("The Royal Tenenbaums");
  const firstPoster = path.locator(".path-film .film-poster").first();
  await breakPoster(await expectPoster(firstPoster));
  await expect(firstPoster.locator("svg")).toBeVisible();
});

test("Movie Finder returns a film and explains the match", async ({ page }) => {
  await page.goto("/movie-finder");
  await page.getByLabel("Describe your movie").fill("Inception under 150 minutes");
  await page.getByRole("button", { name: "Find movies" }).click();
  const title = page.getByRole("heading", { name: "Inception", exact: true });
  const card = page.locator("#finder-films > li").filter({ has: title });
  await expect(title).toBeVisible();
  await expect(card.locator(".finder-film-meta")).toContainText("148 min");
  await breakPoster(await expectPoster(card));
  await expect(card.locator(".finder-art svg")).toBeVisible();
  await card.getByText("Why it matches", { exact: true }).click();
  await expect(card.locator(".finder-reasons")).toContainText("149 min or less");
});

test("Help Me Pick applies rating and genre choices and keeps saved films", async ({ page }) => {
  await page.goto("/help-me-pick");
  await page.locator("#quiz-avoid summary").click();
  await page.locator("#quiz-exclusions").getByRole("checkbox", { name: "Animation" }).check();
  await page.locator("#quiz-rating-filter summary").click();
  await page.getByLabel("Minimum rating").selectOption("8");
  await page.getByRole("checkbox", { name: "Highest rated first" }).check();
  for (const choice of [/Big adventure/, /Up to 2 hours/, /The 2010s/]) {
    await page.locator("#quiz-options label").filter({ hasText: choice }).click();
    await expect(page.getByRole("radio", { name: choice })).toBeChecked();
    await page.getByRole("button", { name: "Continue" }).click();
  }
  await page.locator("#quiz-options label").filter({ hasText: "No preference" }).click();
  await page.getByRole("button", { name: "Show my picks" }).click();
  await expect(page.locator("#quiz-films .quiz-film")).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "Mad Max: Fury Road" })).toBeVisible();
  await expect(page.getByRole("link", { name: "IMDb 8.6/10" })).toBeVisible();
  await expect(page.locator("#results-exclusions")).toContainText("Animation");
  const artwork = page.locator("#quiz-films .quiz-film-art");
  await breakPoster(await expectPoster(artwork));
  await expect(artwork.locator(".quiz-film-placeholder")).toBeVisible();
  await page.getByRole("button", { name: "Save film: Mad Max: Fury Road" }).click();
  await page.reload();
  await page.getByRole("button", { name: /Saved films/ }).click();
  await expect(page.getByRole("dialog", { name: "Saved films" })).toContainText("Mad Max: Fury Road");
});
