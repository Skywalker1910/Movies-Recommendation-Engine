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
|   |-- auth.py
|   |-- user_routes.py
|   |-- movie_routes.py
|   |-- recommendation_routes.py
|   |-- movie_service.py
|   |-- ml_service.py
|   `-- models.py
|-- config.py
|-- requirements.txt
`-- run.py
frontend/
|-- src/
|-- package.json
`-- package-lock.json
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
| `TMDB_API_KEY` | Empty | TMDB API v3 developer key used by the backend |
| `TMDB_READ_TOKEN` | Empty | Optional bearer token; takes precedence over the API key |
| `TMDB_LANGUAGE` | `en-US` | Language for live movie metadata |
| `TMDB_CACHE_TTL_SECONDS` | `86400` | Successful response cache lifetime |
| `TMDB_MAX_WORKERS` | `8` | Maximum concurrent requests while enriching lists |
| `PORT` | `5000` | Backend port |

Do not commit `backend/.env`.

The production application refuses to start unless `SECRET_KEY`, `JWT_SECRET_KEY`, and `ADMIN_JWT_SECRET_KEY` are distinct values of at least 32 characters and do not use the development placeholders. Set these values in the production environment before deployment. The API rejects request bodies over 64 KiB. Profile arrays and public preview inputs are bounded before storage or scoring.

### TMDB integration

The recommendation models continue to use the local MovieLens and TMDB snapshot so that experiments remain reproducible. Before movie results reach the client, the Flask service requests current TMDB metadata and merges it over the local record. The live response supplies current poster and backdrop paths, title, overview, release date, runtime, genres, votes, cast, director, IMDb ID, and production information.

Requests are cached in memory for 24 hours by default. Failed requests are cached for five minutes. Search, batch, trending, and recommendation results are enriched concurrently, with a default limit of eight requests at a time. If TMDB is unavailable, the service returns the local record and the React client retains its image fallback.

The health response reports `integrations.tmdb` as `configured` or `disabled` without exposing the credential. The React client contains no TMDB secret.

The credential check command is in [local setup](../development/local_setup.md#run-the-application).

TMDB requires attribution. The client includes an approved TMDB logo and the required notice. Review the [TMDB API terms](https://www.themoviedb.org/api-terms-of-use) before public deployment; the current terms contain separate restrictions for applications associated with machine learning or artificial intelligence.

## API surface

### Authentication

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create an account and return a JWT |
| `POST` | `/auth/login` | Authenticate and return a JWT |
| `GET` | `/auth/me` | Return the current user |
| `POST` | `/auth/reset-password` | Consume a one-time reset token |

### User profile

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
| `GET` | `/movies/search?q=<query>` | Search the local catalog |
| `GET` | `/movies/trending` | Return Bayesian-ranked movies |
| `GET` | `/movies/<tmdb_id>` | Return one movie |
| `POST` | `/movies/batch` | Return multiple movies |
| `GET` | `/movies/similar/<tmdb_id>` | Return content-based matches |
| `GET` | `/movies/recommendations` | Return authenticated recommendations |
| `POST` | `/movies/preview` | Return recommendations from supplied genres and movie IDs |

### Administration

Administration is isolated from the consumer application. Administrators use a separate account table, password, token signing key, browser token, and audit identity. Normal user login never evaluates administrator privileges, user tokens cannot call administration routes, and administrator tokens cannot call user routes. The portal is entered directly at `/admin`.

Provision an administrator independently from the user system. The command prompts for the password without requiring it as a command-line argument:

```powershell
python -m flask --app run:application create-admin
```

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/admin/auth/login` | Authenticate an isolated administrator account |
| `GET` | `/admin/auth/me` | Validate the administrator session |
| `POST` | `/admin/auth/logout` | Revoke the current administrator session |
| `POST` | `/admin/auth/reset-password` | Complete administrator password setup |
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

## Recommendation behavior

Artifacts are loaded lazily on the first recommendation request. The service combines three usable paths:

1. FunkSVD scores for users mapped to MovieLens histories.
2. TF-IDF similarity for favorite-movie seeds.
3. Bayesian popularity and favorite-genre boosts for cold-start users.

Accounts without a MovieLens link and with a known liked film are ranked by the [EASE + Mult-VAE hybrid](../data_science/10_hybrid_recommender.md) instead. NeuMF is not served. The administration model inventory reports actual availability for each deployment.

## Database

Local development and the EC2 deployment use SQLite. The database stores consumer users and isolated administrator accounts separately, along with account-security state, hashed reset tokens, versioned model configuration, and administrator-owned audit events. List and dictionary fields are serialized as JSON text for SQLite and PostgreSQL portability.

Docker Compose starts PostgreSQL 15, the Flask API, and the React development server. See [local setup](../development/local_setup.md#docker) for the command.

## Verification

The current development baseline has been checked for:

- API health response
- movie search, trending, and similar-movie responses
- in-memory registration, login, and profile access
- expected `401` and `404` responses
- frontend component tests
- administrator authorization, user management, reset-token, and model-version tests
- optimized React build
- malformed-input, request-size, and authentication-boundary regression tests

See [local setup](../development/local_setup.md#test-and-build) for the test and build commands.

## Known limitations

- Backend coverage includes TMDB and administration behavior; complete recommendation-ranking coverage remains future work.
- Collaborative models cannot score application accounts or movies outside their training mappings.
- Live metadata depends on TMDB availability. The bundled snapshot and styled poster fallback provide degraded operation.
- The Create React App dependency chain is dated and reports transitive security advisories.
- Production configuration requires explicit secrets, a valid database URL, and a review of data and image licensing.
- The security review uses local test clients and dependency checks. It does not establish that the public deployment is free of vulnerabilities.

## Engineering reports

- [Frontend refactoring](../development/refactor_report.md) records removed duplicate search effects, dashboard request changes, and tests.
- [Security review](../security/security_review.md) records local abuse tests, fixes, and remaining risks.
