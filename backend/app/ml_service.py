"""
ML Recommendation Service: chooses a ranker and turns its output into movies.

Loading strategy
----------------
Artefacts are loaded on first use (gunicorn warms them up in the background, see
gunicorn.conf.py) so /health answers immediately after a restart. The
collaborative filtering files are large and only serve accounts linked to a
MovieLens user, so they are loaded when such an account first asks.

How "recommended" is ranked
---------------------------
1. Account linked to a MovieLens user: FunkSVD + TF-IDF + genre + popularity
2. At least one liked film the hybrid knows: EASE + Mult-VAE + recency (hybrid.py)
3. Otherwise: TF-IDF content + genre + popularity
4. Nothing loads: movie_service.get_trending()

"favorites" is content similarity to saved films; "trending" is popularity.
"""
import hashlib
import logging
import os as _os
import pathlib
import pickle
import random
import threading
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.preprocessing import normalize

from .hybrid import HybridModel
from .movie_service import movie_service

logger = logging.getLogger(__name__)

# ── Path resolution ───────────────────────────────────────────────────────────
# Layout:  <repo>/backend/app/ml_service.py
#           parents[2] = <repo root>
_WORKSPACE = pathlib.Path(__file__).resolve().parents[2]

# Allow env-var override for containerised deployments (e.g. MODELS_DIR=/workspace/models)
# Docker: _WORKSPACE resolves to "/" because parents[2] of /app/app/ml_service.py is /
# so we fall back to well-known /workspace/* mount points when the derived path doesn't exist.
_DOCKER_MODELS    = pathlib.Path("/workspace/models")
_DOCKER_PROCESSED = pathlib.Path("/workspace/data_science/processed")

def _resolve_dir(env_var: str, workspace_sub: str, docker_fallback: pathlib.Path) -> pathlib.Path:
    if _os.environ.get(env_var):
        return pathlib.Path(_os.environ[env_var])
    default = _WORKSPACE / workspace_sub
    if default.exists():
        return default
    if docker_fallback.exists():
        return docker_fallback
    return default

MODELS_DIR    = _resolve_dir("MODELS_DIR",    "models",                      _DOCKER_MODELS)
PROCESSED_DIR = _resolve_dir("PROCESSED_DIR", "data_science/processed",      _DOCKER_PROCESSED)

# ── Hugging Face model download ──────────────────────────────────────────────
HF_REPO_ID = "Skywalker1910/movie-rec-models"

_REQUIRED_FILES = [
    "funksvd_model.pkl", "user_item_matrix.npz",
    "user_id_map.pkl", "movie_id_map.pkl",
    "tfidf_matrix.npz", "title_to_idx.pkl",
]
HYBRID_FILE = "hybrid_model.npz"
# Pickled files can run code when loaded, so every file comes from one reviewed
# commit. backend/models.sha256 lists their checksums for deploy/fetch-models.sh.
# The repository is private: downloads need HF_TOKEN.
MODEL_REVISION = (
    pathlib.Path(__file__).resolve().parents[1] / "models.revision"
).read_text().strip()

def _download(fname):
    try:
        from huggingface_hub import hf_hub_download
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        logger.info("Fetching %s from %s", fname, HF_REPO_ID)
        hf_hub_download(
            repo_id=HF_REPO_ID,
            filename=fname,
            local_dir=str(MODELS_DIR),
            repo_type="model",
            revision=MODEL_REVISION,
        )
    except ImportError:
        logger.warning("huggingface_hub not installed; cannot auto-download models")
    except Exception as exc:
        logger.error("Download of %s failed: %s", fname, exc)


def _ensure_models():
    """Download missing model files. One failure does not stop the others."""
    for fname in [*_REQUIRED_FILES, HYBRID_FILE]:
        if not (MODELS_DIR / fname).exists():
            _download(fname)


# Resolve data dir: prefer local, fall back to project-level data/movielens
_LOCAL_DATA   = pathlib.Path(__file__).resolve().parent.parent / "data" / "movies-dataset"
_PROJECT_DATA = _WORKSPACE / "data" / "movielens"
_DOCKER_DATA  = pathlib.Path("/workspace/data/movielens")
if (_LOCAL_DATA / "links.csv").exists():
    DATA_DIR = _LOCAL_DATA
elif _PROJECT_DATA.exists():
    DATA_DIR = _PROJECT_DATA
elif _DOCKER_DATA.exists():
    DATA_DIR = _DOCKER_DATA
else:
    DATA_DIR = _LOCAL_DATA


# ── Pickle stub — must match NB07 class definition ───────────────────────────

class _FunkSVD:
    def __init__(self, n_factors=50, n_epochs=20, lr=0.005, reg=0.02, seed=42):
        self.k, self.epochs, self.lr, self.reg, self.seed = (
            n_factors, n_epochs, lr, reg, seed
        )

    def predict(self, u: int, i: int) -> float:
        p = float(
            self.global_mean + self.bu[u] + self.bi[i] + np.dot(self.P[u], self.Q[i])
        )
        return float(np.clip(p, 0.5, 5.0))


