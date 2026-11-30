"""Interpret catalogue requests and explain the films that satisfy them."""
import json
import re
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .graph import ROOT, label_genre
from .movie_story import StorySearch, title_key
from .recommender import fame


class FinderFilter(BaseModel):
    kind: Literal["genre", "exclude_genre", "language", "origin", "actor", "director",
                  "min_year", "max_year", "max_runtime"]
    value: str = Field(min_length=1, max_length=150)


class FinderRequest(BaseModel):
    query: str | None = Field(default=None, min_length=1, max_length=500)
    filters: list[FinderFilter] | None = Field(default=None, max_length=24)
    story: str = Field(default="", max_length=500)
    offset: int = Field(default=0, ge=0, le=100000)

    @model_validator(mode="after")
    def choose_input(self):
        if (self.query is None) == (self.filters is None):
            raise ValueError("Provide a request or a set of filters")
        if self.query is not None and not self.query.strip():
            raise ValueError("Enter a movie request")
        if self.query is not None and self.story:
            raise ValueError("Story text accompanies filter edits only")
        return self


NUMERIC = {"min_year", "max_year", "max_runtime"}
EXTRAS = re.compile(r"\b(?:find|show|give|recommend|suggest|looking|for|me|some|a|an|the|"
                    r"movie|movies|film|films|i|want|would|like|please|and|but|in|from)\b")
STORY_MARKER = re.compile(r"\b(?:about|where|in which)\b|\b(?:plot|story)\s*:")
ORIGIN_TERMS = {"american": "American", "united states": "American", "usa": "American",
                "british": "British", "canadian": "Canadian", "australian": "Australian",
                "hong kong": "Hong Kong", "south korean": "South Korean", "bollywood": "Bollywood"}


def vocabulary_pattern(words):
    return "|".join(re.escape(word) for word in sorted(words, key=lambda word: (-len(word), word)))


def finder_films(graph):
    """Keep extra Finder entries separate from rooms, connections, and catalogue validation."""
    films = dict(graph.movies)
    existing_titles = {title_key(film["title"], film["year"]) for film in films.values()}
    if graph.catalog_path.resolve() == ROOT / "data/wikidata.json":
        starter = json.loads((ROOT / "data/catalog.json").read_text(encoding="utf-8"))["films"]
        metadata = json.loads((ROOT / "data/movie-filter-metadata.json").read_text(encoding="utf-8"))["films"]
        for film in starter:
            if title_key(film["title"], film["year"]) not in existing_titles:
                films[film["id"]] = {**metadata.get(film["id"], {}), **film}
    if title_key("War Dogs", 2016) not in existing_titles:
        films["finder:war-dogs-2016"] = {
            "id": "finder:war-dogs-2016", "title": "War Dogs", "year": 2016,
            "runtime_minutes": 114, "languages": ["English"], "genres": ["crime", "comedy", "drama"],
            "directors": ["Todd Phillips"], "cast": ["Jonah Hill", "Miles Teller", "Ana de Armas", "Bradley Cooper"],
        }
    return films


