# Local Development and Verification

Use one Python virtual environment at the repository root for the API, research utilities, and tests. The React client has its own Node dependency directory.

## Requirements

- Python 3.11 or newer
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
npm start
```

The client runs at `http://localhost:3000`; the API runs at `http://localhost:5000`. `GET /health` checks API readiness and reports whether TMDB is configured. To check a configured TMDB credential and one movie response, run `python -m scripts.check_tmdb` from `backend/`.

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

The backend tests include account separation, administrator controls, malformed input, TMDB client behavior, and recommendation diversity. Frontend tests cover the landing page, dashboard, administration page, image fallback, and shared search behavior. A passing test suite does not measure the quality of live recommendations.

## Data and demo profiles

The research notebooks expect the source snapshots and processed Parquet files described in [data preparation](../data_science/04_preprocessing.md). Model artifacts are read from `models/` by default; `MODELS_DIR` and `PROCESSED_DIR` can override these locations. The backend can download missing required artifacts from the configured Hugging Face model repository when available. Treat downloaded pickle and PyTorch artifacts as trusted deployment inputs.

From the repository root, `python scripts/seed_demo_users.py` creates six varied local demonstration accounts. Those accounts exercise onboarding and cold-start behavior. They do not add MovieLens ratings or retrain collaborative models.

## Docker

`docker compose up --build` starts the development stack with PostgreSQL, Flask, and the React development server. `docker-compose.prod.yml` describes the EC2 stack with gunicorn, nginx, persistent SQLite, and mounted model/data directories. See [deployment architecture](../architecture/system_architecture.md#deployment-and-operations) before changing production configuration.