# Trick: register under the name used in the pickle file
import sys as _sys
_mod = type(_sys)("__main__")
_mod.FunkSVD = _FunkSVD
_sys.modules.setdefault("__main__", _mod)
_sys.modules["__main__"].FunkSVD = _FunkSVD


# ── Helpers ───────────────────────────────────────────────────────────────────

def _rebuild_title_to_idx(expected_rows: int) -> dict:
    """Rebuild title->row-index mapping from master_movies.parquet."""
    master = pd.read_parquet(
        PROCESSED_DIR / "master_movies.parquet", columns=["title"]
    )
    if len(master) != expected_rows:
        logger.error("master_movies rows (%d) != tfidf rows (%d)", len(master), expected_rows)
    mapping = {}
    for idx, title in enumerate(master["title"]):
        if pd.notna(title):
            mapping[str(title)] = idx
    try:
        with open(MODELS_DIR / "title_to_idx.pkl", "wb") as f:
            pickle.dump(mapping, f, protocol=pickle.HIGHEST_PROTOCOL)
        logger.info("Rebuilt title_to_idx.pkl: %d entries", len(mapping))
    except OSError:
        logger.info("Rebuilt title_to_idx in memory (%d entries); models dir is read-only", len(mapping))
    return mapping


# ── Lazy state ────────────────────────────────────────────────────────────────

_cache = {"loaded": False, "art": None}
_load_lock = threading.Lock()


def _load():
    """Return the model artefacts, loading them once even with several threads."""
    if _cache["loaded"]:
        return _cache["art"]
    with _load_lock:
        if _cache["loaded"]:
            return _cache["art"]
        return _load_artifacts()


def _load_artifacts():

    _ensure_models()

    art = {}
    try:
        logger.info("Loading ML artefacts from %s", MODELS_DIR)

        # ── TF-IDF (NB05) ────────────────────────────────────────────────────
        # Unit-length rows, so a dot product is the cosine similarity.
        art["tfidf"] = normalize(sp.load_npz(MODELS_DIR / "tfidf_matrix.npz"))
        try:
            with open(MODELS_DIR / "title_to_idx.pkl", "rb") as f:
                art["title_to_idx"] = pickle.load(f)
        except Exception:
            logger.warning("title_to_idx.pkl incompatible; rebuilding from master_movies")
            art["title_to_idx"] = _rebuild_title_to_idx(art["tfidf"].shape[0])
        art["idx_to_title"] = {v: k for k, v in art["title_to_idx"].items()}

        # ── MovieLens links + master popularity table ─────────────────────────
        links = pd.read_csv(DATA_DIR / "links.csv", usecols=["movieId", "tmdbId"])
        links = links.dropna(subset=["tmdbId"])
        links["tmdbId"]  = links["tmdbId"].astype(int)
        links["movieId"] = links["movieId"].astype(int)
        art["movie2tmdb"] = links.set_index("movieId")["tmdbId"].to_dict()
        art["tmdb2movie"] = links.set_index("tmdbId")["movieId"].to_dict()
        art["links_df"]   = links.rename(columns={"tmdbId": "tmdb_id"})

        master = pd.read_parquet(
            PROCESSED_DIR / "master_movies.parquet",
            columns=["tmdb_id", "title", "bayesian_score"],
        )
        art["master"] = master
        # A film with no votes can have no score; a NaN would poison every blend.
        art["bayesian"] = master.set_index("tmdb_id")["bayesian_score"].fillna(0).to_dict()

        # ── Pre-build genre index for diversified candidate selection ─────────
        genre_index = {}
        movie_service._load()
        for _, row in movie_service.df.iterrows():
            tmdb_id = int(row["id"])
            mid = art["tmdb2movie"].get(tmdb_id)
            if mid is None:
                continue
            for genre in (row.get("genres_list") or []):
                genre_index.setdefault(genre, []).append(mid)
        art["genre_index"] = genre_index

        # ── Hybrid (scripts/train_hybrid.py) — optional ───────────────────────
        art["hybrid"] = None
        try:
            model = HybridModel.load(MODELS_DIR / HYBRID_FILE)
            art["hybrid_films"] = _catalog_facts(model, art["movie2tmdb"])
            art["hybrid"] = model
            art["hybrid_version"] = hashlib.sha256(
                (MODELS_DIR / HYBRID_FILE).read_bytes()
            ).hexdigest()[:12]
            logger.info("Hybrid model ready: %d films, version %s",
                        len(model.movie_ids), art["hybrid_version"])
        except Exception as exc:
            logger.warning("Hybrid model not available: %s", exc)

        _cache["art"] = art
        logger.info("ML artefacts ready")

    except Exception as exc:
        logger.error("ML artefact load failed: %s", exc)
        _cache["art"] = None

    _cache["loaded"] = True
    return _cache["art"]


