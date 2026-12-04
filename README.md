# WatchTogether — Python edition

A working movie-night web app based on your project proposal. Friends enter their likes and dislikes, get a shared shortlist, and vote for one movie.

**Start here:** install Python 3.11 or newer, extract this folder, and open a terminal inside it.

```bash
python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:8000** in your browser. Keep the terminal running. Press Ctrl+C in the terminal to stop.

On macOS/Linux, use `python3` if `python` is not available. On Windows, `py` can also be used instead of `python`. The included `start.bat` (Windows) and `start.sh` (macOS/Linux) create an isolated Python environment and run the app for you; the first launch downloads dependencies.

## Try it in one minute

1. Click **Try a sample group**. You join as “You,” with Ada and Cem as clearly marked sample members.
2. Add or remove a few tastes and click **Save my tastes**.
3. Click **Build our shortlist**. Ada and Cem automatically cast sample votes.
4. Vote for your favorite. The final pick appears.

## Use it with real friends

1. Enter a group name and your nickname on the home page.
2. Choose **Invite friends**, then **Copy invite link** and send it to your friends.
3. Each person joins with a different nickname and selects at least three tastes, including at least one like. Use the genre deck or **Browse catalogue** to search films, genres, actors, or directors.
4. Everyone clicks **Save my tastes**. When 2–8 members are ready, the organiser clicks **Build our shortlist**.
   The organiser can open **Movie filters** and set a maximum runtime in minutes, an inclusive release-year range, or an original language. Filters also apply to compromise ballots. Runtime and language filters include only films with the corresponding metadata.
5. Each member votes once. Voting closes automatically when everyone has voted, or the organiser can close it after at least one vote.
6. The film with the most votes wins. A tie goes to the film higher on the shortlist.

The organiser can start a new round, keeping tastes while clearing the current shortlist and votes, or delete the whole group. New members and taste edits are locked during voting so the shortlist stays consistent.

Open **Past rounds** in the room to see each completed ballot's winner, ranked shortlist, and vote totals. Results stay with the room across new rounds and server restarts. An unfinished ballot cleared by the organiser never appears in the history.

To test several people on one computer, open the invitation in a different browser or a separate private window. Membership is stored in **sessionStorage for each tab**. A duplicated tab may inherit the same membership; use a fresh window. Closing the tab loses that membership credential. Rejoining requires a new nickname. Nicknames alone cannot be used to impersonate an existing member.

### Plan a movie night

Open **Plan a movie night** from the home page top bar. Create a plan there and share its invitation directly with friends. People can join and mark availability from that link. The organiser proposes dates and times, and every member can mark all the times they can make. Times appear in each device's local timezone. The organiser can confirm a time or reopen availability. The plan stays with the room across server restarts and voting rounds.

### Get a quick movie pick

Open **Help Me Pick** from the top bar. Choose a mood, runtime limit, era, and how familiar you want the picks to be. The quiz puts stronger mood matches first and uses Wikidata's count of Wikimedia links as a measure of how well-known each film is. With the bundled Wikidata catalogue, an offline supplement provides additional verified runtimes and recent films for the quiz. A runtime limit requires a known runtime at or below that limit.

Use **Must avoid** to exclude any of the listed genres, including when a film also matches your mood. The quiz shows up to three films at a time and explains why each one fits. **Fresh picks** brings up the next set from the same search. If few films qualify, the quiz suggests individual changes that keep your genre exclusions. Use **Save film** to keep a title in this browser's saved list.

The app shares verified poster matches across its movie pages. Supplemental poster paths come from [asaniczka's export of The Movie Database](https://www.kaggle.com/datasets/asaniczka/tmdb-movies-dataset-2023-930k-movies), supplemented by exact film IDs from Wikidata and poster URLs from public film pages. Film details credit licensed Wikimedia Commons artwork and use a fallback when a poster is unavailable.

For a private, personal preview, run `python -m watchtogether.quiz_ratings` and restart the server to enable **IMDb ratings**. The quiz can require at least 7.0, 7.5, or 8.0, or sort by IMDb rating within each level of mood fit. When available, IMDb genre tags determine the mood fit of rated results. Both controls require at least 1,000 IMDb votes. Use `--refresh` to download newer datasets and rebuild the cache. Keep the local cache out of shared deployments under [IMDb's non-commercial terms](https://help.imdb.com/article/imdb/general-information/can-i-use-imdb-data-in-my-software/G5JTRESSHJBBHTGX).

### Friends on the same Wi-Fi

Run:

```bash
python app.py --host 0.0.0.0
```

Find the computer's local network IP address, for example `192.168.1.20`. Open `http://192.168.1.20:8000` on that computer before creating the group, then share the invitation generated there. `127.0.0.1` only works on the device running Python. Other devices must be on the same reachable network, and the operating system may ask to allow the server through its firewall.

