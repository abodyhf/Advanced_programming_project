"""Credits used by Movie Finder, separate from the recommendation graph."""
import gzip
import json
import re
from collections import defaultdict
from difflib import SequenceMatcher
from functools import lru_cache

from .graph import ROOT
from .movie_story import folded


CREDITS_PATH = ROOT / "data/film-credits.json.gz"
CREDIT_PROPERTIES = {
    "P161": "actor", "P57": "director", "P162": "producer", "P1431": "executive_producer",
    "P58": "writer", "P86": "composer", "P344": "cinematographer", "P1040": "editor",
    "P272": "production_company",
}
CREDIT_LABELS = {
    "actor": "Starring", "director": "Directed by", "producer": "Produced by",
    "executive_producer": "Executive produced by", "writer": "Written by",
    "composer": "Music by", "cinematographer": "Cinematography by",
    "editor": "Edited by", "production_company": "Production company",
}
CREDIT_ALIASES = {
    "actor": ("starring", "featuring", "acted by", "cast includes", "actor", "actress", "with"),
    "director": ("directed by", "a film by", "director"),
    "producer": ("produced by", "producer"),
    "executive_producer": ("executive produced by", "executive producer"),
    "writer": ("written by", "screenplay by", "script by", "screenwriter", "writer"),
    "composer": ("music composed by", "music by", "score by", "composed by", "composer"),
    "cinematographer": ("shot by", "cinematography by", "director of photography", "cinematographer"),
    "editor": ("film editing by", "edited by", "editing by", "film editor", "editor"),
    "production_company": ("production company", "produced at", "production studio", "studio"),
}
ROLE_FOR_PHRASE = {phrase: role for role, phrases in CREDIT_ALIASES.items() for phrase in phrases}
CREDIT_PATTERN = "|".join(re.escape(phrase) for phrase in sorted(ROLE_FOR_PHRASE, key=len, reverse=True))
PLOT_CREDIT_PATTERN = "|".join(re.escape(phrase) for phrase in sorted(ROLE_FOR_PHRASE, key=len, reverse=True)
                               if phrase.endswith(" by") or phrase in {"starring", "featuring", "produced at"})
CREDIT_BREAK = rf"(?=(?:\s+(?:and\s+)?(?:{CREDIT_PATTERN})\b)|\s+(?:with\s+)?(?:no|without|excluding)\b|\s+in\s|[,;!?]|$)"
CREDIT_CLAUSE = re.compile(rf"\b({CREDIT_PATTERN})(?:\s*:\s*|\s+)(.+?){CREDIT_BREAK}")
CREDIT_ROLES = frozenset(CREDIT_LABELS)
BASE_FIELDS = {"actor": "cast", "director": "directors"}


def name_key(name):
    # Accents and punctuation should not prevent a match, including J.J. vs JJ.
    return "".join(char for char in folded(name) if char.isalnum())


@lru_cache(maxsize=1)
def load_credits():
    if not CREDITS_PATH.exists():
        return {"films": {}, "names": {}, "sources": {}}
    with gzip.open(CREDITS_PATH, "rt", encoding="utf-8") as file:
        return json.load(file)


@lru_cache(maxsize=1)
def load_supplements():
    path = ROOT / "data/film-credit-supplements.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


class CreditIndex:
    def __init__(self, graph, films):
        data = load_credits()
        self.names = {}
        self.lookup = defaultdict(lambda: defaultdict(set))
        self.roles = defaultdict(set)
        self.films = {film_id: defaultdict(set) for film_id in films}
        self.sources = {}
        self.supplement_sources = {}

        for film_id, film in films.items():
            for role, qids in data["films"].get(film_id, {}).items():
                for qid in qids:
                    self._add(film_id, role, "person:" + qid, data["names"][qid])
            source = data["sources"].get(film_id) or film.get("wikidata", "").rsplit("/", 1)[-1]
            if source and self.films[film_id]:
                self.sources[film_id] = "https://www.wikidata.org/wiki/" + source
            for role, field in BASE_FIELDS.items():
                for person_id in film.get(field + "_ids", []):
                    entry = graph.entities.get(person_id)
                    if entry:
                        self._add(film_id, role, person_id, entry["label"])

        for film_id, film in films.items():
            for role, field in BASE_FIELDS.items():
                if film.get(field + "_ids"):
                    continue
                for name in film[field]:
                    key = name_key(name)
                    local = [person for person in self.films[film_id][role]
                             if name_key(self.names[person]) == key]
                    known = local or list(self.lookup[role].get(key, ()))
                    if len(known) <= 1:
                        self._add(film_id, role, known[0] if known else "finder:" + key, name)

        for film_id, entry in load_supplements().items():
            if film_id in films:
                self.supplement_sources[film_id] = entry["source"]
                for role, names in entry["credits"].items():
                    for name in names:
                        person, _ = self.resolve(role, name)
                        if not person:
                            person, _ = self.resolve("person", name)
                        self._add(film_id, role, person or "finder:" + name_key(name), name)

    def _add(self, film_id, role, person_id, label):
        self.names.setdefault(person_id, label)
        self.roles[person_id].add(role)
        self.lookup[role][name_key(label)].add(person_id)
        self.lookup["person"][name_key(label)].add(person_id)
        self.films[film_id][role].add(person_id)

    def resolve(self, role, name, *, allow_typo=False):
        key = name_key(name)
        lookup = self.lookup[role]
        if key in lookup:
            hits = lookup[key]
            return (next(iter(hits)), False) if len(hits) == 1 else (None, False)
        if not allow_typo or len(key) < 8 or len(name.split()) < 2:
            return None, False

        scores = []
        # Consider small misspellings only. A tie needs clarification from the user.
        for spelling, candidates in lookup.items():
            if len(candidates) != 1 or abs(len(spelling) - len(key)) > 2 or spelling[0] != key[0]:
                continue
            ratio = SequenceMatcher(None, key, spelling, autojunk=False).ratio()
            if ratio >= .88:
                scores.append((ratio, next(iter(candidates))))
        scores.sort(reverse=True)
        if scores:
            score, person = scores[0]
            if all(other == person or score - ratio >= .06 for ratio, other in scores[1:]):
                return person, True
        return None, False

    def label(self, role, person):
        if role == "person":
            return "Credits include " + self.names[person]
        if role not in self.roles.get(person, ()):
            raise KeyError(person)
        return CREDIT_LABELS[role] + " " + self.names[person]

    def matches(self, film, role, person):
        credits = self.films[film]
        if role == "person":
            return any(person in people for people in credits.values())
        return person in credits.get(role, ())

    def display(self, film):
        return [
            {"label": label, "names": sorted((self.names[person] for person in self.films[film][role]),
                                           key=str.casefold)}
            for role, label in CREDIT_LABELS.items() if self.films[film].get(role)
        ]