def _catalog_facts(model, movie2tmdb) -> list:
    """For each model row: (tmdb_id, language, genres, title), or None if not shown."""
    facts = []
    for movie_id in model.movie_ids:
        tmdb = movie2tmdb.get(int(movie_id))
        movie = movie_service.get_by_id(int(tmdb), enrich=False) if tmdb else None
        facts.append(
            (int(tmdb), movie_service.language_of(int(tmdb)),
             frozenset(movie.get("genres", [])), movie.get("title", ""))
            if movie else None
        )
    return facts


def _load_cf(art) -> bool:
    """Load the collaborative filtering files, once, for linked accounts."""
    if "funk" in art:
        return True
    with _load_lock:
        if "funk" in art:
            return True
        try:
            user_item = sp.load_npz(MODELS_DIR / "user_item_matrix.npz")
            with open(MODELS_DIR / "user_id_map.pkl", "rb") as f:
                users = pickle.load(f)
            with open(MODELS_DIR / "movie_id_map.pkl", "rb") as f:
                movies = pickle.load(f)
            with open(MODELS_DIR / "funksvd_model.pkl", "rb") as f:
                funk = pickle.load(f)
        except Exception as exc:
            logger.error("Collaborative filtering load failed: %s", exc)
            return False
        art["user_item"] = user_item
        art["global_mean"] = float(user_item.data.mean())
        art["user_id_map"] = users["user2idx"]
        art["idx_to_user"] = {index: user for user, index in users["user2idx"].items()}
        art["movie_id_map"] = movies["movie2idx"]
        art["idx_to_movie"] = movies["idx2movie"]
        art["funk"] = funk
        return True


def recommender_state() -> str:
    """"loading" until the models are in, then "hybrid" or "fallback"."""
    if not _cache.get("loaded"):
        return "loading"
    return "hybrid" if (_cache.get("art") or {}).get("hybrid") is not None else "fallback"


def model_version():
    """Start of the loaded hybrid file's SHA-256, or None when it is not in use."""
    return (_cache.get("art") or {}).get("hybrid_version")


def warm_up() -> None:
    """Load everything a first request would otherwise wait for."""
    _load()


# ── Scoring helpers ───────────────────────────────────────────────────────────

def _minmax(scores: dict) -> dict:
    if not scores:
        return {}
    vals = np.array(list(scores.values()), dtype=np.float32)
    lo, hi = vals.min(), vals.max()
    if hi == lo:
        return {k: 0.5 for k in scores}
    return {k: float((v - lo) / (hi - lo)) for k, v in scores.items()}


def _score_funk(user_id, mids, art) -> dict:
    if not _load_cf(art) or user_id not in art["user_id_map"]:
        return {}
    row    = art["user_id_map"][user_id]
    scores = {
        m: art["funk"].predict(row, art["movie_id_map"][m])
        if m in art["movie_id_map"] else art["global_mean"]
        for m in mids
    }
    return _minmax(scores)


def _score_pop(mids, art) -> dict:
    scores = {
        m: art["bayesian"].get(art["movie2tmdb"].get(m, -1), 0.0)
        for m in mids
    }
    return _minmax(scores)


def _score_genre(fav_genres, mids, art) -> dict:
    """Score candidates by genre overlap with user's preferred genres."""
    if not fav_genres:
        return {}
    fav_set = set(fav_genres)
    scores = {}
    for mid in mids:
        tmdb = art["movie2tmdb"].get(mid)
        if not tmdb:
            scores[mid] = 0.0
            continue
        movie = movie_service.get_by_id(int(tmdb), enrich=False)
        if not movie:
            scores[mid] = 0.0
            continue
        movie_genres = set(movie.get("genres", []))
        if not movie_genres:
            scores[mid] = 0.0
            continue
        overlap = len(fav_set & movie_genres)
        union = len(fav_set | movie_genres)
        scores[mid] = overlap / union if union else 0.0
    return _minmax(scores)


def _filter_by_language(mids, preferred_languages, art) -> list:
    """Filter candidate movie IDs to those matching preferred languages."""
    if not preferred_languages:
        return mids
    lang_set = set(preferred_languages)
    filtered = []
    for mid in mids:
        tmdb = art["movie2tmdb"].get(mid)
        if tmdb and movie_service.language_of(int(tmdb)) in lang_set:
            filtered.append(mid)
    return filtered if filtered else mids


def _score_content(fav_tmdb_ids, mids, art) -> dict:
    """Score candidates by TF-IDF similarity to the user's favorite movies."""
    if not fav_tmdb_ids:
        return {}

    tfidf = art["tfidf"]
    title_to_idx = art["title_to_idx"]

    # Find TF-IDF indices for favorite movies
    seed_indices = []
    for tmdb_id in fav_tmdb_ids:
        movie = movie_service.get_by_id(int(tmdb_id), enrich=False)
        if not movie:
            continue
        title = movie.get("title", "")
        if title not in title_to_idx:
            continue
        seed_indices.append(int(title_to_idx[title]))

    if not seed_indices:
        return {}

    # Mean cosine similarity to all seeds. The dot product is linear, so average
    # the seed vectors first: one matrix product, however many favourites.
    profile = sp.csr_matrix(tfidf[seed_indices].mean(axis=0))
    agg_sim = (tfidf @ profile.T).toarray().ravel()

    # Map candidate movieIds to TF-IDF row indices via title lookup
    idx_to_title = art["idx_to_title"]
    scores = {}
    for mid in mids:
        tmdb = art["movie2tmdb"].get(mid)
        if not tmdb:
            continue
        movie = movie_service.get_by_id(int(tmdb), enrich=False)
        if not movie:
            continue
        title = movie.get("title", "")
        if title not in title_to_idx:
            scores[mid] = 0.0
            continue
        scores[mid] = float(agg_sim[int(title_to_idx[title])])

    return _minmax(scores)