class MovieFinder:
    def __init__(self, graph):
        self.films = finder_films(graph)
        self.stories = StorySearch(self.films)
        self.genres = {key[6:]: entity["label"] for key, entity in graph.entities.items()
                       if entity["kind"] == "genre"}
        for movie in self.films.values():
            for tag in movie["genres"]:
                self.genres.setdefault(tag, label_genre(tag))
        self.languages = {lang.casefold(): lang for movie in self.films.values()
                          for lang in movie.get("languages", [])}
        self.genre_terms = {key.replace("-", " "): key for key in self.genres}
        self.genre_terms.update({key: key for key in self.genres})
        for alias, genre in {"sci-fi": "science-fiction", "sci fi": "science-fiction",
                             "romcom": "romantic-comedy", "rom-com": "romantic-comedy"}.items():
            if genre in self.genres:
                self.genre_terms[alias] = genre
        self.people = defaultdict(list)
        self.person_info = {}
        for person_id, entry in graph.entities.items():
            if entry["kind"] == "person":
                self.people[entry["label"].casefold()].append(person_id)
                self.person_info[person_id] = entry
        self.movie_genres = {film_id: {genre for tag in film["genres"] for genre in graph.ancestors(tag)}
                             for film_id, film in self.films.items()}
        self.ids = {film: {role: set(graph.people(film, field))
                           for role, field in (("actor", "cast"), ("director", "directors"))}
                    for film in graph.movies}
        for film_id in self.films.keys() - self.ids.keys():
            film = self.films[film_id]
            self.ids[film_id] = {role: {self._credit_id(role, name) for name in film[field]}
                                 for role, field in (("actor", "cast"), ("director", "directors"))}
        self.order = sorted(self.films, key=self._ranking)

    def _credit_id(self, role, name):
        key = name.casefold()
        choices = self._people_with_role(key, role)
        if len(choices) == 1:
            return choices[0]
        person_id = f"finder:{role}:{key}"
        if not choices:
            self.people[key].append(person_id)
            self.person_info[person_id] = {"label": name, "roles": [role]}
        return person_id

    def _people_with_role(self, name, role):
        return [person for person in self.people.get(name, ()) if role in self.person_info[person]["roles"]]

    def _ranking(self, film_id):
        film = self.films[film_id]
        return -fame(film), -film["year"], film["title"].casefold(), film_id

    def parse(self, query):
        remaining = " ".join(query.casefold().replace("’", "'").split())
        title = re.sub(r"^(?:(?:find|show)(?: me)?|what is)\s+", "", remaining)
        if title_key(title) in self.stories.title_ids:
            return [], [], title
        found = []
        notes = []

        def add(kind, value):
            found.append(FinderFilter(kind=kind, value=str(value)))
            return " "

        remaining = re.sub(
            r"\b(at most|no more than|up to|under|less than)\s+(\d{1,3})\s*(?:minutes?|mins?|m)\b",
            lambda match: add("max_runtime", max(0, int(match[2]) - (match[1] in {"under", "less than"}))),
            remaining,
        )
        remaining = re.sub(r"\bbetween\s+(\d{4})\s+(?:and|to)\s+(\d{4})\b",
                           lambda m: add("min_year", m[1]) + add("max_year", m[2]), remaining)
        year_patterns = [
            ("min_year", r"\b(after|since|from)\s+(\d{4})(?!\w)", "after", 1),
            ("max_year", r"\b(before|through|until)\s+(\d{4})(?!\w)", "before", -1),
        ]
        for kind, pattern, strict, step in year_patterns:
            remaining = re.sub(pattern, lambda m: add(kind, int(m[2]) + (step if m[1] == strict else 0)),
                               remaining)
        remaining = re.sub(r"\b(?:in|released in)\s+(\d{4})\b",
                           lambda m: add("min_year", m[1]) + add("max_year", m[1]), remaining)
        remaining = re.sub(r"\breleased\b", " ", remaining)

        premise = ""
        marker = STORY_MARKER.search(remaining)
        if marker:
            premise = remaining[marker.end():]
            remaining = remaining[:marker.start()]
            # Comma-separated filters can follow free-form story text.
            tail = re.search(r",\s*(?=(?:no|not|without|excluding|avoid|starring|directed by)\b)", premise)
            if tail:
                remaining += " " + premise[tail.end():]
                premise = premise[:tail.start()]

        # Resolve a credited person before matching genre words that may appear in a name.
        boundary = r"(?=\s+(?:and\s+)?(?:directed by|starring|with|without|excluding|no|in)\b|[,;!?]|$)"

        def credit(match):
            role = "director" if match[1] == "directed by" else "actor"
            name = match[2].strip(" .")
            ids = self._people_with_role(name, role)
            if len(ids) == 1:
                return add(role, ids[0])
            if match[1] == "with":
                return match[0]
            notes.append(f'Could not identify a unique {role} for “{name}”.')
            return " "

        remaining = re.sub(r"\bwith\s+(?=no\b)", "", remaining)
        remaining = re.sub(r"\b(directed by|starring|with)\s+(.+?)" + boundary, credit, remaining)
        genre_pattern = vocabulary_pattern(self.genre_terms)
        if genre_pattern:
            genre = rf"(?<![\w-])({genre_pattern})(?![\w-])"
            excluded = rf"\b(?:no|not|without|excluding|avoid)\s+({genre_pattern})(?![\w-])"
            excluded_list = rf"{excluded}(?:(?:\s*,\s*|\s+or\s+)({genre_pattern})(?![\w-]))*"

            def exclude(match):
                phrase = match.string[match.start(1):match.end()]
                for tag in re.finditer(genre, phrase):
                    add("exclude_genre", self.genre_terms[tag[1]])
                return " "

            remaining = re.sub(excluded_list, exclude, remaining)
            # Keep an unsupported negative clause from becoming a positive filter.
            def unknown_exclusion(match):
                notes.append(f'Could not apply the exclusion “{match[0].strip()}”.')
                return " "

            remaining = re.sub(r"\b(?:no|not|without|excluding|avoid)\s+[^,;.!?]+",
                               unknown_exclusion, remaining)
            remaining = re.sub(genre, lambda m: add("genre", self.genre_terms[m[1]]), remaining)
        origins = rf"(?<!\w)({vocabulary_pattern(ORIGIN_TERMS)})(?!\w)"
        remaining = re.sub(origins, lambda match: add("origin", ORIGIN_TERMS[match[1]]), remaining)
        if self.languages:
            language = rf"(?<![\w-])({vocabulary_pattern(self.languages)})(?:-language)?(?![\w-])"
            remaining = re.sub(language, lambda m: add("language", self.languages[m[1]]), remaining)

        leftover = " ".join(EXTRAS.sub(" ", remaining).split()).strip(" ,.;!?-")
        story = " ".join(part for part in (leftover, premise.strip(" ,.;!?-")) if part)
        return self._normalize(found), notes, story

    @staticmethod
    def _normalize(filters):
        unique = {(item.kind, item.value): item for item in filters}
        normalized = [item for item in unique.values() if item.kind not in NUMERIC]
        for kind in ("min_year", "max_year", "max_runtime"):
            values = [int(item.value) for item in unique.values()
                      if item.kind == kind and re.fullmatch(r"[0-9]{1,4}", item.value)]
            if values:
                bound = max(values) if kind == "min_year" else min(values)
                normalized.append(FinderFilter(kind=kind, value=str(bound)))
        return normalized

    def label(self, item):
        kind, value = item.kind, item.value
        if kind in NUMERIC:
            return {"min_year": f"{value} or later", "max_year": f"{value} or earlier",
                    "max_runtime": f"{value} min or less"}[kind]
        if kind in {"genre", "exclude_genre"}:
            return ("No " if kind == "exclude_genre" else "") + self.genres[value]
        if kind == "language":
            if value not in self.languages.values():
                raise KeyError(value)
            return value
        if kind == "origin":
            if value not in ORIGIN_TERMS.values():
                raise KeyError(value)
            return f"Origin: {value}"
        person = self.person_info[value]
        if kind not in person.get("roles", []):
            raise KeyError(value)
        return ("Starring " if kind == "actor" else "Directed by ") + person["label"]

    def _matches(self, film_id, item):
        film = self.films[film_id]
        kind, value = item.kind, item.value
        if kind == "genre":
            return value in self.movie_genres[film_id]
        if kind == "exclude_genre":
            return value not in self.movie_genres[film_id]
        if kind == "language":
            return value in film.get("languages", [])
        if kind == "origin":
            return value == self.stories.origin(film_id)
        if kind in {"actor", "director"}:
            return value in self.ids[film_id][kind]
        if kind == "min_year":
            return film["year"] >= int(value)
        if kind == "max_year":
            return film["year"] <= int(value)
        return film.get("runtime_minutes") is not None and film["runtime_minutes"] <= int(value)

    def search(self, request, page_size=12):
        if request.query is not None:
            filters, notes, story = self.parse(request.query)
        else:
            if any(item.kind in NUMERIC and not re.fullmatch(r"[0-9]{1,4}", item.value)
                   for item in request.filters):
                raise ValueError("Year and runtime filters must be numbers")
            filters, notes, story = self._normalize(request.filters), [], request.story.strip()
        if len(filters) > 24:
            raise ValueError("Use at most 24 filters")
        labels = [self.label(item) for item in filters]
        matched = []
        near = defaultdict(list)
        story_matches = self.stories.rank(story) if story else {}
        if story or filters or request.filters is not None:
            candidates = sorted(story_matches, key=lambda film: (-story_matches[film][0], self._ranking(film))) \
                if story else self.order
            for film_id in candidates:
                missed = [index for index, item in enumerate(filters) if not self._matches(film_id, item)]
                if not missed:
                    matched.append(film_id)
                elif len(missed) == 1:
                    near[missed[0]].append(film_id)
        suggestions = [] if matched else self._suggest(filters, labels, near)
        films = []
        for film_id in matched[request.offset:request.offset + page_size]:
            film = self.films[film_id]
            films.append({
                **{key: film[key] for key in ("id", "title", "year", "directors")},
                "genres": [self.genres[tag] for tag in film["genres"][:3]],
                "image": film.get("image"),
                "runtime": film.get("runtime_minutes"),
                "reasons": labels,
                "story_clues": story_matches[film_id][1] if story else [],
                "story_source": self.stories.source(film_id) if story else None,
            })
        return {"films": films, "total": len(matched), "notes": notes, "suggestions": suggestions,
                "story": story, "indexed_plots": len(self.stories.records),
                "filters": [{**item.model_dump(), "label": label} for item, label in zip(filters, labels)]}

    def _suggest(self, filters, labels, near):
        options = []
        for index, film_ids in near.items():
            item = filters[index]
            if item.kind == "exclude_genre":
                continue
            replacement = None
            if item.kind in NUMERIC:
                key = "runtime_minutes" if item.kind == "max_runtime" else "year"
                values = [self.films[film_id].get(key) for film_id in film_ids]
                values = [value for value in values if value is not None]
                if not values:
                    continue
                nearest = max(values) if item.kind == "min_year" else min(values)
                replacement = FinderFilter(kind=item.kind, value=str(nearest))
                label = f"Change to {self.label(replacement)}"
                count = values.count(nearest)
            else:
                label = f"Remove “{labels[index]}”"
                count = len(film_ids)
            revised = filters[:index] + ([replacement] if replacement else []) + filters[index + 1:]
            options.append({"label": label, "count": count, "filters": [entry.model_dump() for entry in revised]})
        return options[:4]
