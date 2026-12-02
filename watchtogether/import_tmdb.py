"""Append released movies from TMDB to a local WatchTogether catalogue."""
import argparse
from datetime import date
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import time
import unicodedata

import httpx

from .add_images import TMDB_API, TMDB_ENV, TMDB_IMAGES
from .graph import GraphStore, ROOT, TMDB_CATALOGUE_NAME, bundled_catalogue, slug
from .validate_catalog import check_records

TMDB_ROOT = TMDB_API.removesuffix("movie/")
FIRST_RELEASE = date(2010, 1, 1)


def get_json(client, endpoint, *, params=None, missing_ok=False):
    for attempt in range(3):
        response = client.get(TMDB_ROOT + endpoint, params=params)
        if response.status_code in (401, 403):
            raise ValueError(f"TMDB refused API access. Check your {TMDB_ENV} read-access token.")
        if response.status_code == 404 and missing_ok:
            return None
        if response.status_code in (429, 502, 503, 504) and attempt < 2:
            retry_after = response.headers.get("Retry-After", "")
            delay = int(retry_after) if retry_after.isdecimal() else 2 ** (attempt + 1)
            if delay <= 60:
                time.sleep(delay)
                continue
        response.raise_for_status()
        return response.json()


def release_date(movie):
    try:
        return date.fromisoformat(movie.get("release_date", ""))
    except (TypeError, ValueError):
        return date.min


def movie_titles(movie, year):
    for key in ("title", "original_title"):
        title = unicodedata.normalize("NFKC", movie.get(key) or "").casefold()
        normalized = "".join(char for char in title if char.isalnum())
        if normalized:
            yield normalized, year


def people(credits):
    names = {}
    for row in credits:
        name = (row.get("name") or "").strip()
        person_id = row.get("id")
        if name and type(person_id) is int and person_id > 0:
            names.setdefault(f"person:tmdb-{person_id}", name)
    return list(names.values()), list(names)


def film_record(movie, languages):
    movie_id = movie["id"]
    title = (movie.get("title") or "").strip()
    credits = movie.get("credits") or {}
    directors, director_ids = people(row for row in credits.get("crew", []) if row.get("job") == "Director")
    cast, cast_ids = people(credits.get("cast", []))
    genres = list(dict.fromkeys(slug(genre["name"]) for genre in movie.get("genres", [])))
    genres = [genre for genre in genres if genre]
    if not all((title, directors, cast, genres)):
        return None
    film = {
        "id": f"film:tmdb-{movie_id}",
        "tmdb_id": str(movie_id),
        "title": title,
        "year": release_date(movie).year,
        "directors": directors,
        "directors_ids": director_ids,
        "cast": cast[:20],
        "cast_ids": cast_ids[:20],
        "genres": genres,
        "source": "TMDB",
        "tmdb_checked": True,
    }
    original_title = movie.get("original_title")
    if original_title and original_title != title:
        film["original_title"] = original_title
    imdb_id = movie.get("imdb_id")
    if isinstance(imdb_id, str) and re.fullmatch(r"tt\d+", imdb_id):
        film["imdb_id"] = imdb_id
    runtime = movie.get("runtime")
    if type(runtime) is int and runtime > 0:
        film["runtime_minutes"] = runtime
    language = languages.get(movie.get("original_language"))
    if language:
        film["languages"] = [language]
    poster = movie.get("poster_path")
    if isinstance(poster, str) and re.fullmatch(r"/[\w.-]+", poster):
        film["image"], film["image_source"] = TMDB_IMAGES + poster, "TMDB"
    return film