### Friends over the internet

Open WatchTogether using the public HTTPS address before creating the room. Copy the invitation from there so it contains that address and the `/g/<room-id>` path. Both devices must use the same public address. Keep each participant's room tab open so it retains their membership.

#### Free two-device test on Windows

In PowerShell from the project directory, install and start the app:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:WATCHTOGETHER_DATA_DIR = Join-Path $PWD 'instance\hosted'
$env:WATCHTOGETHER_CATALOG = Join-Path $PWD 'data\catalog.json'
.\.venv\Scripts\python.exe app.py --host 127.0.0.1 --port 8000
```

Install [cloudflared](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) and run this in a second terminal:

```powershell
cloudflared tunnel --url http://127.0.0.1:8000
```

Open the HTTPS address printed by cloudflared. The Quick Tunnel costs $0 and stays reachable while the host is online and both processes are running. Its address changes when cloudflared restarts. For a stable deployment, use a Python host or an always-on machine, one app process, a fixed HTTPS hostname, and a persistent disk mounted at `WATCHTOGETHER_DATA_DIR`. On a managed Python host, use `python -m pip install -r requirements.txt` to build and `python app.py --host 0.0.0.0` to start. The app reads the host's `PORT` variable, with a default of 8000. Use a consistent catalogue on restarts. Confirm any hosting charges before provisioning.

#### Verify and restart

1. On the first device, create a real room from the public address and copy its invitation. On a second physical device, ideally on mobile data, open the invitation and join with a different nickname.
2. On both devices, like Comedy, Adventure, and Drama and save. The host builds the shortlist once both members show as ready. Both participants vote and check that the same winner appears.
3. Stop the Python server with Ctrl+C and repeat the same start command using the same data directory and catalogue. Leave cloudflared and both room tabs open during the restart. After `/api/health` returns `status: ok` again, refresh both tabs and verify that the members, saved tastes, votes, and winning film are still present.
4. In a separate test room, check that a guest cannot build the shortlist, close voting manually, or reset the round. After voting, the guest should have no second ballot. Fill a separate room with eight members including the host and verify that the ninth join is refused. The API tests cover these checks, including concurrent attempts.

## What is included

| Feature | Implementation |
| --- | --- |
| Groups and invitation links | FastAPI, randomly generated room identifiers, maximum 8 members |
| Taste profiles | Likes/dislikes of films, genres, actors and directors; validated RDF Turtle stored with the membership |
| Movie graph | RDFLib builds RDF and schema.org Movie descriptions; Oxigraph answers SPARQL queries |
| Recommendations | Every candidate must match a like of **each** member; all member dislikes are hard exclusions |
| Fairness and explanations | Score favors the least matched member; each film shows, per person, which likes it connects to and how ("Inception: same director, Christopher Nolan") |
| Voting | One ballot per membership, automatic close, organiser close, deterministic tie handling |
| Durable state | SQLite rooms/profiles/votes survive server restarts |
| Privacy | Nickname and tastes; no e-mail or account registration. Profile SHACL shapes reject extra personal fields |
| Expiry | 30 days of inactivity; cleaned at startup and hourly while the server runs |
| UI | Responsive HTML/CSS/JavaScript served by the Python application; no Node.js or frontend build needed |
| Quality checks | 111 automated tests, incl. an independent reference recommender and the same checks on the 10,000-film catalogue; see `docs/TEST_REPORT.md` |
| Performance | Repeatable benchmark for groups of 2, 4 and 8 on both catalogues; 8 people on 10,000 films rank in 0.09–0.15 s (was 1.6–1.8 s); see `docs/PERFORMANCE_REPORT.md` |

## Movie data and the 10,000-film goal

The repository ships two catalogues:

- `data/wikidata.json`: **10,000 real films imported from Wikidata** (CC0), each with a title, year, directors, cast and genres, and a poster or picture link for 9,917 of them. The app uses this file by default. It was validated with `python -m watchtogether.validate_catalog`; see `docs/IMPORT_REPORT.md`.
- `data/catalog.json`: **80 hand-curated starter movies**, used when `data/wikidata.json` is absent or when `WATCHTOGETHER_CATALOG` points to it. Its genres are simplified editorial categories and its cast lists are intentionally partial.

The sections below explain how to rebuild or extend the Wikidata catalogue.

### Add movies released from 2010 onward with TMDB

For this noncommercial project, get a TMDB **API Read Access Token** from
[TMDB API settings](https://www.themoviedb.org/settings/api). Run this from the project
directory in the same virtual environment used to start WatchTogether:

```powershell
.\.venv\Scripts\python.exe -m watchtogether.import_tmdb --prompt-token
```

The prompt hides the token. For unattended imports the command reads `TMDB_TOKEN`
from the environment. The default import adds up to 250 released films, ordered
by popularity, in the first 50 discovery pages. Use `--limit` or `--max-pages`
to adjust the batch. It skips known TMDB or IMDb IDs, and checks the title
and release year when an existing record lacks a TMDB ID.

The combined catalogue is written to `instance/tmdb-catalogue.json` (or the
configured `WATCHTOGETHER_DATA_DIR`). This keeps the shipped catalogue and its film
IDs intact. Repeating the command extends the combined catalogue. Restart
WatchTogether and check `/api/health` for the new film count. If the server
sets `WATCHTOGETHER_CATALOG` explicitly, point it to the combined file.
The generated catalogue stays in runtime storage rather than Git.

A separate importer fetches real Wikidata records in small SPARQL batches. Wikimedia refuses scripts that do not say who runs them (HTTP 403), so first set a contact e-mail address or URL. It is sent to Wikidata in the User-Agent header and is not stored in the project:

```bash
setx WATCHTOGETHER_CONTACT "you@example.com"     # Windows, then open a new terminal
export WATCHTOGETHER_CONTACT="you@example.com"   # macOS/Linux
```

Start small, then check the records (duplicate IDs, missing title/year/genres/directors/actors, SHACL):

```bash
python -m watchtogether.import_wikidata --limit 100
python -m watchtogether.validate_catalog
```

For the proposal's intended data volume:

```bash
python -m watchtogether.import_wikidata --limit 10000 --batch-size 100
```

The importer keeps English-labeled films with a publication year, director, cast member, and genre. It preserves Wikidata identifiers for imported films and people, normalizes genre labels into local categories, saves progress after each batch, retries temporary service errors, and validates/export the RDF graph with SHACL. Run the same command to resume. It writes `data/wikidata.json` and a Turtle export beside it; it preserves `data/catalog.json`.

Restart the app after importing. It automatically uses `data/wikidata.json` if it exists. To choose a different catalogue, set the `WATCHTOGETHER_CATALOG` environment variable to its absolute path. `GET /api/health` reports the actual film count and data source. A partially completed import can be used, but it may offer fewer matches.

If a catalogue change removes selected entities, affected profiles are marked unfinished and their groups return to collecting tastes. Save updated tastes before starting the next round.

Live Wikidata access depends on connectivity and the public endpoint. The included test suite verifies the importer with controlled SPARQL responses. A live import of 10,000 valid films was completed and validated on 15 November 2026; see `docs/IMPORT_REPORT.md` for the count, validation results, timings and known limits.

## How the recommendations work

1. SPARQL queries match movies to each member's liked entities. A liked film connects to itself and films sharing a genre, director, or cast member. Liked actors/directors match films they appear in or direct. Genres include their subgenres: the startup step stores each film's genres plus every parent genre (`wt:inGenre`), so queries need no property paths.
2. A disliked genre excludes films in that genre or any of its subgenres; a disliked person excludes their films. A disliked film excludes that exact film, rather than every film resembling it.
3. Each remaining film must match **at least one like from every member**. Otherwise it is excluded.
4. A member's match is the fraction of their weighted likes that connect to that film. Person preferences have weight 2; genre and film preferences have weight 1. Each input like counts at most once, even if several graph paths match it.
5. The group score is `100 × (0.6 × lowest member match + 0.4 × average member match)`.
6. Return up to five films, highest score first. Films with equal scores are ordered by how well known they are (the number of Wikipedia language editions with an article about the film, stored as `sitelinks` by `python -m watchtogether.add_popularity`), then by title. If none qualify, the host can explicitly start a compromise ballot. It still respects every Avoid. It requires at least one guest to match and ranks by how many guests match, then by taste score. If no film qualifies even then, the group can review its tastes and try again.

Subgenres come from a small hand-written table (slasher, zombie and vampire are horror; cyberpunk is science fiction, ...) plus the genre names themselves: an imported genre such as `comedy-horror` or `spaghetti-western` is a kind of every catalogue genre spelled inside it. Without this, a horror dislike let 122 of the 10,000 films through (`python -m watchtogether.genre_audit` lists every genre).

Each shortlist card says how every like reaches the film: `this film`, `directs it`, `in the cast`, `via Psychological Thriller` (a subgenre), or for a liked film `same director: …; shared cast: …; shared genre: …`.

These percentages describe graph preference overlap. They are **not measured probabilities of enjoyment**. No language-model API, machine-learning training, or paid key is needed. The supplied OWL ontology describes the domain; the implemented inference is the explicit genre hierarchy, materialised for SPARQL at startup, rather than a general OWL reasoner.

## Project files

```text
app.py                         Run the Python server
watchtogether/api.py            Routes, membership, profiles, voting, expiry task
watchtogether/db.py             SQLite schema and atomic transactions
watchtogether/graph.py          RDF graph construction, SHACL, SPARQL
watchtogether/recommender.py    Group scoring and explanations
watchtogether/import_wikidata.py Resumable external-data importer
watchtogether/validate_catalog.py Duplicate/missing-field and SHACL checks for a catalogue
watchtogether/add_images.py      Poster and picture links for imported films (Wikimedia, TMDB)
watchtogether/add_popularity.py  Wikipedia article counts, used to order tied films
watchtogether/cleanup.py        Scheduled deletion command
watchtogether/examples.py       Worked example groups with expected shortlists
watchtogether/benchmark.py      Repeatable timing for groups of 2, 4 and 8
watchtogether/genre_audit.py    What a genre dislike removes, before/after the genre tree
data/wikidata.json             10,000 films imported from Wikidata (used by default)
data/catalog.json              80-film offline starter catalogue
data/ontology.ttl               OWL domain vocabulary
data/shapes.ttl                 Film and closed-profile SHACL constraints
static/                        Browser interface
tests/                         API, recommendation, concurrency, importer tests
docs/                          Design, verification, and API notes
```

Runtime room data is created in `instance/watchtogether.sqlite3`. It is not bundled in this download. `WATCHTOGETHER_DATA_DIR` selects a different runtime directory. Movie JSON is the durable film-data source; the Oxigraph query index is rebuilt in memory at startup. This keeps this version easy to run with a single server process.

## Run the tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

Tests create isolated temporary databases and do not call the live Wikidata service. `tests/test_big_catalogue.py` repeats the recommendation checks on `data/wikidata.json` (about 30 s to load) and is skipped when that file is absent.

To exercise the pages in desktop and phone-sized Chromium, install the Python requirements above and run the browser suite from the project directory with Node.js available.

```bash
npm ci
npx playwright install chromium
npm run test:browser
```

Playwright starts an isolated copy of WatchTogether on port 8769 using the starter catalogue. It checks the home and collection, sample room voting, planner, Movie Connections, Movie Finder, and Help Me Pick. For pages with movie photos, it verifies poster loading and the fallback when an image fails. The Python suite checks page routes, local scripts and styles, and API documentation. Set `WATCHTOGETHER_TEST_BROWSER=chrome` in your environment to use an installed Chrome instead of downloading Playwright Chromium.

## Examples and measurements

```bash
python -m watchtogether.examples            # shared, conflicting, no-overlap and liked-film groups
python -m watchtogether.benchmark --repeats 10 --out docs/performance/after.json
python -m watchtogether.benchmark --compare docs/performance/baseline.json docs/performance/after.json
python -m watchtogether.genre_audit
```

Results are written up in `docs/EXAMPLES.md` and `docs/PERFORMANCE_REPORT.md`.

## Expiry when the server is not running

An open, authenticated group page counts as activity. Anonymous invitation views do not refresh expiry. Expired groups cannot be revived by a read or join request.

For cleanup independent of the web server, schedule this command with cron or Windows Task Scheduler:

```bash
python -m watchtogether.cleanup
```

Deletion cascades to group members, saved profile RDF, votes and recommendations. SQLite secure deletion and WAL checkpoints are enabled. External backups, if you make them yourself, need their own retention policy.

## API and deployment notes

Interactive API documentation is at `/api/docs` when internet access is available for its Swagger UI assets; the JSON schema is at `/api/openapi.json`. Endpoint notes are in `docs/API.md`.

For an internet deployment, see the hosting and restart settings above. Configure request rate limits at the public proxy for a long-running deployment. Membership uses random bearer credentials stored as hashes on the server; it does not verify real-world identity. “One vote” means one vote per membership.

Course milestones still requiring your team: real-group usability/satisfaction studies, team review, and repository release. No claimed survey results or team approvals are fabricated.

## Technical references

- [FastAPI](https://fastapi.tiangolo.com/)
- [RDFLib](https://rdflib.readthedocs.io/)
- [Oxigraph Python API](https://pyoxigraph.readthedocs.io/)
- [pySHACL](https://github.com/RDFLib/pySHACL)
- [Wikidata Query Service](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service)
- [Wikidata movie properties](https://www.wikidata.org/wiki/Wikidata:WikiProject_Movies/Properties)

Wikidata structured data is CC0. This project does not include film files, poster image files, or streaming availability data.

### Film pictures

```bash
python -m watchtogether.add_images
```

This stores a picture address (never the image file) for each imported film. Without further setup it uses Wikidata's free Wikimedia Commons images, which cover about 18% of films and are often stills rather than posters. For real posters, create a free account at themoviedb.org, copy its "API Read Access Token" into the `TMDB_TOKEN` environment variable, and run the command again. TMDB requires the notice "This product uses the TMDB API but is not endorsed or certified by TMDB" wherever its images are shown. Films without a picture keep the built-in genre artwork. The delivered dataset has picture addresses for 9,917 of its 10,000 films (9,909 from TMDB).