def _diversified_candidate_pool(art, fav_genres, fav_tmdb_ids, seen_tmdb, n=500, user_id=None):
    """Build a diverse candidate pool from multiple sources instead of pure popularity."""
    seen = set(seen_tmdb)
    all_cands = set()

    merged = (
        art["master"]
        .merge(art["links_df"][["tmdb_id", "movieId"]], on="tmdb_id", how="inner")
    )

    # Source 1: Top by popularity (35% of pool)
    pop_cands = merged.sort_values("bayesian_score", ascending=False)
    pop_cands = pop_cands[~pop_cands["tmdb_id"].isin(seen)]
    all_cands.update(pop_cands["movieId"].head(n * 35 // 100).tolist())

    # Source 2: Genre-matched candidates (40% of pool)
    genre_index = art.get("genre_index", {})
    if fav_genres:
        genre_mids = set()
        for genre in fav_genres:
            genre_mids.update(genre_index.get(genre, []))
        genre_mids_filtered = []
        for mid in genre_mids:
            tmdb = art["movie2tmdb"].get(mid)
            if tmdb and tmdb not in seen and mid not in all_cands:
                score = art["bayesian"].get(tmdb, 0)
                genre_mids_filtered.append((mid, score))
        genre_mids_filtered.sort(key=lambda x: x[1], reverse=True)
        all_cands.update(mid for mid, _ in genre_mids_filtered[:n * 40 // 100])

    # Source 3: User-seeded exploration from mid-tier popularity (25% of pool)
    mid_tier = merged.sort_values("bayesian_score", ascending=False)
    mid_tier = mid_tier[~mid_tier["tmdb_id"].isin(seen)]
    exploration_pool = mid_tier.iloc[100:3000]["movieId"].tolist()
    if exploration_pool:
        sample_size = min(n * 25 // 100, len(exploration_pool))
        seed = hash((user_id or 0, tuple(sorted(fav_tmdb_ids or [])))) & 0xFFFFFFFF
        rng = random.Random(seed)
        all_cands.update(rng.sample(exploration_pool, sample_size))

    return list(all_cands)[:n]


def _serving_config() -> dict:
    from .admin_service import DEFAULT_MODEL_CONFIG, get_active_model_config

    try:
        return get_active_model_config()
    except RuntimeError:
        return dict(DEFAULT_MODEL_CONFIG)


def get_model_status(load_artifacts: bool = False) -> dict:
    """Return model availability without forcing a costly load unless requested."""
    art = _load() if load_artifacts else _cache.get("art")
    if art is None:
        return {
            "artifactsLoaded": bool(_cache.get("loaded")),
            "artifactsAvailable": False if _cache.get("loaded") else None,
            "hybridAvailable": False,
            "funkSvdAvailable": False,
            "contentModelAvailable": False,
        }
    model = art.get("hybrid")
    return {
        "artifactsLoaded": True,
        "artifactsAvailable": True,
        "hybridAvailable": model is not None,
        "funkSvdAvailable": "funk" in art or (MODELS_DIR / "funksvd_model.pkl").exists(),
        "contentModelAvailable": "tfidf" in art,
        "trainingUsers": len(art.get("user_id_map", {})) or None,
        "trainingMovies": len(model.movie_ids) if model else None,
        "globalMeanRating": round(float(art["global_mean"]), 4) if "global_mean" in art else None,
    }


def get_model_inventory(load_artifacts: bool = False) -> dict:
    """Describe every component used by the live recommendation pipeline."""
    status = get_model_status(load_artifacts=load_artifacts)
    art = _cache.get("art") or {}
    config = _serving_config()

    def artifact(path):
        present = path.exists()
        details = {"name": path.name, "present": present}
        if present:
            stat = path.stat()
            details.update({
                "sizeBytes": stat.st_size,
                "modifiedAt": datetime.fromtimestamp(
                    stat.st_mtime, UTC
                ).isoformat(),
            })
        return details

    funk = art.get("funk")
    models = [
        {
            "key": "popularity",
            "name": "Bayesian Popularity",
            "category": "baseline",
            "purpose": "Candidate ranking and cold-start fallback",
            "available": (PROCESSED_DIR / "master_movies.parquet").exists(),
            "loaded": bool(art),
            "configuration": {"weight": config["popularityWeight"]},
            "artifacts": [artifact(PROCESSED_DIR / "master_movies.parquet")],
        },
        {
            "key": "funk_svd",
            "name": "FunkSVD",
            "category": "collaborative filtering",
            "purpose": "Ratings for accounts linked to a MovieLens user",
            "available": (MODELS_DIR / "funksvd_model.pkl").exists(),
            "loaded": funk is not None,
            "configuration": {
                "weight": config["funkSvdWeight"],
                "factors": getattr(funk, "k", None),
                "epochs": getattr(funk, "epochs", None),
                "learningRate": getattr(funk, "lr", None),
                "regularization": getattr(funk, "reg", None),
            },
            "artifacts": [
                artifact(MODELS_DIR / "funksvd_model.pkl"),
                artifact(MODELS_DIR / "user_item_matrix.npz"),
                artifact(MODELS_DIR / "user_id_map.pkl"),
                artifact(MODELS_DIR / "movie_id_map.pkl"),
            ],
        },
        {
            "key": "ease_multvae",
            "name": "EASE + Mult-VAE",
            "category": "hybrid: linear item model and neural autoencoder",
            "purpose": "Recommendations from the films a user has liked",
            "available": status["hybridAvailable"] if load_artifacts else (
                MODELS_DIR / HYBRID_FILE
            ).exists(),
            "loaded": bool(status["hybridAvailable"]),
            "configuration": dict(art["hybrid"].meta) if art.get("hybrid") else {},
            "artifacts": [artifact(MODELS_DIR / HYBRID_FILE)],
        },
        {
            "key": "tfidf",
            "name": "TF-IDF Content Similarity",
            "category": "content based",
            "purpose": "Recommendations related to favorite titles",
            "available": status["contentModelAvailable"] if load_artifacts else all(
                (MODELS_DIR / name).exists()
                for name in ("tfidf_matrix.npz", "title_to_idx.pkl")
            ),
            "loaded": bool(status["contentModelAvailable"]),
            "configuration": {"similarity": "cosine"},
            "artifacts": [
                artifact(MODELS_DIR / "tfidf_matrix.npz"),
                artifact(MODELS_DIR / "title_to_idx.pkl"),
            ],
        },
        {
            "key": "hybrid_ranker",
            "name": "Hybrid Ranker",
            "category": "ensemble",
            "purpose": "Blends available scores and genre preference signals",
            "available": True,
            "loaded": True,
            "configuration": config,
            "artifacts": [],
        },
        {
            "key": "user_similarity",
            "name": "User Similarity Diagnostics",
            "category": "diagnostic",
            "purpose": "Nearest-user inspection for mapped MovieLens accounts",
            "available": (MODELS_DIR / "user_item_matrix.npz").exists(),
            "loaded": bool(art),
            "configuration": {
                "method": "cosine",
                "neighbors": config["similarUserCount"],
                "minimumSimilarity": config["minimumSimilarity"],
            },
            "artifacts": [artifact(MODELS_DIR / "user_item_matrix.npz")],
        },
    ]
    return {
        "status": status,
        "activeConfig": config,
        "models": models,
        "pipeline": [
            "liked_films", "ease_and_multvae_scores",
            "recency_and_genre_boost", "language_filter",
            "rank_and_enrich",
        ],
    }


def get_user_ml_profile(movielens_user_id: int | None) -> dict:
    """Calculate read-only collaborative-filtering diagnostics for one user."""
    if movielens_user_id in (None, ""):
        return {
            "mapped": False,
            "movieLensUserId": None,
            "message": "No MovieLens user is mapped to this account",
            "model": get_model_status(load_artifacts=False),
            "similarUsers": [],
        }

    status = get_model_status(load_artifacts=True)
    if not status.get("artifactsAvailable"):
        return {
            "mapped": False,
            "movieLensUserId": movielens_user_id,
            "message": "Model artifacts are unavailable",
            "model": status,
            "similarUsers": [],
        }
    try:
        movielens_user_id = int(movielens_user_id)
    except (TypeError, ValueError):
        movielens_user_id = -1
    art = _cache["art"]
    if not _load_cf(art):
        return {
            "mapped": False,
            "movieLensUserId": movielens_user_id,
            "message": "Model artifacts are unavailable",
            "model": status,
            "similarUsers": [],
        }
    status = get_model_status()
    row_index = art["user_id_map"].get(movielens_user_id)
    if row_index is None:
        return {
            "mapped": False,
            "movieLensUserId": movielens_user_id,
            "message": "The mapped MovieLens user is not present in the training artifacts",
            "model": status,
            "similarUsers": [],
        }

    matrix = art["user_item"].tocsr()
    user_vector = matrix.getrow(row_index)
    user_norm = float(np.sqrt(user_vector.multiply(user_vector).sum()))
    if art.get("user_norms") is None:
        art["user_norms"] = np.sqrt(matrix.multiply(matrix).sum(axis=1)).A1
    norms = art["user_norms"]
    similarities = np.zeros(matrix.shape[0], dtype=np.float32)
    if user_norm > 0:
        products = matrix.dot(user_vector.T).toarray().ravel()
        denominator = norms * user_norm
        np.divide(products, denominator, out=similarities, where=denominator > 0)
    similarities[row_index] = -1

    config = _serving_config()
    minimum = float(config["minimumSimilarity"])
    candidate_indices = np.where(
        (similarities >= minimum) & (similarities > 0)
    )[0]
    count = int(config["similarUserCount"])
    ordered = candidate_indices[np.argsort(similarities[candidate_indices])[-count:]][::-1]
    similar_users = [
        {
            "movieLensUserId": int(art["idx_to_user"].get(int(index), -1)),
            "similarity": round(float(similarities[index]), 4),
        }
        for index in ordered
    ]
    return {
        "mapped": True,
        "movieLensUserId": movielens_user_id,
        "ratingCount": int(user_vector.nnz),
        "meanRating": round(float(user_vector.data.mean()), 3) if user_vector.nnz else None,
        "catalogCoverage": round(float(user_vector.nnz / matrix.shape[1]), 6),
        "similarityMethod": "cosine",
        "similarUsers": similar_users,
        "model": status,
    }


# ── Public API ────────────────────────────────────────────────────────────────

def get_recommendations(
    favorite_movie_tmdb_ids: list = None,
    favorite_genres: list = None,
    watched_tmdb_ids: list = None,
    movielens_user_id: int | None = None,
    preferred_languages: list = None,
    n: int = 20,
    section: str = "recommended",
) -> list:
    """
    Return n movie dicts enriched with recommendationScore and reason.

    Parameters
    ----------
    favorite_movie_tmdb_ids : user's saved TMDB movie IDs
    favorite_genres         : user's genre preferences
    watched_tmdb_ids        : TMDB IDs to exclude (already watched)
    preferred_languages     : ISO 639-1 language codes (e.g. ["en", "hi"])
    n                       : number of results
    section                 : "recommended" | "favorites" | "trending"
    """
    if section == "trending":
        return movie_service.get_trending(limit=n)

    if section == "favorites":
        if favorite_movie_tmdb_ids:
            result = _recs_by_favorites(
                favorite_movie_tmdb_ids, watched_tmdb_ids or [], n,
                preferred_languages=preferred_languages,
            )
            if result:
                return result
        return _genre_discovery(
            favorite_genres or [],
            watched_tmdb_ids or [],
            favorite_movie_tmdb_ids or [],
            preferred_languages=preferred_languages,
            n=n,
        )

    return _personalized_blend(
        favorite_movie_tmdb_ids or [],
        favorite_genres or [],
        watched_tmdb_ids or [],
        n,
        movielens_user_id,
        preferred_languages=preferred_languages,
    )


def _personalized_blend(fav_tmdb, fav_genres, watched_tmdb, n, movielens_user_id=None,
                        preferred_languages=None):
    """
    Personalized recommendations using all available signals.

    Accounts without a MovieLens link are ranked by the hybrid when it knows at
    least one of their liked films, else by content + genre + popularity.
    Linked accounts add FunkSVD to the latter.
    """
    art = _load()
    if art is None:
        return movie_service.get_trending(limit=n)

    config = _serving_config()
    seen = set(watched_tmdb) | set(fav_tmdb)

    if not movielens_user_id and art.get("hybrid") is not None:
        liked = art["hybrid"].rows_for(
            art["tmdb2movie"].get(int(tmdb)) for tmdb in fav_tmdb
        )
        if len(liked):
            ranked = _hybrid_ranked(
                art, liked, seen, fav_genres,
                preferred_languages, n, float(config["genreBoost"]),
            )
            if ranked:
                return ranked

    # Diversified candidate pool instead of pure popularity
    cands = _diversified_candidate_pool(
        art, fav_genres, fav_tmdb, seen,
        n=int(config["candidatePoolSize"]),
        user_id=movielens_user_id or hash(tuple(sorted(fav_tmdb or []))) if fav_tmdb else None,
    )
    if not cands:
        return movie_service.get_trending(limit=n)

    if preferred_languages:
        cands = _filter_by_language(cands, preferred_languages, art)

    # Score from all available signals
    s_pop = _score_pop(cands, art)
    s_funk = _score_funk(movielens_user_id, cands, art) if movielens_user_id else {}
    s_content = _score_content(fav_tmdb, cands, art) if fav_tmdb else {}
    s_genre = _score_genre(fav_genres, cands, art) if fav_genres else {}

    # Adaptive weights based on available signals (NB09 switching strategy)
    has_cf = bool(s_funk)
    has_content = bool(s_content)
    has_genre = bool(s_genre)

    if has_cf:
        w_pop = float(config["popularityWeight"]) * 0.3
        w_funk = float(config["funkSvdWeight"])
        w_content = 0.15 if has_content else 0.0
        w_genre = 0.10 if has_genre else 0.0
    elif has_content and has_genre:
        w_pop = 0.10
        w_funk = 0.0
        w_content = 0.55
        w_genre = 0.35
    elif has_content:
        w_pop = 0.15
        w_funk = 0.0
        w_content = 0.85
        w_genre = 0.0
    elif has_genre:
        w_pop = 0.30
        w_funk = 0.0
        w_content = 0.0
        w_genre = 0.70
    else:
        w_pop = 1.0
        w_funk = 0.0
        w_content = 0.0
        w_genre = 0.0

    # Compute final blended score
    final = {}
    for mid in cands:
        score = (
            w_pop * s_pop.get(mid, 0)
            + w_funk * s_funk.get(mid, 0)
            + w_content * s_content.get(mid, 0)
            + w_genre * s_genre.get(mid, 0)
        )
        final[mid] = score

    top = sorted(final, key=final.get, reverse=True)[:n]

    ranked_movies = []
    for mid in top:
        tmdb = art["movie2tmdb"].get(mid)
        if not tmdb:
            continue
        ranked_movies.append((int(tmdb), mid))

    movies_by_id = {
        movie["id"]: movie
        for movie in movie_service.get_by_ids(
            [tmdb_id for tmdb_id, _ in ranked_movies]
        )
    }
    result = []
    for tmdb_id, mid in ranked_movies:
        movie = movies_by_id.get(tmdb_id)
        if not movie:
            continue
        movie["recommendationScore"] = round(final[mid], 4)
        movie["scoreComponents"] = {
            "popularity": round(float(s_pop.get(mid, 0)), 4),
            "funkSvd": round(float(s_funk.get(mid, 0)), 4) if s_funk else None,
            "content": round(float(s_content.get(mid, 0)), 4) if s_content else None,
            "genre": round(float(s_genre.get(mid, 0)), 4) if s_genre else None,
            "final": round(float(final[mid]), 4),
        }
        if has_cf:
            movie["reason"] = "Personalized from your viewing profile"
        elif s_content.get(mid, 0) > 0.3:
            movie["reason"] = "Similar to films you love"
        elif s_genre.get(mid, 0) > 0.5:
            movie["reason"] = "Matches your genre preferences"
        else:
            movie["reason"] = "Popular and highly rated"
        result.append(movie)

    return result[:n]


def _hybrid_ranked(art, liked, excluded, fav_genres, preferred_languages, n, genre_boost) -> list:
    """Top films from the hybrid, skipping ones the user already knows."""
    model, films = art["hybrid"], art["hybrid_films"]
    total, parts = model.score(liked)

    shown = np.array([f is not None and f[0] not in excluded for f in films])
    if preferred_languages:
        languages = set(preferred_languages)
        in_language = shown & np.array([f is not None and f[1] in languages for f in films])
        if in_language.any():
            shown = in_language

    genre = np.zeros(len(films), dtype=np.float32)
    if fav_genres:
        wanted = set(fav_genres)
        for row in np.flatnonzero(shown):
            have = films[row][2]
            if have:
                genre[row] = genre_boost * len(wanted & have) / len(wanted | have)
    # The model's totals depend on its blend weights, so put them on a 0..1
    # scale first: the genre boost then means the same for any model file.
    scaled = (total - total.min()) / (total.max() - total.min() + 1e-9)
    final = np.where(shown, scaled + genre, -np.inf)

    ranked, taken = [], set()
    # A few extra rows in case two of them are the same film.
    for row in np.argsort(-final)[:n + 10]:
        if len(ranked) == n or not np.isfinite(final[row]):
            break
        tmdb_id = films[row][0]
        if tmdb_id not in taken:
            taken.add(tmdb_id)
            ranked.append((tmdb_id, int(row)))

    movies_by_id = {
        movie["id"]: movie
        for movie in movie_service.get_by_ids([tmdb_id for tmdb_id, _ in ranked])
    }
    result = []
    for tmdb_id, row in ranked:
        movie = movies_by_id.get(tmdb_id)
        if not movie:
            continue
        movie["recommendationScore"] = round(float(final[row]), 4)
        movie["scoreComponents"] = {
            # ease + multVae + recency is rescaled to 0..1 before genre is added.
            **{name: round(float(values[row]), 4) for name, values in parts.items()},
            "genre": round(float(genre[row]), 4),
            "final": round(float(final[row]), 4),
        }
        source = model.because_of(liked, row)
        movie["reason"] = (
            f"Because you liked {films[source][3]}"
            if source is not None and films[source] else "Popular with other viewers"
        )
        result.append(movie)
    return result


def rank_catalog(liked_tmdb_ids) -> list:
    """Every film as (tmdb_id, score), best match for these liked films first.

    No metadata is fetched: surveys use this to choose among thousands of films.
    Without a model or a known liked film the order is overall popularity.
    """
    art = _load()
    if art is None:
        return []
    model = art.get("hybrid")
    liked = model.rows_for(
        art["tmdb2movie"].get(int(tmdb)) for tmdb in liked_tmdb_ids
    ) if model else []
    if len(liked):
        total, _ = model.score(liked)
        films = art["hybrid_films"]
        ranked = ((films[row], float(total[row])) for row in np.argsort(-total))
        pairs = [(film[0], score) for film, score in ranked if film is not None]
    else:
        pairs = sorted(art["bayesian"].items(), key=lambda pair: -pair[1])
    # Two model rows can be the same film; the better one comes first.
    unique = {}
    for tmdb_id, score in pairs:
        unique.setdefault(int(tmdb_id), score)
    return list(unique.items())


def _recs_by_favorites(fav_tmdb, watched_tmdb, n, preferred_languages=None) -> list:
    """Content-based recommendations seeded by the user's favourite movies."""
    from sklearn.metrics.pairwise import cosine_similarity as cos_sim

    art = _load()
    if art is None:
        return []

    lang_set = set(preferred_languages) if preferred_languages else None
    seen  = set(watched_tmdb)
    # A favourite still says what someone likes after they mark it as watched.
    seeds = fav_tmdb[:5]
    if not seeds:
        return []

    tfidf        = art["tfidf"]
    title_to_idx = art["title_to_idx"]
    idx_to_title = art["idx_to_title"]

    agg_sim     = None
    seed_titles = []

    for tmdb_id in seeds:
        movie = movie_service.get_by_id(int(tmdb_id), enrich=False)
        if not movie:
            continue
        title = movie.get("title", "")
        if title not in title_to_idx:
            continue
        idx = int(title_to_idx[title])
        sim = cos_sim(tfidf[int(idx)], tfidf).flatten()
        agg_sim = sim if agg_sim is None else agg_sim + sim
        seed_titles.append(title)

    if agg_sim is None:
        return []

    agg_sim /= len(seed_titles)  # Average similarity across seeds

    if len(seed_titles) > 1:
        reason = f"Based on {seed_titles[0]} and {len(seed_titles) - 1} more"
    else:
        reason = f"Because you liked {seed_titles[0]}"
    scored = sorted(enumerate(agg_sim), key=lambda x: x[1], reverse=True)

    excluded = set(fav_tmdb) | seen
    title_to_tmdb = movie_service.title_to_id()
    ranked_movies = []
    for row_idx, score in scored:
        if len(ranked_movies) >= n:
            break
        title = idx_to_title.get(row_idx)
        if not title:
            continue
        tmdb_id = title_to_tmdb.get(title)
        if tmdb_id is None or tmdb_id in excluded:
            continue
        if lang_set and movie_service.language_of(tmdb_id) not in lang_set:
            continue
        ranked_movies.append((tmdb_id, score))

    movies_by_id = {
        movie["id"]: movie
        for movie in movie_service.get_by_ids(
            [tmdb_id for tmdb_id, _ in ranked_movies]
        )
    }
    result = []
    for tmdb_id, score in ranked_movies:
        movie = movies_by_id.get(tmdb_id)
        if not movie:
            continue
        movie["recommendationScore"] = round(float(score), 4)
        movie["scoreComponents"] = {
            "contentSimilarity": round(float(score), 4),
            "final": round(float(score), 4),
        }
        movie["reason"] = reason
        result.append(movie)

    return result


def _genre_discovery(fav_genres, watched_tmdb, fav_tmdb, preferred_languages=None, n=20):
    """
    Genre-based discovery for the "favorites" section when the user has no
    favorite movies saved (or they didn't resolve in TF-IDF).
    Picks highly-rated movies from the user's preferred genres, different
    from what _personalized_blend returns by using a different selection
    strategy (genre-purity over blended scoring).
    """
    art = _load()
    if art is None:
        return movie_service.get_trending(limit=n)

    if not fav_genres:
        return movie_service.get_trending(limit=n)

    genre_index = art.get("genre_index", {})
    seen = set(watched_tmdb) | set(fav_tmdb)
    lang_set = set(preferred_languages) if preferred_languages else None

    genre_mids = set()
    for genre in fav_genres:
        genre_mids.update(genre_index.get(genre, []))

    scored = []
    for mid in genre_mids:
        tmdb = art["movie2tmdb"].get(mid)
        if not tmdb or tmdb in seen:
            continue
        movie = movie_service.get_by_id(int(tmdb), enrich=False)
        if not movie:
            continue
        if lang_set and movie_service.language_of(int(tmdb)) not in lang_set:
            continue
        movie_genres = set(movie.get("genres", []))
        fav_set = set(fav_genres)
        overlap = len(fav_set & movie_genres)
        pop = art["bayesian"].get(tmdb, 0)
        scored.append((mid, tmdb, overlap, pop))

    scored.sort(key=lambda x: (x[2], x[3]), reverse=True)

    ranked = scored[:n]
    movies_by_id = {
        m["id"]: m
        for m in movie_service.get_by_ids([tmdb for _, tmdb, _, _ in ranked])
    }
    result = []
    for mid, tmdb, overlap, pop in ranked:
        movie = movies_by_id.get(int(tmdb))
        if not movie:
            continue
        movie["recommendationScore"] = round(overlap * 0.7 + pop * 0.3, 4)
        movie["scoreComponents"] = {
            "genreOverlap": overlap,
            "popularity": round(pop, 4),
            "final": round(overlap * 0.7 + pop * 0.3, 4),
        }
        movie["reason"] = f"Top rated in {', '.join(fav_genres[:3])}"
        result.append(movie)

    return result or movie_service.get_trending(limit=n)