def collect_movies(client, existing, *, limit, max_pages, through):
    ids = {film["id"] for film in existing}
    tmdb_ids = {str(film["tmdb_id"]) for film in existing if film.get("tmdb_id")}
    imdb_ids = {film["imdb_id"] for film in existing if film.get("imdb_id")}
    unlinked_titles = {
        key for film in existing if not film.get("tmdb_id")
        for key in movie_titles(film, film["year"])
    }
    language_rows = get_json(client, "configuration/languages")
    languages = {row["iso_639_1"]: row["english_name"] for row in language_rows if row.get("english_name")}
    additions = []
    seen = set()
    params = {
        "primary_release_date.gte": FIRST_RELEASE.isoformat(),
        "primary_release_date.lte": through.isoformat(),
        "include_adult": "false",
        "include_video": "false",
        "sort_by": "popularity.desc",
        "language": "en-US",
    }
    for page in range(1, max_pages + 1):
        results = get_json(client, "discover/movie", params={**params, "page": page})
        for candidate in results["results"]:
            movie_id = candidate["id"]
            if type(movie_id) is not int or movie_id < 1:
                continue
            if movie_id in seen or str(movie_id) in tmdb_ids or f"film:tmdb-{movie_id}" in ids:
                continue
            seen.add(movie_id)
            released = release_date(candidate)
            if not FIRST_RELEASE <= released <= through or candidate.get("adult") or candidate.get("video"):
                continue
            if unlinked_titles.intersection(movie_titles(candidate, released.year)):
                continue
            details = get_json(client, f"movie/{movie_id}",
                               params={"append_to_response": "credits", "language": "en-US"}, missing_ok=True)
            if not details:
                continue
            released = release_date(details)
            if (details.get("id") != movie_id or not FIRST_RELEASE <= released <= through
                    or details.get("adult") or details.get("video")
                    or details.get("imdb_id") in imdb_ids
                    or unlinked_titles.intersection(movie_titles(details, released.year))):
                continue
            film = film_record(details, languages)
            if film is None:
                continue
            additions.append(film)
            if film.get("imdb_id"):
                imdb_ids.add(film["imdb_id"])
            if len(additions) == limit:
                return additions
        if not results["results"] or page >= results["total_pages"]:
            break
    return additions


def import_catalogue(base, output, token, *, limit=250, max_pages=50, through=None, transport=None):
    """Save only a fully validated catalogue, reusing any prior output on subsequent imports."""
    current = output if output.is_file() else base
    catalogue = json.loads(current.read_text(encoding="utf-8"))
    films = catalogue["films"]
    if problems := check_records(films):
        raise ValueError(f"Existing catalogue has invalid records: {', '.join(problems)}")
    headers = {"Accept": "application/json", "Authorization": "Bearer " + token}
    with httpx.Client(headers=headers, timeout=30, transport=transport) as client:
        new_films = collect_movies(client, films, limit=limit, max_pages=max_pages, through=through or date.today())
    if not new_films:
        return 0, len(films)
    merged = films + new_films
    if problems := check_records(merged):
        raise ValueError(f"Import produced invalid records: {', '.join(problems)}")
    source = catalogue["source"]
    expanded = {**catalogue, "films": merged, "source": source if source.endswith(" + TMDB") else source + " + TMDB"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        temporary.write_text(json.dumps(expanded, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        GraphStore(temporary)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return len(new_films), len(merged)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    data_dir = Path(os.environ.get("WATCHTOGETHER_DATA_DIR", ROOT / "instance"))
    base = Path(os.environ.get("WATCHTOGETHER_CATALOG") or bundled_catalogue())
    parser.add_argument("--base", type=Path, default=base, help="Existing catalogue for the first import")
    parser.add_argument("--output", type=Path, default=data_dir / TMDB_CATALOGUE_NAME,
                        help="Combined catalogue to write or extend")
    parser.add_argument("--limit", type=int, default=250, help="Maximum number of new movies to add")
    parser.add_argument("--max-pages", type=int, default=50, help="Maximum number of discovery pages to check")
    parser.add_argument("--prompt-token", action="store_true", help="Read the token without echoing it")
    args = parser.parse_args()
    if args.limit < 1 or not 1 <= args.max_pages <= 500:
        parser.error("--limit must be positive and --max-pages must be between 1 and 500")
    token = (getpass("TMDB API Read Access Token: ") if args.prompt_token else os.environ.get(TMDB_ENV, "")).strip()
    if not token:
        parser.error(f"Set {TMDB_ENV} or use --prompt-token")
    try:
        added, total = import_catalogue(args.base, args.output, token, limit=args.limit, max_pages=args.max_pages)
    except (httpx.HTTPError, ValueError, KeyError, OSError) as error:
        sys.exit(f"TMDB import stopped: {error}")
    if added:
        print(f"Added {added:,} movies from TMDB. {total:,} total in {args.output}. Restart WatchTogether to load them.")
    else:
        print(f"No new eligible movies found within the scan limit. Catalogue has {total:,} movies.")


if __name__ == "__main__":
    main()
