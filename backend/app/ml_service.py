"""
ML Recommendation Service — wraps the hybrid model from NB09.

Loading strategy
----------------
Artefacts are loaded lazily on first request and cached in module state.
This avoids a 30-60 s startup cost and allows the web server to respond to
/health probes immediately after launch.

Fallback hierarchy
------------------
1. Full hybrid (FunkSVD + NeuMF + TF-IDF + popularity)  <- preferred
2. FunkSVD + TF-IDF + popularity                         <- if NeuMF unavailable
3. TF-IDF content + popularity                           <- if no ML models at all
4. movie_service.get_trending()                          <- last resort

Recommendation sections
-----------------------
  section="recommended"  -> personalized blend: content + popularity + genre + CF
  section="favorites"    -> content-based seeded by favourite movies
  section="trending"     -> pure popularity sort (no ML)
"""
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
    "ncf_model_weights.pt", "ncf_config.pkl",
    "ncf_user_enc.pkl", "ncf_movie_enc.pkl",
    "tfidf_matrix.npz", "title_to_idx.pkl",
]

def _ensure_models():
    """Download production models from Hugging Face if not present locally."""
    missing = [f for f in _REQUIRED_FILES if not (MODELS_DIR / f).exists()]
    if not missing:
        return
    try:
        from huggingface_hub import hf_hub_download
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        logger.info("Downloading %d model files from %s", len(missing), HF_REPO_ID)
        for fname in missing:
            logger.info("  Fetching %s ...", fname)
            hf_hub_download(
                repo_id=HF_REPO_ID,
                filename=fname,
                local_dir=str(MODELS_DIR),
                repo_type="model",
            )
        logger.info("Model download complete")
    except ImportError:
        logger.warning("huggingface_hub not installed; cannot auto-download models")
    except Exception as exc:
        logger.error("Model download failed: %s", exc)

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

        # ── User-item matrix + mappings (NB06) ───────────────────────────────
        art["user_item"]  = sp.load_npz(MODELS_DIR / "user_item_matrix.npz")
        art["global_mean"] = float(art["user_item"].data.mean())

        with open(MODELS_DIR / "user_id_map.pkl", "rb") as f:
            _u = pickle.load(f)
        with open(MODELS_DIR / "movie_id_map.pkl", "rb") as f:
            _m = pickle.load(f)
        art["user_id_map"]  = _u["user2idx"]
        art["idx_to_user"] = {index: user for user, index in _u["user2idx"].items()}
        art["movie_id_map"] = _m["movie2idx"]
        art["idx_to_movie"] = _m["idx2movie"]

        # ── FunkSVD (NB07) ───────────────────────────────────────────────────
        with open(MODELS_DIR / "funksvd_model.pkl", "rb") as f:
            art["funk"] = pickle.load(f)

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
        art["bayesian"] = master.set_index("tmdb_id")["bayesian_score"].to_dict()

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

        # ── NeuMF (NB08) — optional ──────────────────────────────────────────
        try:
            import torch
            import torch.nn as nn

            with open(MODELS_DIR / "ncf_config.pkl",    "rb") as f: ncf_cfg   = pickle.load(f)
            art["ncf_config"] = ncf_cfg
            with open(MODELS_DIR / "ncf_user_enc.pkl",  "rb") as f: art["user_enc"]  = pickle.load(f)
            with open(MODELS_DIR / "ncf_movie_enc.pkl", "rb") as f: art["movie_enc"] = pickle.load(f)

            DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

            class _NeuMF(nn.Module):
                def __init__(self, n_users, n_movies, gmf_dim=32, mlp_dim=64,
                             mlp_layers=(128, 64, 32), dropout=0.2):
                    super().__init__()
                    self.gmf_user_emb = nn.Embedding(n_users, gmf_dim)
                    self.gmf_item_emb = nn.Embedding(n_movies, gmf_dim)
                    self.mlp_user_emb = nn.Embedding(n_users, mlp_dim)
                    self.mlp_item_emb = nn.Embedding(n_movies, mlp_dim)
                    mlp_in, layers = mlp_dim * 2, []
                    for out in mlp_layers:
                        layers += [nn.Linear(mlp_in, out), nn.ReLU(), nn.Dropout(dropout)]
                        mlp_in = out
                    self.mlp_tower = nn.Sequential(*layers)
                    self.output = nn.Linear(gmf_dim + list(mlp_layers)[-1], 1)

                def forward(self, u, i):
                    g = self.gmf_user_emb(u) * self.gmf_item_emb(i)
                    m = self.mlp_tower(torch.cat([
                        self.mlp_user_emb(u), self.mlp_item_emb(i)
                    ], 1))
                    return 0.5 + 4.5 * torch.sigmoid(
                        self.output(torch.cat([g, m], 1))
                    ).squeeze(1)

            ncf = _NeuMF(**ncf_cfg).to(DEVICE)
            ncf.load_state_dict(
                torch.load(MODELS_DIR / "ncf_model_weights.pt", map_location=DEVICE)
            )
            ncf.eval()
            art["ncf"], art["ncf_device"], art["ncf_ok"] = ncf, DEVICE, True
            logger.info("NeuMF loaded on %s", DEVICE)
        except Exception as e:
            art["ncf_ok"] = False
            art["user_enc"] = art["movie_enc"] = {}
            logger.warning("NeuMF not available: %s", e)

        _cache["art"] = art
        logger.info("ML artefacts ready (global_mean=%.4f)", art["global_mean"])

    except Exception as exc:
        logger.error("ML artefact load failed: %s", exc)
        _cache["art"] = None

    _cache["loaded"] = True
    return _cache["art"]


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
    if user_id not in art["user_id_map"]:
        return {}
    row    = art["user_id_map"][user_id]
    scores = {
        m: art["funk"].predict(row, art["movie_id_map"][m])
        if m in art["movie_id_map"] else art["global_mean"]
        for m in mids
    }
    return _minmax(scores)


