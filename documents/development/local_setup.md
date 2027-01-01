# Local Development and Verification

Use one Python virtual environment at the repository root for the API, research utilities, and tests. The React client has its own Node dependency directory.

## Requirements

- Python 3.11 or newer (CI and the production image use 3.11; CI uses Node.js 18)
- Node.js 18 or newer and npm
- Model artifacts and dataset files for model-backed recommendations; the API can still serve health and account routes without a completed model load

## Python environment

From the repository root on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt pytest
Copy-Item backend\.env.example backend\.env
```

The root `requirements.txt` includes the backend dependencies, notebook tools, and PyTorch. PyTorch is only needed for notebooks 08 and 09 and for training; the API serves without it. CI and the production image install exact versions with `pip install -r requirements.txt -c constraints.txt` from `backend/`.

On macOS or Linux, activate with `source .venv/bin/activate` and copy the example file with `cp backend/.env.example backend/.env`. Edit `backend/.env` for local settings. Keep API credentials and signing keys out of Git. The backend reads `backend/.env` through `python-dotenv`.

## Run the application

Start the backend from `backend/` in one terminal:

```powershell
Set-Location backend
python run.py
```

Start the frontend from `frontend/` in another terminal:

```powershell
Set-Location frontend
npm ci
$env:REACT_APP_API_URL='http://localhost:5000'
npm start
```

The client runs at `http://localhost:3000`; the API runs at `http://localhost:5000`. `REACT_APP_API_URL` is needed because the development server does not proxy API requests; on macOS or Linux use `REACT_APP_API_URL=http://localhost:5000 npm start`. `GET /health` reports whether TMDB is configured and the recommender state (`loading`, `hybrid`, or `fallback`). The development server loads the models on the first recommendation request, so it reports `loading` until then. To check a configured TMDB credential and one movie response, run `python -m scripts.check_tmdb` from `backend/`.

## Test and build

From `backend/`:

```powershell
python -m pytest tests/ -q
```

From `frontend/`:

```powershell
$env:CI='true'
npm test -- --watchAll=false
npm run build
```

The backend tests include account separation, administrator controls, malformed input, rate limits, logout, TMDB client behavior, recommendation diversity, and the hybrid ranker. Frontend tests cover the landing page, preview, dashboard, administration page, image fallback, and shared search behavior. CI runs both suites, builds both images, and checks that the started containers respond. A passing test suite does not measure the quality of live recommendations.

## Data and demo profiles

The research notebooks expect the source snapshots and processed Parquet files described in [data preparation](../data_science/04_preprocessing.md). The API needs `movies_metadata.csv`, `credits.csv`, and `links.csv` in `data/movielens/`, and `master_movies.parquet` in `data_science/processed/`; none of these are in Git. Model artifacts are read from `models/` by default; `MODELS_DIR` and `PROCESSED_DIR` can override these locations. The backend downloads missing required artifacts from the Hugging Face model repository `Skywalker1910/movie-rec-models` when it can, with the pickle files pinned to one revision. Treat downloaded pickle artifacts as trusted deployment inputs. To retrain and release the serving hybrid, see [the serving hybrid](../data_science/10_hybrid_recommender.md#retraining-and-releasing).

From the repository root, `python scripts/seed_demo_users.py` creates six varied local demonstration accounts. Those accounts exercise onboarding and cold-start behavior. They do not add MovieLens ratings or retrain collaborative models.

## Docker

`docker compose up --build` starts the development stack with PostgreSQL, Flask, and the React development server; it reads `backend/.env`, so create that file first. `docker-compose.prod.yml` describes the EC2 stack with gunicorn, nginx, persistent SQLite, and mounted model/data directories. See [deployment and operations](../architecture/system_architecture.md#deployment-and-operations) for deployment, backup, certificate, and monitoring steps before changing production configuration.
