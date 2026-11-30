"""Search film titles and plot clues with an offline, weighted terms index."""
import gzip
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache

from .graph import ROOT


INDEX_PATH = ROOT / "data/movie-story-index.json.gz"
STOP_WORDS = set("""
about after again all also am an and any are as asks at back be because been before being both but
by can comes could day does doing down during each even eventually finally film films find first
for from gets getting give go goes going got had happens has have having he her here him his how
i if in into is it its just later like look looking made makes many may me might more most movie
movies much must my new next no now of off on once one only or other our out over own people
please plot put really remember same say says scene see seen she should shows some something soon
start starts started starting story such take takes tell tells than that the their them then there
these they thing things think this those through time to together too toward under until up upon
very want was way we well were what when where which while who will with without work would
year years yet you your whose becomes become have
""".split())
NUMBER_WORDS = {"2": "two", "3": "three", "4": "four"}

# Index these multiword concepts alongside individual words. Applying the same
# expansions to requests and plots lets everyday wording match film summaries.
CONCEPTS = {
    "arms_trade": (
        r"(?:arms|weapons?|guns?|firearms?|ammunition)\s+"
        r"(?:deal(?:s|ing|ers?|ership)?|trad(?:e|ers?|ing)|sales?|traffick\w*|contract\w*|"
        r"runn(?:er\w*|ing)|business)",
        r"(?:deal(?:s|ing|t)?(?:\s+in)?|sell(?:s|ing)?|sold|trad(?:e|ing)|suppl\w*|"
        r"traffic\w*|smuggl\w*)\s+(?:the\s+)?(?:guns?|arms|weapons?|firearms?|ammunition)",
        r"gunrunn\w*",
    ),
    "friends_duo": (r"two\s+(?:best\s+|childhood\s+|old\s+)?friends",
                    r"(?:best|childhood|old|school)\s+friend",
                    r"(?:pair|duo)\s+of\s+friends"),
    "time_travel": (r"time\s+travell?\w*", r"travell?\w*\s+(?:back|forward)\s+in\s+time",
                    r"time\s+machine"),
    "body_swap": (r"(?:swap|switch|exchange)\w*\s+(?:their\s+)?bodies",
                  r"body\s+swap\w*"),
    "bank_robbery": (r"bank\s+(?:heist|robber\w*)", r"rob\w*\s+(?:(?:a|the)\s+)?bank"),
    "lost_memory": (r"amnesia\w*", r"(?:lose|loses|lost)\s+(?:his|her|their)\s+memory"),
}
CONCEPT_NAMES = {
    "arms_trade": "arms dealing", "friends_duo": "two friends", "time_travel": "time travel",
    "body_swap": "swapping bodies", "bank_robbery": "bank robbery", "lost_memory": "memory loss",
}
CONCEPT_PATTERNS = {name: re.compile(r"\b(?:" + "|".join(patterns) + r")\b")
                    for name, patterns in CONCEPTS.items()}
WORDS = re.compile(r"[^\W_]+", re.UNICODE)


def folded(text):
    return "".join(char for char in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(char))


def title_key(title, year=None):
    key = "".join(WORDS.findall(folded(title)))
    return f"{year}:{key}" if year is not None else key


def stem(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def story_terms(text):
    lexemes = WORDS.findall(folded(text))
    lexemes = [NUMBER_WORDS.get(word, word) for word in lexemes]
    normalized = " ".join(lexemes)
    words = Counter(stem(word) for word in lexemes
                    if len(word) > 2 and not word.isdigit() and word not in STOP_WORDS)
    for concept, pattern in CONCEPT_PATTERNS.items():
        count = len(pattern.findall(normalized))
        if count:
            words[concept] = count
    return words


@lru_cache(maxsize=1)
def load_story_data():
    if not INDEX_PATH.exists():
        return {}
    with gzip.open(INDEX_PATH, "rt", encoding="utf-8") as file:
        return json.load(file)


class StorySearch:
    def __init__(self, films):
        self.films = films
        entries = load_story_data()
        self.title_ids = defaultdict(list)
        self.records = {}
        self.postings = defaultdict(list)
        for film_id, film in films.items():
            self.title_ids[title_key(film["title"])].append(film_id)
            record = entries.get(title_key(film["title"], film["year"]))
            if record:
                self.records[film_id] = record
                for term, count in record["terms"].items():
                    self.postings[term].append((film_id, count))

    def origin(self, film_id):
        return self.records.get(film_id, {}).get("origin")

    def source(self, film_id):
        return self.records.get(film_id, {}).get("source")

    def rank(self, text):
        """Return scored matches and the query clues each film actually matched."""
        exact = self.title_ids.get(title_key(text))
        if exact:
            return {film: (1, ["Film title"]) for film in exact}
        query = story_terms(text)
        weights = {}
        matches = defaultdict(dict)
        for term in query:
            hits = self.postings.get(term, ())
            if hits:
                bonus = 2.6 if term in CONCEPTS else 1.0
                weights[term] = bonus * math.log1p((len(self.records) + 1) / len(hits))
                for film_id, count in hits:
                    matches[film_id][term] = 1 + .18 * math.log1p(count - 1)

        display_words = {stem(word): word for word in WORDS.findall(folded(text))}
        results = {}
        for film_id, hits in matches.items():
            concepts = any(term in CONCEPTS for term in hits)
            if len(weights) > 1 and len(hits) == 1 and not concepts:
                continue
            if len(weights) >= 4 and len(hits) / len(weights) < .4 and not concepts:
                continue
            ordered = sorted(hits, key=lambda term: weights[term], reverse=True)
            relevance = sum(weights[term] * hits[term] for term in hits)
            score = relevance * (.55 + .45 * len(hits) / len(weights))
            clues = [CONCEPT_NAMES.get(term, display_words.get(term, term)) for term in ordered[:5]]
            results[film_id] = (score, clues)
        return results
