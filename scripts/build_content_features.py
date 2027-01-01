"""
Build the film text-similarity features from Wikidata facts (CC0).

    python scripts/fetch_wikidata.py          # once
    python scripts/build_content_features.py

Writes models/tfidf_matrix.npz, one row per film in master_movies.parquet, and
models/content_ids.npy, the TMDB ID of each row. Only Wikidata text goes into the
matrix; IDs are used to match rows to the catalog.
"""
import argparse
import json
import pathlib
import re
import unicodedata

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = pathlib.Path(__file__).resolve().parents[1]
FACTS = ROOT / "data" / "wikidata" / "films.jsonl"

# How many times each field's tokens are repeated. The description is plain text.
# Chosen on the 2015 validation ratings; doubling genre, director and series beat
# equal weights and the earlier TMDB-based features (NDCG@10 0.0179 against 0.0139).
WEIGHTS = {
    "genre": 2, "director": 2, "cast": 1, "writer": 1, "composer": 1, "subject": 1,
    "series": 2, "company": 1, "country": 1, "language": 1, "based_on": 1, "location": 1,
    "description": 1,
}


def token(prefix, label):
    """One word per value, marked with its field, so 'France' the country is not a subject."""
    plain = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    word = re.sub(r"[^a-z0-9]", "", plain.lower())
    return prefix + word if word else ""


def soup(facts, weights):
    words = []
    for field, times in weights.items():
        if not times:
            continue
        if field == "description":
            text = " ".join(facts.get(field, []))
            words += [re.sub(r"\b(1[89]|20)\d\d\b", " ", text)] * times
            continue
        values = facts.get(field, [])
        if field == "genre":
            values = [re.sub(r"\bfilm\b", "", v).strip() for v in values]
        words += [token(field[:3], v) for v in values] * times
    return " ".join(w for w in words if w)


def load_facts():
    with FACTS.open(encoding="utf-8") as handle:
        return {row["imdb"]: row for row in map(json.loads, handle)}


def build(master, facts, weights=WEIGHTS, ngrams=(1, 2), max_features=30_000):
    documents = [soup(facts.get(imdb, {}), weights) for imdb in master["imdb_tconst"]]
    vectorizer = TfidfVectorizer(
        ngram_range=ngrams, max_features=max_features, min_df=2, sublinear_tf=True,
        strip_accents="unicode", stop_words="english",
        token_pattern=r"[a-zA-Z][a-zA-Z0-9]+",
    )
    return vectorizer.fit_transform(documents).astype(np.float32).tocsr(), documents


def main():
    parser = argparse.ArgumentParser(description="Build content features from Wikidata")
    parser.add_argument("--out", default=str(ROOT / "models"))
    args = parser.parse_args()
    out = pathlib.Path(args.out)

    master = pd.read_parquet(ROOT / "data_science" / "processed" / "master_movies.parquet",
                             columns=["tmdb_id", "imdb_tconst"])
    facts = load_facts()
    matrix, documents = build(master, facts)
    sp.save_npz(out / "tfidf_matrix.npz", matrix)
    np.save(out / "content_ids.npy", master["tmdb_id"].to_numpy(np.int64))
    described = sum(bool(d) for d in documents)
    print(f"{matrix.shape[0]} films x {matrix.shape[1]} terms; "
          f"{described} ({described / len(documents):.1%}) have Wikidata facts")


if __name__ == "__main__":
    main()
