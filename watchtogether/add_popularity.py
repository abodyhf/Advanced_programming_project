"""Add a fame signal to each imported film; resumable.

python -m watchtogether.add_popularity

Stores "sitelinks": the number of Wikipedia language editions with an article about the
film (Wikidata's wikibase:sitelinks). Well-known films have dozens; obscure ones one or two.
The recommender uses it only to order films whose taste scores are equal.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
import httpx
from .graph import ROOT
from .import_wikidata import CONTACT_ENV, ENDPOINT, build_user_agent, select


def save(path, catalog):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for attempt in range(5):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            # Windows: a sync client (OneDrive) or virus scanner can hold the file for a moment.
            if attempt == 4:
                raise
            time.sleep(2)


def add_sitelinks(catalog, path, client, batch_size=200):
    """Films that already have "sitelinks" are skipped, so an interrupted run continues where it stopped."""
    todo = [film for film in catalog["films"]
            if "sitelinks" not in film and re.fullmatch(r"film:Q\d+", film["id"])]
    for start in range(0, len(todo), batch_size):
        batch = todo[start:start + batch_size]
        values = " ".join("wd:" + film["id"][5:] for film in batch)
        rows = select(client, f"""SELECT ?film ?links WHERE {{
            VALUES ?film {{ {values} }} ?film wikibase:sitelinks ?links }}""")
        found = {row["film"]["value"].rsplit("/", 1)[-1]: row["links"]["value"] for row in rows}
        for film in batch:
            value = found.get(film["id"][5:], "0")
            film["sitelinks"] = int(value) if value.isdigit() else 0
        save(path, catalog)
        print(f"Wikidata: checked {min(start + batch_size, len(todo)):,} of {len(todo):,} films", flush=True)
        time.sleep(1)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("catalogue", nargs="?", type=Path, default=ROOT / "data/wikidata.json")
    parser.add_argument("--contact", default=os.environ.get(CONTACT_ENV))
    args = parser.parse_args()
    if not (args.contact or "").strip():
        parser.error(f"Set the {CONTACT_ENV} environment variable or pass --contact (Wikimedia requires it).")
    try:
        catalog = json.loads(args.catalogue.read_text(encoding="utf-8"))
        if catalog.get("_import", {}).get("endpoint") != ENDPOINT:
            raise ValueError("This file was not created by the Wikidata importer")
        headers = {"Accept": "application/sparql-results+json", "User-Agent": build_user_agent(args.contact)}
        with httpx.Client(headers=headers, timeout=60, follow_redirects=True) as client:
            add_sitelinks(catalog, args.catalogue, client)
    except (httpx.HTTPError, ValueError, KeyError, OSError) as error:
        print(f"Stopped: {error}\nProgress is saved. Run the same command to continue.", file=sys.stderr)
        sys.exit(1)
    films = [film for film in catalog["films"] if "sitelinks" in film]
    ordered = sorted(films, key=lambda film: -film["sitelinks"])
    print(f"{len(films):,} films have a sitelink count; most linked: "
          + ", ".join(f'{film["title"]} ({film["sitelinks"]})' for film in ordered[:3]))


if __name__ == "__main__":
    main()
