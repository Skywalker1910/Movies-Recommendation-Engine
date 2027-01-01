# Application Configuration and API Reference

This document lists application configuration and routes. See [system architecture](system_architecture.md) for subsystem diagrams, [model guide](../data_science/models.md) for inference methods, and [local setup](../development/local_setup.md) for commands.

The application is a research prototype deployed on EC2. It demonstrates how notebook artifacts can be integrated into a usable system; the deployment is sized for a small audience.

## Architecture

```text
React client -> nginx -> Flask application
                         |-- authentication and user profiles
                         |-- movie search and recommendation ranking
                         |-- TMDB API for current metadata and artwork
                         |-- serialized artifacts from ./models
                         `-- database
                             |-- SQLite in local and EC2 deployment
                             `-- PostgreSQL in development Docker Compose
```

## Directory structure

```text
backend/
|-- app/
|   |-- auth.py, user_routes.py            accounts and profiles
|   |-- movie_routes.py, recommendation_routes.py
|   |-- admin_routes.py, admin_service.py, admin_cli.py
|   |-- movie_service.py, tmdb_client.py   catalog and metadata
|   |-- ml_service.py, hybrid.py           recommendation ranking
|   |-- limits.py, input_validation.py, extensions.py
|   `-- models.py
|-- tests/
|-- config.py
|-- constraints.txt                        pinned versions
|-- gunicorn.conf.py                       model warm-up
|-- requirements.txt
`-- run.py
frontend/
|-- src/
|-- nginx.conf, security-headers.conf
|-- package.json
`-- package-lock.json
scripts/
deploy/
docker-compose.yml
docker-compose.prod.yml
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `FLASK_ENV` | `development` | Selects development, testing, or production settings |
| `SECRET_KEY` | Development placeholder | Flask secret; replace outside local development |
| `JWT_SECRET_KEY` | Development placeholder | JWT signing key; replace outside local development |
| `JWT_EXPIRES_HOURS` | `24` | Access-token lifetime |
| `DATABASE_URL` | Local SQLite | SQLAlchemy database connection |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed client origins |
| `ADMIN_JWT_SECRET_KEY` | Development placeholder | Separate administrator-token signing key |
| `ADMIN_SESSION_HOURS` | `4` | Administrator-session lifetime |
| `FRONTEND_URL` | `http://localhost:3000` | Base URL used for password-reset links |
| `PASSWORD_RESET_MINUTES` | `30` | Lifetime of administrator-issued reset links |
| `MODELS_DIR` | Repository `models/` | Optional artifact-directory override |
| `PROCESSED_DIR` | Repository `data_science/processed/` | Optional processed-data directory override |
| `TMDB_API_KEY` | Empty | TMDB API v3 developer key used by the backend |
| `TMDB_READ_TOKEN` | Empty | Optional bearer token; takes precedence over the API key |
| `TMDB_LANGUAGE` | `en-US` | Language for live movie metadata |
| `TMDB_TIMEOUT_SECONDS` | `5` | Timeout for one TMDB request |
| `TMDB_CACHE_TTL_SECONDS` | `86400` | Successful response cache lifetime |
| `TMDB_FAILURE_TTL_SECONDS` | `300` | Failed response cache lifetime |
| `TMDB_CACHE_MAX_ENTRIES` | `2048` | Maximum cached movies |
| `TMDB_MAX_WORKERS` | `8` | Maximum concurrent requests while enriching lists (1 to 16) |
| `PORT` | `5000` | Backend port for `python run.py` |

The React client reads `REACT_APP_API_URL` when it is started or built. Empty means the same origin, which is what the production nginx proxy expects.

Do not commit `backend/.env`.