def _score_ncf(user_id, mids, art) -> dict:
    if not art.get("ncf_ok") or user_id not in art.get("user_enc", {}):
        return {}
    import torch
    u_idx = art["user_enc"][user_id]
    known = [m for m in mids if m in art["movie_enc"]]
    scores = {m: art["global_mean"] for m in mids if m not in art["movie_enc"]}
    if known:
        with torch.no_grad():
            u_t = torch.full((len(known),), u_idx, dtype=torch.long, device=art["ncf_device"])
            m_t = torch.tensor([art["movie_enc"][m] for m in known], dtype=torch.long, device=art["ncf_device"])
            for m, p in zip(known, art["ncf"](u_t, m_t).cpu().tolist()):
                scores[m] = p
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
            "funkSvdAvailable": False,
            "neuMfAvailable": False,
            "contentModelAvailable": False,
        }
    return {
        "artifactsLoaded": True,
        "artifactsAvailable": True,
        "funkSvdAvailable": "funk" in art,
        "neuMfAvailable": bool(art.get("ncf_ok")),
        "contentModelAvailable": "tfidf" in art,
        "trainingUsers": len(art.get("user_id_map", {})),
        "trainingMovies": len(art.get("movie_id_map", {})),
        "globalMeanRating": round(float(art.get("global_mean", 0)), 4),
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
            "purpose": "Personalized rating prediction",
            "available": status["funkSvdAvailable"] if load_artifacts else (
                MODELS_DIR / "funksvd_model.pkl"
            ).exists(),
            "loaded": bool(status["funkSvdAvailable"]),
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
            "key": "neumf",
            "name": "NeuMF",
            "category": "neural collaborative filtering",
            "purpose": "Non-linear user-item interaction scoring",
            "available": status["neuMfAvailable"] if load_artifacts else all(
                (MODELS_DIR / name).exists() for name in (
                    "ncf_model_weights.pt", "ncf_config.pkl",
                    "ncf_user_enc.pkl", "ncf_movie_enc.pkl",
                )
            ),
            "loaded": bool(status["neuMfAvailable"]),
            "configuration": {
                "weight": config["neuMfWeight"],
                **(art.get("ncf_config") or {}),
            },
            "artifacts": [
                artifact(MODELS_DIR / "ncf_model_weights.pt"),
                artifact(MODELS_DIR / "ncf_config.pkl"),
                artifact(MODELS_DIR / "ncf_user_enc.pkl"),
                artifact(MODELS_DIR / "ncf_movie_enc.pkl"),
            ],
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
            "diversified_candidate_pool", "component_scoring",
            "score_normalization", "weighted_blend",
            "genre_boost", "rank_and_enrich",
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

    For cold-start users (no MovieLens mapping): content similarity + genre + popularity
    For mapped users: adds FunkSVD and NeuMF collaborative signals
    """
    art = _load()
    if art is None:
        return movie_service.get_trending(limit=n)

    config = _serving_config()
    seen = set(watched_tmdb)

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
    s_ncf = _score_ncf(movielens_user_id, cands, art) if movielens_user_id else {}
    s_content = _score_content(fav_tmdb, cands, art) if fav_tmdb else {}
    s_genre = _score_genre(fav_genres, cands, art) if fav_genres else {}

    # Adaptive weights based on available signals (NB09 switching strategy)
    has_cf = bool(s_funk or s_ncf)
    has_content = bool(s_content)
    has_genre = bool(s_genre)

    if has_cf:
        w_pop = float(config["popularityWeight"]) * 0.3
        w_funk = float(config["funkSvdWeight"])
        w_ncf = float(config["neuMfWeight"])
        w_content = 0.15 if has_content else 0.0
        w_genre = 0.10 if has_genre else 0.0
    elif has_content and has_genre:
        w_pop = 0.10
        w_funk = 0.0
        w_ncf = 0.0
        w_content = 0.55
        w_genre = 0.35
    elif has_content:
        w_pop = 0.15
        w_funk = 0.0
        w_ncf = 0.0
        w_content = 0.85
        w_genre = 0.0
    elif has_genre:
        w_pop = 0.30
        w_funk = 0.0
        w_ncf = 0.0
        w_content = 0.0
        w_genre = 0.70
    else:
        w_pop = 1.0
        w_funk = 0.0
        w_ncf = 0.0
        w_content = 0.0
        w_genre = 0.0

    # Compute final blended score
    final = {}
    for mid in cands:
        score = (
            w_pop * s_pop.get(mid, 0)
            + w_funk * s_funk.get(mid, 0)
            + w_ncf * s_ncf.get(mid, 0)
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
            "neuMf": round(float(s_ncf.get(mid, 0)), 4) if s_ncf else None,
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


def _recs_by_favorites(fav_tmdb, watched_tmdb, n, preferred_languages=None) -> list:
    """Content-based recommendations seeded by the user's favourite movies."""
    from sklearn.metrics.pairwise import cosine_similarity as cos_sim

    art = _load()
    if art is None:
        return []

    lang_set = set(preferred_languages) if preferred_languages else None
    seen  = set(watched_tmdb)
    seeds = [t for t in fav_tmdb if t not in seen][:5]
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
