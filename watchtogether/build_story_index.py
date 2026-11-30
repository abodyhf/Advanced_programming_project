"""Build the bundled Movie Finder index from the Wikipedia Movie Plots CSV or ZIP."""
import argparse
import csv
import gzip
import io
import json
import zipfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from .graph import ROOT
from .movie_story import CONCEPTS, INDEX_PATH, story_terms, title_key


# The studio's premise identifies the two friends, a clue that may be phrased
# differently in a longer plot. This short factual description is our own wording.
PLOT_NOTES = {title_key("War Dogs", 2016): "Two childhood friends start an arms dealing business."}


@contextmanager
def plot_rows(path):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            with archive.open("wiki_movie_plots_deduped.csv") as raw:
                with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
                    yield csv.DictReader(stream)
    else:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield csv.DictReader(stream)


def build_index(source, destination, catalogues):
    keys = set()
    for catalogue in catalogues:
        films = json.loads(catalogue.read_text(encoding="utf-8"))["films"]
        keys.update(title_key(film["title"], film["year"]) for film in films)
    keys.update(PLOT_NOTES)

    entries = {}
    frequencies = Counter()
    with plot_rows(source) as rows:
        for row in rows:
            key = title_key(row["Title"], row["Release Year"])
            if key not in keys or key in entries:
                continue
            terms = story_terms(row["Plot"] + " " + PLOT_NOTES.get(key, ""))
            if not terms:
                continue
            entries[key] = {"origin": row["Origin/Ethnicity"].replace("_", " "),
                            "source": row["Wiki Page"], "terms": terms}
            frequencies.update(terms.keys())

    for entry in entries.values():
        terms = entry["terms"]
        # Keep the most descriptive words and every recognised story concept.
        ranked = sorted(terms, key=lambda word: (
            word not in CONCEPTS, -(min(terms[word], 5) ** .6) / frequencies[word] ** .25, word,
        ))
        entry["terms"] = {term: min(terms[term], 12) for term in ranked[:160]}

    # A stable order and timestamp make rebuilding the same input reproducible.
    content = json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    destination.write_bytes(gzip.compress(content.encode("utf-8"), mtime=0))
    return len(entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=INDEX_PATH)
    parser.add_argument("--catalogue", type=Path, action="append")
    args = parser.parse_args()
    catalogues = args.catalogue or [ROOT / "data/catalog.json", ROOT / "data/wikidata.json"]
    print(f"Indexed {build_index(args.source, args.output, catalogues):,} film plots in {args.output}")


if __name__ == "__main__":
    main()