The production application refuses to start unless `SECRET_KEY`, `JWT_SECRET_KEY`, and `ADMIN_JWT_SECRET_KEY` are distinct values of at least 32 characters and do not use the development placeholders. Set these values in the production environment before deployment. Production settings read the client address from one trusted proxy (the nginx container). See [limits](#limits) for request and input bounds.

### TMDB integration

The recommendation models continue to use the local MovieLens and TMDB snapshot so that experiments remain reproducible. Before movie results reach the client, the Flask service requests current TMDB metadata and merges it over the local record. The live response supplies current poster and backdrop paths, title, overview, release date, runtime, genres, votes, cast, director, IMDb ID, and production information.

Requests are cached in memory for 24 hours by default. Failed requests are cached for five minutes. Search, batch, trending, and recommendation results are enriched concurrently, with a default limit of eight requests at a time. If TMDB is unavailable, the service returns the local record and the React client retains its image fallback.

The health response reports `integrations.tmdb` as `configured` or `disabled` without exposing the credential. The React client contains no TMDB secret.

The credential check command is in [local setup](../development/local_setup.md#run-the-application).

TMDB requires attribution. The client includes an approved TMDB logo and the required notice. Review the [TMDB API terms](https://www.themoviedb.org/api-terms-of-use) before public deployment; the current terms contain separate restrictions for applications associated with machine learning or artificial intelligence.

## API surface

### Health

`GET /health` is public and not rate limited. It returns `status`, `env`, `recommender`, and `integrations.tmdb`. `recommender` is `loading` until the models are in, then `hybrid`, or `fallback` when the hybrid model is not available.

### Authentication

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create an account and return a JWT |
| `POST` | `/auth/login` | Authenticate and return a JWT |
| `POST` | `/auth/logout` | Revoke every token issued to the account so far (JWT required) |
| `GET` | `/auth/me` | Return the current user (JWT required) |
| `POST` | `/auth/reset-password` | Consume a one-time reset token |

A revoked token, or one for an inactive account or an account that must reset its password, is answered with HTTP 401.

### User profile

These routes require a user JWT.

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/user/profile` | Retrieve profile preferences |
| `PUT` | `/user/profile` | Update genres, favorite movies, and preferences |
| `PUT` | `/user/password` | Change the current password |
| `POST` | `/user/watch` | Add a movie to watch history |
| `DELETE` | `/user/watch/<movie_id>` | Remove a movie from watch history |
| `GET`, `PUT` | `/user/feedback/<movie_id>` | Read or change a like, a rating, or "not interested" |
| `POST` | `/user/events` | Record that a film was opened from a list |
| `GET`, `DELETE` | `/user/taste` | Taste card and badges; erase the collected data |
| `PUT` | `/user/surveys/settings` | Turn automatic quick rounds on or off |
| `POST` | `/user/surveys/next` | Get a quick round if one is due or requested |
| `POST` | `/user/surveys/<id>/start`, `/answers`, `/dismiss` | Work through a quick round |

[Taste profile, badges, and quick rounds](taste_profile.md) describes these routes, their limits, and the stored data. New accounts need 5 to 20 favorite movies, and an empty language list means any language. A password change revokes earlier tokens and returns a new one; a revoked token is answered with HTTP 401.

### Movies and recommendations

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/movies/search?q=<query>&limit=` | Search the local catalog |
| `GET` | `/movies/trending?limit=` | Return popular movies |
| `GET` | `/movies/<tmdb_id>` | Return one movie |
| `POST` | `/movies/batch` | Return multiple movies (`{"ids": [...]}`) |
| `GET` | `/movies/similar/<tmdb_id>?n=` | Return content-based matches |
| `GET` | `/movies/recommendations?section=&n=` | Return a user's recommendations (JWT required); `section` is `recommended`, `favorites`, or `trending` |
| `POST` | `/movies/preview` | Return recommendations from supplied `genres` and `movieIds` |

All of these except `/movies/recommendations` are public.

### Administration

Administration is isolated from the consumer application. Administrators use a separate account table, password, token signing key, browser token, and audit identity. Normal user login never evaluates administrator privileges, user tokens cannot call administration routes, and administrator tokens cannot call user routes. The portal is entered directly at `/admin`.

Provision an administrator independently from the user system. The command prompts for the password without requiring it as a command-line argument. Run it from `backend/`:

```powershell
python -m flask --app run:application create-admin
```

With the production Compose stack, run `docker compose -f docker-compose.prod.yml exec backend flask create-admin`. Running the command again for the same email sets a new password.

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/admin/auth/login` | Authenticate an isolated administrator account |
| `GET` | `/admin/auth/me` | Validate the administrator session |
| `POST` | `/admin/auth/logout` | Revoke the current administrator session |
| `POST` | `/admin/auth/reset-password` | Complete administrator password setup from a setup token (no current command or route issues one) |
| `GET` | `/admin/accounts` | List administrator accounts |
| `GET` | `/admin/summary` | Return account, integration, and model status |
| `GET` | `/admin/system/health` | Check API, database, TMDB, and model state |
| `POST` | `/admin/integrations/tmdb/check` | Run a live TMDB configuration probe |
| `DELETE` | `/admin/integrations/tmdb/cache` | Clear the in-memory TMDB cache |
| `GET` | `/admin/models` | Inventory every serving model and artifact |
| `POST` | `/admin/models/verify` | Load and verify the serving pipeline |
| `GET` | `/admin/users` | Search and paginate users |
| `GET`, `PATCH` | `/admin/users/<id>` | View or update controlled user attributes |
| `DELETE` | `/admin/users/<id>` | Delete a user and everything stored about them |
| `POST` | `/admin/users/<id>/password-reset` | Create a single-use reset link |
| `GET` | `/admin/users/<id>/ml-profile` | Calculate MovieLens and user-similarity diagnostics |
| `GET` | `/admin/users/<id>/recommendations` | Preview recommendations and score components |
| `GET` | `/admin/model-config` | Return active and previous serving configurations |
| `POST` | `/admin/model-config/versions` | Create a versioned configuration |
| `POST` | `/admin/model-config/versions/<id>/activate` | Roll back or activate a version |
| `GET` | `/admin/audit-log` | Return recent administrator actions |

Passwords and token values are never stored in plain text. A raw reset token is returned once to the administrator; the database stores only its SHA-256 digest. User and model changes are recorded in the audit log.

## Limits

Limits are counted per client address unless noted, and are kept in the memory of the one gunicorn worker. Exceeding one returns HTTP 429.

| Requests | Limit |
|---|---|
| Any route without its own limit | 300 a minute |
| User and administrator login, failed attempts only | 10 a minute and 100 an hour per address; 30 an hour per account |
| Registration, and user or administrator password reset | 5 a minute and 20 an hour |
| Password change, failed attempts only | 5 a minute |
| Movie search | 120 a minute |
| Preview | 20 a minute |

| Input | Bound |
|---|---|
| Request body | 64 KiB (HTTP 413 above it) |
| Password | 8 to 128 characters at registration, change, and reset; at least 12 for administrators |
| Name / email | 100 / 255 characters |
| Favorite genres / preferred languages | 50 / 30 |
| Favorite movies / watched movies | 5 to 20 / 1,000 (older accounts with more or fewer favorites keep them) |
| Movie batch | 100 IDs |
| Preview | 6 genres and 5 movie IDs |
| Results | 50 for search and user recommendations, 30 for similar and preview, 100 for trending |

## Recommendation behavior

Under gunicorn the catalog and models are loaded in a background thread after a start. The development server loads them on the first recommendation request. The collaborative filtering files are loaded only when an account linked to a MovieLens user asks.

The `recommended` section is ranked by the first path that applies:

1. Account linked to a MovieLens user: FunkSVD with TF-IDF, genre, and popularity signals.
2. At least one favorite film known to the model: the [EASE + Mult-VAE hybrid](../data_science/10_hybrid_recommender.md), with a genre boost and language filter.
3. Otherwise: TF-IDF content, genre, and popularity signals.
4. If the artifacts cannot be loaded: the trending list.

The `favorites` section uses TF-IDF similarity to saved films, or genre discovery when none can be used. Watched films are left out unless the user opted to include them; they are not used as a signal of taste. NeuMF is not served. The administration model inventory reports actual availability for each deployment.

The serving configuration holds `popularityWeight` and `funkSvdWeight` (linked accounts), `genreBoost` (hybrid path), `candidatePoolSize` (paths 1 and 3), and `similarUserCount` and `minimumSimilarity` (administrator diagnostics).

## Database

Local development and the EC2 deployment use SQLite; with the default URL the file is `backend/instance/movie_db.sqlite`, which is a persistent Docker volume in production. The database stores consumer users and isolated administrator accounts separately, along with account-security state, hashed reset tokens, versioned model configuration, and administrator-owned audit events. List and dictionary fields are serialized as JSON text for SQLite and PostgreSQL portability.

Docker Compose starts PostgreSQL 15, the Flask API, and the React development server. See [local setup](../development/local_setup.md#docker) for the command.

## Verification

The current development baseline has been checked for:

- backend tests for administrator authorization, user management, reset tokens, and model versions
- backend tests for malformed input, request size, rate limits, logout, and the authentication boundary
- backend tests for the TMDB client, recommendation diversity, and the hybrid ranker
- frontend component tests
- in CI, both image builds, a started backend answering `/health`, and a started nginx sending its security headers

See [local setup](../development/local_setup.md#test-and-build) for the test and build commands.

## Known limitations

- Ranking quality is checked offline only, and only for the hybrid and the notebook models; there is no online measurement yet, although the events for it are now recorded.
- FunkSVD cannot score accounts or movies outside its training mappings, and the hybrid only ranks films with at least 20 ratings before 2015.
- Live metadata depends on TMDB availability. The bundled snapshot and styled poster fallback provide degraded operation.
- The Create React App dependency chain is dated and reports transitive security advisories.
- Production configuration requires explicit secrets, a valid database URL, and a review of data and image licensing.
- The security review uses local test clients and dependency checks. It does not establish that the public deployment is free of vulnerabilities.
- Rate-limit counters and the TMDB cache are held in one process.

## Engineering reports

- [Frontend refactoring](../development/refactor_report.md) records removed duplicate search effects, dashboard request changes, and tests.
- [Security review](../security/security_review.md) records local abuse tests, fixes, and remaining risks.
