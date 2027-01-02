"""
Download film facts from Wikidata (CC0) for the catalog's films, matched by IMDb ID.

    python scripts/fetch_wikidata.py

Writes data/wikidata/films.jsonl, one line per catalog film, and carries on where an
earlier run stopped. Delete the file to download everything again.
"""
import json
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "wikidata" / "films.jsonl"
ENDPOINT = "https://query.wikidata.org/sparql"
AGENT = "film-features-builder/1.0 (non-commercial research)"
BATCH = 150

PROPERTIES = {
    "genre": "P136", "director": "P57", "cast": "P161", "writer": "P58",
    "composer": "P86", "subject": "P921", "series": "P179", "company": "P272",
    "country": "P495", "language": "P364", "based_on": "P144", "location": "P840",
}


def query_for(imdb_ids):
    ids = " ".join(f'"{i}"' for i in imdb_ids)
    pairs = " ".join(f'(wdt:{code} "{name}")' for name, code in PROPERTIES.items())
    # Many names now carry only the language-neutral "mul" label.
    return f"""
SELECT ?imdb ?p ?value ?label WHERE {{
  VALUES ?imdb {{ {ids} }}
  ?film wdt:P345 ?imdb .
  {{
    VALUES (?wdt ?p) {{ {pairs} }}
    ?film ?wdt ?value .
    ?value rdfs:label ?label .
    FILTER(LANG(?label) IN ("en", "mul"))
  }} UNION {{
    ?film schema:description ?label .
    FILTER(LANG(?label) = "en")
    BIND("description" AS ?p)
  }}
}}"""


def run(query):
    request = urllib.request.Request(
        ENDPOINT,
        data=urllib.parse.urlencode({"query": query}).encode(),
        headers={"User-Agent": AGENT, "Accept": "application/sparql-results+json"},
    )
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)["results"]["bindings"]
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504):
                raise
            wait = int(error.headers.get("Retry-After") or 15 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            wait = 15 * (attempt + 1)
        print(f"  waiting {wait}s before retrying", flush=True)
        time.sleep(wait)
    raise SystemExit("Wikidata did not answer; run the script again later.")


def facts_for(imdb_ids):
    films = {i: {} for i in imdb_ids}
    for row in run(query_for(imdb_ids)):
        imdb, prop = row["imdb"]["value"], row["p"]["value"]
        key = row["value"]["value"].rsplit("/", 1)[-1] if "value" in row else "text"
        labels = films[imdb].setdefault(prop, {})
        if row["label"].get("xml:lang") == "en" or key not in labels:
            labels[key] = row["label"]["value"]
    return {i: {prop: sorted(v.values()) for prop, v in f.items()} for i, f in films.items()}


def main():
    master = pd.read_parquet(ROOT / "data_science" / "processed" / "master_movies.parquet",
                             columns=["imdb_tconst"])
    wanted = [i for i in dict.fromkeys(master["imdb_tconst"].dropna()) if str(i).startswith("tt")]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT.exists():
        done = {json.loads(line)["imdb"] for line in OUT.read_text(encoding="utf-8").splitlines()}
    todo = [i for i in wanted if i not in done]
    print(f"{len(wanted)} films, {len(todo)} to download", flush=True)

    with OUT.open("a", encoding="utf-8") as out:
        for start in range(0, len(todo), BATCH):
            batch = todo[start:start + BATCH]
            for imdb, facts in facts_for(batch).items():
                out.write(json.dumps({"imdb": imdb, **facts}, ensure_ascii=False) + "\n")
            out.flush()
            if start // BATCH % 20 == 0:
                print(f"  {start + len(batch)} / {len(todo)}", flush=True)
            time.sleep(1)
    print("done")


if __name__ == "__main__":
    main()
