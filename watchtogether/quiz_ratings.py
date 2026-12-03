"""Prepare an IMDb ratings cache for a private, non-commercial local preview."""
import argparse
import csv
import gzip
import json
import os
import re
from collections import defaultdict
from pathlib import Path

import httpx

from .graph import ROOT
from .movie_story import title_key


MIN_RATING_VOTES = 1000
CACHE_PATH = Path("imdb/quiz-ratings.json")
IMDB_ID = re.compile(r"tt\d+")


def tsv(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as source:
        yield from csv.DictReader(source, delimiter="\t", quoting=csv.QUOTE_NONE)


def build_index(films, ratings_path, basics_path):
    keys = {film_id: title_key(film["title"], film["year"]) for film_id, film in films.items()}
    wanted = set(keys.values())
    years = {str(film["year"]) for film in films.values()}
    explicit_ids = {film.get("imdb_id") for film in films.values() if film.get("imdb_id")}
    candidates = defaultdict(set)
    genres_by_title = {}
    for row in tsv(basics_path):
        if row["titleType"] != "movie":
            continue
        imdb_id = row["tconst"]
        matched = imdb_id in explicit_ids
        if row["startYear"] in years:
            for title in {row["primaryTitle"], row["originalTitle"]}:
                key = title_key(title, row["startYear"])
                if key in wanted:
                    candidates[key].add(imdb_id)
                    matched = True
        if matched:
            genres_by_title[imdb_id] = [genre.lower() for genre in row["genres"].split(",") if genre != r"\N"]

    matches_by_film = {}
    for film_id, film in films.items():
        key = keys[film_id]
        imdb_id = film.get("imdb_id", "")
        if not IMDB_ID.fullmatch(str(imdb_id)):
            matches = candidates[key]
            if len(matches) != 1:
                continue
            imdb_id = next(iter(matches))
        matches_by_film[film_id] = imdb_id
    wanted_ids = set(matches_by_film.values())
    ratings = {
        row["tconst"]: {"id": row["tconst"], "score": float(row["averageRating"]), "votes": int(row["numVotes"])}
        for row in tsv(ratings_path) if row["tconst"] in wanted_ids
    }
    return {film_id: {"title_key": keys[film_id], "genres": genres_by_title.get(imdb_id, []), **ratings[imdb_id]}
            for film_id, imdb_id in matches_by_film.items() if imdb_id in ratings}


def load_ratings(data_dir, films):
    path = data_dir / CACHE_PATH
    if not path.is_file():
        return {}
    records = json.loads(path.read_text(encoding="utf-8"))
    result = {}
    for film_id in films.keys() & records.keys():
        film, record = films[film_id], records[film_id]
        if record["title_key"] == title_key(film["title"], film["year"]):
            result[film_id] = {**{key: record[key] for key in ("id", "score", "votes")},
                               "genres": record.get("genres", [])}
    return result


def download_dataset(folder, filename, refresh):
    path = folder / filename
    if refresh or not path.is_file():
        temporary = path.with_suffix(".part")
        with httpx.stream("GET", "https://datasets.imdbws.com/" + filename,
                          timeout=60, follow_redirects=True) as response:
            response.raise_for_status()
            with temporary.open("wb") as output:
                for chunk in response.iter_raw():
                    output.write(chunk)
        temporary.replace(path)
    return path


def main():
    from .graph import GraphStore, TMDB_CATALOGUE_NAME, bundled_catalogue
    from .movie_finder import MovieFinder
    from .movie_quiz import MovieQuiz

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=os.environ.get("WATCHTOGETHER_DATA_DIR", ROOT / "instance"))
    parser.add_argument("--catalogue", type=Path, default=os.environ.get("WATCHTOGETHER_CATALOG"))
    parser.add_argument("--refresh", action="store_true", help="Download fresh IMDb files before rebuilding the cache.")
    args = parser.parse_args()
    target = args.data_dir / CACHE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    expanded = args.data_dir / TMDB_CATALOGUE_NAME
    graph = GraphStore(args.catalogue or (expanded if expanded.is_file() else bundled_catalogue()))
    films = MovieQuiz(MovieFinder(graph), graph).films
    ratings = download_dataset(target.parent, "title.ratings.tsv.gz", args.refresh)
    basics = download_dataset(target.parent, "title.basics.tsv.gz", args.refresh)
    index = build_index(films, ratings, basics)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(index), encoding="utf-8")
    temporary.replace(target)
    print(f"Cached IMDb ratings for {len(index):,} of {len(films):,} quiz films.")


if __name__ == "__main__":
    main()
