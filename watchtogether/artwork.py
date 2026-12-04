"""Reuse verified poster matches without confusing identically named films."""
import json

from .graph import ROOT
from .movie_story import title_key


ARTWORK_PATH = ROOT / "data/movie-quiz-artwork.json"


def load_artwork():
    if not ARTWORK_PATH.is_file():
        return {}
    return json.loads(ARTWORK_PATH.read_text(encoding="utf-8"))["films"]


def with_artwork(film, artwork):
    poster = artwork.get(film["id"])
    if (not poster or str(film.get("image", "")).startswith("https://image.tmdb.org/")
            or poster["title_key"] != title_key(film["title"], film["year"])):
        return film
    updated = {**film, "image": poster["image"]}
    if "credit" in poster:
        updated["artwork_credit"] = {"text": poster["credit"], "url": poster["source"]}
    return updated
