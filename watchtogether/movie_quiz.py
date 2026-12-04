"""Build mood-ranked shortlists with strict release-year and runtime filters."""
import json
from collections import defaultdict
from math import log2
from typing import Literal

from pydantic import BaseModel, Field

from .artwork import load_artwork, with_artwork

from .graph import ROOT, label_genre
from .movie_story import folded, title_key
from .quiz_ratings import MIN_RATING_VOTES, load_ratings
from .recommender import fame


Mood = Literal["light", "adventure", "thoughtful", "suspense", "romantic", "any"]
Era = Literal["classic", "1990s", "2000s", "2010s", "2020s", "any"]
Discovery = Literal["popular", "hidden", "any"]
ExcludedGenre = Literal["action", "animation", "comedy", "crime", "documentary", "drama",
                        "fantasy", "horror", "musical", "romance", "science-fiction", "thriller"]
PICK_COUNT = 3

# A supporting genre can qualify a film, but cannot outweigh a central genre.
# Use the strongest match so catalogues with longer tag lists have no advantage.
MOOD_GENRES = {
    "light": {"comedy": 3, "family": 2, "animation": 1},
    "adventure": {"adventure": 3, "action": 3, "fantasy": 2, "science-fiction": 2},
    "thoughtful": {"documentary": 3, "historical": 3, "history": 3, "biographical": 3,
                   "coming-of-age": 2, "drama": 2},
    "suspense": {"thriller": 3, "mystery": 3, "horror": 3, "crime": 1},
    "romantic": {"romantic-comedy": 3, "romantic-drama": 3, "romance": 2},
    "any": {},
}
HEAVY_GENRES = {"horror", "war", "thriller", "crime", "tragedy"}
HIGH_INTENSITY_GENRES = {"action", "horror", "thriller"}
FAMILY_GENRES = {"family", "childrens"}
DRAMATIC_GENRES = {"drama", "romance"}
QUIZ_METADATA = ROOT / "data/movie-quiz-metadata.json"
ERA_YEARS = {
    "classic": (None, 1989),
    "1990s": (1990, 1999),
    "2000s": (2000, 2009),
    "2010s": (2010, 2019),
    "2020s": (2020, 2029),
    "any": (None, None),
}


class QuizRequest(BaseModel):
    mood: Mood
    max_runtime: Literal[95, 120, 150] | None
    era: Era
    discovery: Discovery
    excluded_genres: list[ExcludedGenre] = Field(default_factory=list, max_length=12)
    min_imdb_rating: Literal[7, 7.5, 8] | None = None
    highest_rated: bool = False
    offset: int = Field(default=0, ge=0)


def mood_match(mood, genres):
    if mood == "any":
        return 0, ()
    weights = MOOD_GENRES[mood]
    score = max((weight for genre, weight in weights.items() if genre in genres), default=0)
    matches = tuple(genre for genre, weight in weights.items() if weight == score and genre in genres)
    if mood == "light":
        if "horror" in genres or (score == 1 and "drama" in genres):
            return 0, ()
        if genres & HEAVY_GENRES:
            score = min(score, 1)
    elif mood == "adventure" and score:
        if "horror" in genres:
            # A sci-fi monster film can otherwise pass solely for its setting.
            score = 1 if score == 3 else 0
        elif "adventure" in genres and genres & {"action", "fantasy", "science-fiction"}:
            score = 4 if not genres & FAMILY_GENRES else 3
        if "comedy" in genres and genres & FAMILY_GENRES:
            score = min(score, 2)
    elif mood == "suspense" and score == 1 and "comedy" in genres:
        return 0, ()
    elif mood == "thoughtful" and matches == ("drama",):
        if genres & HIGH_INTENSITY_GENRES:
            score = 1
        elif not genres & {"comedy", "comedy-drama"}:
            score = 3
    elif mood == "romantic" and (
        "horror" in genres or ("adventure" in genres and genres & FAMILY_GENRES)
    ):
        score = min(score, 1)
    return score, matches


