"""
Publish a model release to the private Hugging Face repository and record it in git.

    huggingface-cli login                 # once, with a token that can write
    python scripts/upload_models_hf.py --tag serving-2027-01-01
    python scripts/upload_models_hf.py --tag serving-2027-02-01 --experiments

The served files, the model card and (with --experiments) the experimental models go
up in one commit. Its hash and the checksum of every served file are written to
backend/models.revision and backend/models.sha256. Commit both: the application and
the deploy use exactly that release.

The repository must stay private. user_item_matrix.npz holds the MovieLens ratings,
and that dataset's licence does not allow redistributing them (DATA_LICENSES.md).
"""
import argparse
import hashlib
import pathlib
import sys

from huggingface_hub import CommitOperationAdd, HfApi

REPO_ID = "Skywalker1910/movie-rec-models"
ROOT = pathlib.Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
MODEL_CARD = ROOT / "data_science" / "MODEL_CARD.md"

# The same files as backend/app/ml_service.py loads; a test compares the two.
SERVED_FILES = [
    "funksvd_model.pkl",
    "user_item_matrix.npz",
    "user_id_map.pkl",
    "movie_id_map.pkl",
    "tfidf_matrix.npz",
    "title_to_idx.pkl",
    "hybrid_model.npz",
]

# Kept for reproducibility, never loaded by the application: folder -> local files.
EXPERIMENTS = {
    "funksvd_v3": ["models/v3/funksvd_*"],
    "ncf_v3": ["models/v3/ncf_*"],
    "ncf_v2": ["models/ncf_*"],
    "multvae": [".local/exp/multvae.pt"],
    "factors": ["models/funksvd_*_factors.npy", "models/hybrid_weight_search.pkl"],
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def experiment_operations():
    for folder, patterns in EXPERIMENTS.items():
        files = sorted(path for pattern in patterns for path in ROOT.glob(pattern))
        if not files:
            print(f"  SKIP (no local files): experiments/{folder}")
        for path in files:
            yield CommitOperationAdd(f"experiments/{folder}/{path.name}", str(path))


def main():
    parser = argparse.ArgumentParser(description="Publish a model release")
    parser.add_argument("--tag", required=True, help="Release name, e.g. serving-2027-01-01")
    parser.add_argument("--experiments", action="store_true",
                        help="Also upload the experimental models")
    args = parser.parse_args()

    missing = [name for name in SERVED_FILES if not (MODELS / name).exists()]
    if missing:
        sys.exit(f"Missing from models/: {', '.join(missing)}")

    api = HfApi()
    api.create_repo(REPO_ID, repo_type="model", exist_ok=True, private=True)
    if not api.model_info(REPO_ID).private:
        sys.exit(f"{REPO_ID} is public. The dataset licence forbids redistributing "
                 "the ratings in it. Make the repository private first.")

    operations = [CommitOperationAdd(name, str(MODELS / name)) for name in SERVED_FILES]
    operations.append(CommitOperationAdd("README.md", str(MODEL_CARD)))
    if args.experiments:
        operations.extend(experiment_operations())

    print(f"Uploading {len(operations)} files in one commit...")
    revision = api.create_commit(
        repo_id=REPO_ID, repo_type="model", operations=operations,
        commit_message=f"Release {args.tag}",
    ).oid
    api.create_tag(REPO_ID, tag=args.tag, revision=revision, repo_type="model")

    manifest = "".join(f"{sha256(MODELS / name)}  {name}\n" for name in SERVED_FILES)
    (ROOT / "backend" / "models.sha256").write_bytes(manifest.encode())
    (ROOT / "backend" / "models.revision").write_bytes(f"{revision}\n".encode())
    print(f"Released {args.tag} at {revision}")
    print("Commit backend/models.sha256 and backend/models.revision to deploy it.")


if __name__ == "__main__":
    main()
