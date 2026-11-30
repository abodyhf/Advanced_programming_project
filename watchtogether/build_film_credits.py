"""Build the offline credits index from public Wikidata statements."""
import argparse
import gzip
import json
import re
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote

import httpx

from .film_credits import CREDIT_PROPERTIES, CREDITS_PATH
from .graph import ROOT
from .import_wikidata import build_user_agent, select
from .movie_story import load_story_data, title_key


ENDPOINT = "https://query-next.wikidata.org/sparql"
PROJECT_URL = "https://github.com/abodyhf/Advanced_programming_project"
RDFS = "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
QID = re.compile(r"Q[1-9]\d*")


def tail(row, key):
    return row[key]["value"].rsplit("/", 1)[-1]


def read_films(path):
    return json.loads(path.read_text(encoding="utf-8"))["films"]


def batches(items, size):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def lookup_starter(client, films):
    matches = defaultdict(set)
    for batch in batches(films, 8):
        values = "\n".join(f'({json.dumps(movie["id"])} {json.dumps(movie["title"])}@en '
                           f'{json.dumps(director)}@{language} {movie["year"]})'
                           for movie in batch for director in movie["directors"] for language in ("en", "mul"))
        rows = select(client, RDFS + f"""SELECT DISTINCT ?key ?film WHERE {{
            VALUES (?key ?title ?director ?year) {{ {values} }}
            ?film rdfs:label ?title; wdt:P57 ?filmmaker; wdt:P577 ?date.
            ?filmmaker rdfs:label ?director.
            FILTER (YEAR(?date) = ?year)
        }}""", endpoint=ENDPOINT)
        for row in rows:
            qid = tail(row, "film")
            if QID.fullmatch(qid):
                matches[row["key"]["value"]].add(qid)
    return {key: next(iter(ids)) for key, ids in matches.items() if len(ids) == 1}


def lookup_plot_pages(client, films):
    plots = load_story_data()
    titles = defaultdict(list)
    for film in films:
        source = plots.get(title_key(film["title"], film["year"]), {}).get("source", "")
        if source.startswith("https://en.wikipedia.org/wiki/"):
            title = unquote(source.split("/wiki/", 1)[1]).replace("_", " ")
            titles[title].append(film["id"])
    found = {}
    for batch in batches(list(titles), 35):
        response = client.get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "format": "json", "formatversion": "2", "redirects": "1", "maxlag": "5",
            "prop": "pageprops", "ppprop": "wikibase_item", "titles": "|".join(batch),
        })
        response.raise_for_status()
        result = response.json()["query"]
        redirects = {item["from"]: item["to"]
                     for item in result.get("normalized", []) + result.get("redirects", [])}
        pages = {page["title"]: page.get("pageprops", {}).get("wikibase_item", "") for page in result["pages"]}
        for title in batch:
            target = title
            seen = set()
            while target in redirects and target not in seen:
                seen.add(target)
                target = redirects[target]
            qid = pages.get(target, "")
            if QID.fullmatch(qid):
                found.update((film_id, qid) for film_id in titles[title])
    return found


def collect(client, ids, properties, credits, names):
    film_values = " ".join("wd:" + item for item in ids)
    property_values = " ".join("wdt:" + prop for prop in properties)
    rows = select(client, RDFS + f"""SELECT ?film ?prop ?person ?label WHERE {{
        VALUES ?film {{ {film_values} }}
        VALUES ?prop {{ {property_values} }}
        ?film ?prop ?person.
        ?person rdfs:label ?label.
        FILTER (LANG(?label) IN ("en", "mul"))
    }}""", endpoint=ENDPOINT)
    for row in rows:
        film, prop, person = (tail(row, key) for key in ("film", "prop", "person"))
        if QID.fullmatch(film) and QID.fullmatch(person):
            credits[film][CREDIT_PROPERTIES[prop]].add(person)
            label = row["label"]
            if person not in names or label.get("xml:lang") == "en":
                names[person] = label["value"]


def build(destination, contact, batch_size=230):
    imported = read_films(ROOT / "data/wikidata.json")
    starter = read_films(ROOT / "data/catalog.json")
    starter.append({"id": "finder:war-dogs-2016", "title": "War Dogs",
                    "year": 2016, "directors": ["Todd Phillips"]})
    qids = {movie["id"]: movie["id"].removeprefix("film:") for movie in imported
            if QID.fullmatch(movie["id"].removeprefix("film:"))}
    credits = defaultdict(lambda: defaultdict(set))
    names = {}
    headers = {"User-Agent": build_user_agent(contact), "Accept": "application/sparql-results+json"}
    with httpx.Client(timeout=50, headers=headers, follow_redirects=True) as client:
        starter_qids = lookup_plot_pages(client, starter)
        starter_qids.update(lookup_starter(client, [film for film in starter if film["id"] not in starter_qids]))
        print(f"Resolved {len(starter_qids)} starter and supplemental film IDs.", flush=True)
        qids.update(starter_qids)
        props = CREDIT_PROPERTIES.keys() - {"P57", "P161"}
        for index, batch in enumerate(batches(sorted(set(qids.values())), batch_size), start=1):
            collect(client, batch, sorted(props), credits, names)
            if index % 5 == 0:
                print(f"Fetched {index} credit batches ({len(credits):,} films with credits).", flush=True)
            time.sleep(.25)
        for batch in batches(sorted(set(starter_qids.values())), batch_size):
            collect(client, batch, ("P57", "P161"), credits, names)

    payload = {
        "names": names,
        "films": {key: {role: sorted(people) for role, people in credits[qid].items()}
                  for key, qid in qids.items() if credits.get(qid)},
        "sources": starter_qids,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    temporary = destination.with_suffix(".tmp")
    temporary.write_bytes(gzip.compress(encoded, mtime=0))
    temporary.replace(destination)
    print(f"Wrote credits for {len(payload['films']):,} films and {len(names):,} credited names.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact", default=PROJECT_URL, help="Public contact URL or email for the Wikimedia User-Agent")
    parser.add_argument("--output", type=Path, default=CREDITS_PATH)
    args = parser.parse_args()
    build(args.output, args.contact)


if __name__ == "__main__":
    main()