def rated_mood_match(mood, imdb_genres, catalogue_genres):
    genres = imdb_genres or catalogue_genres
    strength, matches = mood_match(mood, genres)
    if mood == "adventure":
        if genres & DRAMATIC_GENRES and not genres & {"action", "adventure"}:
            return 0, ()
        if {"animation", "comedy"} <= genres and not catalogue_genres & set(MOOD_GENRES[mood]):
            return 0, ()
    elif mood == "light" and catalogue_genres & (HEAVY_GENRES | {"black-comedy", "erotic"}):
        return 0, ()
    elif mood == "romantic" and "comedy-drama" in catalogue_genres:
        if not catalogue_genres & {"romantic-comedy", "romantic-drama"}:
            return 0, ()
    return strength, matches


def quiz_catalogue(finder, graph, records):
    """Apply the bundled film supplement without mutating Movie Finder's catalogue."""
    films = dict(finder.films)
    genres = dict(finder.movie_genres)
    by_title = defaultdict(list)
    for film_id, film in films.items():
        by_title[title_key(film["title"], film["year"])].append(film_id)

    for record in records:
        film_id = record["id"]
        if film_id not in films:
            if "title" not in record:
                continue
            key = title_key(record["title"], record["year"])
            directors = set(map(folded, record["directors"]))
            for candidate in by_title[key]:
                if directors.intersection(map(folded, films[candidate]["directors"])):
                    film_id = candidate
                    break

        if film_id in films:
            film = films[film_id]
            updated = dict(film)
            if not film.get("runtime_minutes"):
                updated["runtime_minutes"] = record["runtime_minutes"]
            if fame(record) > fame(film):
                updated["sitelinks"] = record["sitelinks"]
            if not film.get("image") and record.get("image"):
                updated["image"] = record["image"]
            if "animation" in record.get("genres", []) and "animation" not in genres[film_id]:
                updated["genres"] = [*film["genres"], "animation"]
                genres[film_id] = genres[film_id] | {"animation"}
            films[film_id] = updated
        else:
            films[film_id] = record
            by_title[key].append(film_id)
            genres[film_id] = {parent for genre in record["genres"] for parent in graph.ancestors(genre)}
    return films, genres


class MovieQuiz:
    def __init__(self, finder, graph=None, data_dir=None):
        if graph is not None and graph.catalog_path.resolve() == ROOT / "data/wikidata.json" and QUIZ_METADATA.is_file():
            records = json.loads(QUIZ_METADATA.read_text(encoding="utf-8"))["films"]
            self.films, genres = quiz_catalogue(finder, graph, records)
        else:
            self.films, genres = finder.films, finder.movie_genres
        artwork = graph.artwork if graph is not None else load_artwork()
        self.films = {film_id: with_artwork(film, artwork) for film_id, film in self.films.items()}
        self.genres = genres
        self.ratings = load_ratings(data_dir, self.films) if data_dir is not None else {}
        self.imdb_available = any(rating["votes"] >= MIN_RATING_VOTES for rating in self.ratings.values())
        self.imdb_genres = {
            film_id: tuple("science-fiction" if tag == "sci-fi" else tag for tag in rating["genres"])
            for film_id, rating in self.ratings.items() if rating["genres"]
        }
        self.imdb_genre_sets = {
            film_id: {parent for tag in tags for parent in (graph.ancestors(tag) if graph is not None else (tag,))}
            for film_id, tags in self.imdb_genres.items()
        }
        self.coverage = {film_id: fame(film) for film_id, film in self.films.items()}
        self.moods = {
            mood: {film_id: mood_match(mood, film_genres) for film_id, film_genres in genres.items()}
            for mood in MOOD_GENRES
        }

    def _matches(self, answers):
        first_year, last_year = ERA_YEARS[answers.era]
        excluded = set(answers.excluded_genres)
        use_imdb = answers.highest_rated or answers.min_imdb_rating is not None
        for film_id, film in self.films.items():
            imdb_genres = self.imdb_genre_sets.get(film_id, ())
            if not excluded.isdisjoint(self.genres[film_id]) or not excluded.isdisjoint(imdb_genres):
                continue
            if use_imdb:
                rating = self.ratings.get(film_id)
                if (not rating or rating["votes"] < MIN_RATING_VOTES
                        or rating["score"] < (answers.min_imdb_rating or 0)):
                    continue
            if answers.max_runtime is not None:
                runtime = film.get("runtime_minutes")
                if type(runtime) is not int or not 0 < runtime <= answers.max_runtime:
                    continue
            year = film["year"]
            if (first_year is not None and year < first_year) or (last_year is not None and year > last_year):
                continue
            strength, genres = self.moods[answers.mood][film_id]
            if use_imdb and answers.mood != "any":
                strength, genres = rated_mood_match(answers.mood, imdb_genres, self.genres[film_id])
                if strength < 2:
                    continue
            if strength or answers.mood == "any":
                yield film, strength, genres

    def _rank(self, match, answers):
        film, strength, _ = match
        discovery = answers.discovery
        coverage = self.coverage[film["id"]]
        curated = film.get("source") == "Hand-curated starter catalogue"
        # Known, moderately covered movies suit discovery better than the least documented entries.
        if discovery == "hidden":
            discovery_rank = (0, abs(log2(coverage / 20))) if coverage else (1, not curated)
        else:
            # A deliberately selected starter film has editorial evidence even without sitelinks.
            familiarity = coverage or (36 if curated else 0)
            discovery_rank = (0, -(familiarity if discovery == "popular" else min(familiarity, 36)))
        tie_breakers = (-film["year"], film["title"].casefold(), film["id"])
        if answers.highest_rated:
            rating = self.ratings[film["id"]]
            return -strength, -rating["score"], discovery_rank, -rating["votes"], *tie_breakers
        return -strength, discovery_rank, *tie_breakers

    def _card(self, film, strength, matched_genres, answers):
        runtime = film.get("runtime_minutes")
        tags = film["genres"]
        if answers.highest_rated or answers.min_imdb_rating is not None:
            tags = self.imdb_genres.get(film["id"], tags)
        genres = [label_genre(genre) for genre in tags[:4]]
        reasons = []
        if matched_genres:
            label = "Mood match" if strength > 1 else "Broader mood match"
            reasons.append(f"{label}: {', '.join(map(label_genre, matched_genres))}.")
        if answers.max_runtime is not None:
            reasons.append(f"Fits your {answers.max_runtime}-minute limit at {runtime} minutes.")
        if answers.era != "any":
            reasons.append(f"Released in {film['year']}, within your chosen era.")
        coverage = self.coverage[film["id"]]
        if coverage and answers.discovery != "any":
            noun = "link" if coverage == 1 else "links"
            reasons.append(f"Wikidata lists {coverage} Wikimedia {noun} for this film.")
        elif not coverage and film.get("source") == "Hand-curated starter catalogue":
            reasons.append("Selected for the WatchTogether starter collection.")
        if not reasons:
            reasons.append("Catalogue genres: " + ", ".join(genres) + "." if genres else f"Released in {film['year']}.")
        return {
            "id": film["id"], "title": film["title"], "year": film["year"],
            "runtime": runtime, "image": film.get("image"), "genres": genres,
            "directors": film["directors"][:3], "reasons": reasons,
            "imdb": self.ratings.get(film["id"]),
            "artwork_credit": film.get("artwork_credit"),
        }

    def _adjustments(self, answers, total):
        changes = []
        if answers.era != "any":
            changes.append(("era", "any", "Try any era"))
        if answers.max_runtime is not None:
            if answers.max_runtime < 150:
                next_limit = 120 if answers.max_runtime == 95 else 150
                changes.append(("max_runtime", next_limit, f"Allow up to {next_limit} min"))
            changes.append(("max_runtime", None, "Remove the time limit"))
        if answers.mood != "any":
            changes.append(("mood", "any", "Try any mood"))

        suggestions = []
        for field, value, label in changes:
            updated = answers.model_copy(update={field: value})
            count = sum(1 for _ in self._matches(updated))
            if count > total:
                suggestions.append({"field": field, "value": value, "label": label, "count": count})
        return suggestions

    def recommend(self, answers):
        matches = sorted(self._matches(answers), key=lambda match: self._rank(match, answers))
        end = answers.offset + PICK_COUNT
        return {
            "films": [self._card(film, strength, genres, answers)
                      for film, strength, genres in matches[answers.offset:end]],
            "total": len(matches),
            "previous_offset": max(0, answers.offset - PICK_COUNT) if answers.offset else None,
            "next_offset": end if end < len(matches) else None,
            "suggestions": self._adjustments(answers, len(matches)) if len(matches) < PICK_COUNT else [],
            "has_coverage": any(self.coverage[film["id"]] for film, _, _ in matches),
        }
