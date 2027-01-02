# System Architecture

This document describes the implemented application, separate from the experimental notebook pipelines. The [model guide](../data_science/models.md) covers training and evaluation; [local setup](../development/local_setup.md) covers installation and commands.

The [GitDiagram repository map](https://gitdiagram.com/skywalker1910/movies-recommendation-engine) informed the code component grouping below. Its [Markdown export](https://gitdiagram.com/skywalker1910/movies-recommendation-engine.md) was generated from the remote repository on 2026-12-18. Connections in this document were checked against local source; the runtime and offline data diagrams also cover deployment and training boundaries.

## Boundaries and data stores

```mermaid
flowchart LR
    subgraph Offline[Offline research]
        ML[MovieLens ratings] --> Prep[Notebooks 01 to 04]
        Snap[TMDB snapshot and IMDb] --> Prep
        Prep --> Train[Notebooks 05 to 09 and scripts/train_hybrid.py]
        Train --> Files[Parquet catalog and model artifacts]
    end
    subgraph Online[Online application]
        UI[React single-page application] --> Proxy[nginx TLS and API proxy]
        Proxy --> Flask[Flask API]
        Flask --> Accounts[(SQLite users, admins, configs)]
        Flask --> Files
        Flask --> Remote[TMDB API]
    end
```

MovieLens `movieId` and TMDB `id` are separate identifiers. `links.csv` connects them. SQLite stores application accounts, preferences, watch history, isolated administrator accounts, reset-token hashes, model configuration versions, and audit events. Ratings used to train the collaborative models remain in the offline datasets; new application activity does not automatically update those artifacts.

The production Compose stack mounts `models/`, `data_science/processed/`, and `data/movielens/` (movie metadata, credits, and MovieLens links) read-only into the backend container. nginx serves the compiled React files and proxies API paths to gunicorn/Flask. Development Compose uses PostgreSQL; local and current EC2 configurations use SQLite.

## Code component map

```mermaid
flowchart TD
    subgraph Client[React client]
        Routes[App.js route app] --> Pages[Preview, dashboard, details, profile, admin]
        Routes --> UserSession[AuthContext.js user session]
        Routes --> AdminSession[AdminAuthContext.js admin session]
        Pages --> HTTP[api.js Axios clients]
        UserSession --> HTTP
        AdminSession --> HTTP
    end
    subgraph Backend[Flask API]
        Factory[App factory] --> UserRoutes[auth.py and user_routes.py]
        Factory --> MovieRoutes[movie_routes.py]
        Factory --> RecRoutes[recommendation_routes.py]
        Factory --> AdminRoutes[admin_routes.py]
        HTTP --> UserRoutes
        HTTP --> MovieRoutes
        HTTP --> RecRoutes
        HTTP --> AdminRoutes
        UserRoutes --> ORM[(models.py and SQLAlchemy)]
        AdminRoutes --> AdminService[admin_service.py]
        AdminService --> ORM
        AdminRoutes --> ML[ml_service.py]
        RecRoutes --> ML
        RecRoutes --> ORM
        MovieRoutes --> Catalog[movie_service.py]
        ML --> Hybrid[hybrid.py]
        ML --> Catalog
        Catalog --> TMDB[tmdb_client.py]
    end
```

| Component | Source | Responsibility |
|---|---|---|
| Client routes and sessions | [App](../../frontend/src/App.js), [user context](../../frontend/src/context/AuthContext.js), [admin context](../../frontend/src/context/AdminAuthContext.js) | Route selection and separate browser session state |
| API clients | [api.js](../../frontend/src/api/api.js) | Axios request methods and bearer-token attachment |
| API composition | [application factory](../../backend/app/__init__.py) | Extension initialization, blueprint registration, token revocation, health route |
| Request protection | [limits.py](../../backend/app/limits.py), [input_validation.py](../../backend/app/input_validation.py) | Rate limits and bounds on request fields |
| Consumer account paths | [auth.py](../../backend/app/auth.py), [user_routes.py](../../backend/app/user_routes.py) | Registration, login, profile, and watch history |
| Movie and recommendation paths | [movie_routes.py](../../backend/app/movie_routes.py), [recommendation_routes.py](../../backend/app/recommendation_routes.py) | Catalog HTTP endpoints and recommendation requests |
| Serving and metadata | [ml_service.py](../../backend/app/ml_service.py), [hybrid.py](../../backend/app/hybrid.py), [movie_service.py](../../backend/app/movie_service.py), [tmdb_client.py](../../backend/app/tmdb_client.py) | Candidate ranking, local catalog, and remote enrichment |
| Administration and persistence | [admin_routes.py](../../backend/app/admin_routes.py), [admin_service.py](../../backend/app/admin_service.py), [models.py](../../backend/app/models.py) | Isolated admin authorization, configuration, users, and audit data |

The [interactive map](https://gitdiagram.com/skywalker1910/movies-recommendation-engine) links its components to the remote repository. The table above links to files in this working tree.

## Offline data and training

```mermaid
flowchart LR
    Metadata[TMDB snapshot, credits, keywords, IMDb] --> Clean[Clean and join metadata]
    Clean --> Master[master_movies.parquet]
    Ratings[MovieLens ratings and links] --> Split[Timestamp split]
    Split --> Train[Train: before 2015]
    Split --> Val[Validation: 2015]
    Split --> Test[Test: 2016 onward]
    Master --> Content[TF-IDF and popularity features]
    Train --> CF[CF, SVD, FunkSVD, NeuMF]
    Train --> Hybrid[EASE and Mult-VAE: scripts/train_hybrid.py]
    Hybrid --> Saved
    Val --> NewUser[New-user evaluation of the serving hybrid]
    Test --> NewUser
    Val --> Eval[Notebook evaluation and hybrid experiments]
    CF --> Eval
    Content --> Eval
    Content --> Saved[Saved artifacts]
    CF --> Saved
    Saved --> Inference[Flask inference service]
```

Notebooks 01–04 prepare the catalog and temporal split. Notebooks 05–09 fit and compare methods. The Ridge hybrid experiment fits and evaluates on the same validation sample, so that result is in-sample. Later retraining scripts produced the local v2 NeuMF and staged v3 artifacts. `scripts/train_hybrid.py` trains the serving hybrid and evaluates it on users from the validation and test partitions who do not appear in training. The [model guide](../data_science/models.md) records their different configurations and evaluation limits.

## Recommendation inference

```mermaid
flowchart TD
    Request[Recommendation request] --> Profile[Read account preferences and watch history]
    Profile --> Section{Section}
    Section -->|trending| Popular[Catalog vote-based trending sort]
    Section -->|favorites| Seed[Favorite-film TF-IDF similarity]
    Seed -->|no usable seed| Genre[Genre discovery or trending]
    Section -->|recommended| Load[Artifacts, loaded once]
    Load -->|load fails| Popular
    Load --> Known{No MovieLens link and a known liked film?}
    Known -->|yes| New[EASE + Mult-VAE + recency over all films]
    New --> Prefs[Genre boost, language filter, skip known films]
    Prefs --> Enrich
    Known -->|no| Pool[Build candidate pool]
    Pool --> Filters[Exclude watched; apply language preference when possible]
    Filters --> Score[Normalize popularity, content and genre signals]
    Score --> Map{Mapped MovieLens user?}
    Map -->|yes| CF[Add FunkSVD scores]
    Map -->|no| Blend[Availability-based weighted score]
    CF --> Blend
    Blend --> Top[Rank top N and attach score components]
    Top --> Enrich[Movie service and TMDB enrichment]
    Popular --> Enrich
    Genre --> Enrich
    Seed --> Enrich
    Enrich --> UI[JSON movie cards and featured film]
```

`backend/app/ml_service.py` loads the TF-IDF matrix (built from Wikidata facts) and its film IDs, MovieLens links, processed catalog, and the [hybrid model](../data_science/10_hybrid_recommender.md). The user-item matrix, ID maps and FunkSVD are loaded only when an account linked to a MovieLens user asks. Missing files are fetched from the Hugging Face model repository when the models directory is writable. Gunicorn warms the models up in the background after a start, so `/health` answers at once and reports `loading`, `hybrid` or `fallback`. A failed required load returns the catalog trending path. PyTorch is used to train models, not to serve them. The administration inventory reports current artifact availability; it does not retrain a model.

If the hybrid has nothing to return, or does not apply, candidates are pooled and blended. The default candidate pool size is 400. The pool aims for 35% Bayesian-ranked titles, 40% preferred-genre titles, and 25% mid-tier exploration; duplicate removal and missing sources can change those proportions. Watched movies are excluded unless the user opted to include them. Preferred language filtering keeps the original pool if it would otherwise become empty. Scores are min-max normalized per candidate pool. The active administrator configuration supplies the popularity and FunkSVD weights for linked accounts and the genre boost for the hybrid; content and genre weights in the blend change according to which signals are available. The hybrid's blend weights come from its model file. The application also records `recommendationScore`, component scores, and a short reason on the returned movies.

The dashboard requests `recommended`, `favorites`, and `trending` once each. Its rotating hero selects up to seven recommended titles with artwork, then uses a trending title as a fallback. The hero is a presentation choice over the recommendation response, not a separate trained model.

**Research versus serving:** user-based CF, item-based CF, TruncatedSVD, NMF, and the Ridge meta-learner are notebook comparisons, not live scorers. The notebook's switching hybrid and weighted blend are also not reproduced exactly in the Flask service. See [hybrid model](../data_science/09_hybrid_model.md).

## Consumer authentication and profile

```mermaid
sequenceDiagram
    participant Browser as React client
    participant API as Flask /auth
    participant DB as SQLite
    Browser->>API: POST /auth/register or /auth/login
    API->>API: Validate input and check bcrypt password
    API->>DB: Read or create consumer user
    DB-->>API: User and account state
    API-->>Browser: User JSON and signed user JWT
    Browser->>Browser: Save JWT in localStorage
    Browser->>API: GET /auth/me with Bearer JWT
    API->>DB: Validate token, account state and revocation time
    DB-->>API: Current user
    API-->>Browser: Profile JSON
    Browser->>API: POST /auth/logout with Bearer JWT
    API->>DB: Record the revocation time
    Browser->>Browser: Remove JWT from localStorage
```

`AuthContext` validates a stored token on page load. Axios attaches it to consumer requests. Flask-JWT-Extended verifies the signature and expiry, while the application checks account activity, required password reset, and token revocation state. Signing out, changing the password, and an administrator-issued reset all revoke the account's earlier tokens. `ProtectedRoute` guards client navigation, but the API performs the actual authorization. Profiles store favorite TMDB IDs, genres, languages, watch history, and display preferences. Search is debounced; the profile fetches detailed movie cards for the visible page rather than all cards at once.

An administrator can issue a single-use user password-reset link. The database stores its SHA-256 token digest, expiry, and use state. Consuming it changes the bcrypt password hash and revokes earlier user sessions. A user can also change a password while authenticated.

## Isolated administration

```mermaid
sequenceDiagram
    participant Admin as /admin React portal
    participant API as Flask /admin
    participant DB as SQLite
    Admin->>API: POST /admin/auth/login
    API->>DB: Check AdminAccount password and state
    API-->>Admin: Separately signed admin JWT
    Admin->>Admin: Save token in sessionStorage
    Admin->>API: Admin request with Bearer token
    API->>API: Verify admin key, token type and expiry
    API->>DB: Check admin state and revocation time
    DB-->>API: Authorized data or model configuration
    API-->>Admin: Result; audit state-changing actions
```

The administrator account table, JWT signing key, browser token store, and authorization decorator are separate from consumer authentication. A consumer JWT cannot call administrator routes, and an admin token cannot call consumer routes. The portal supports user search and updates, password reset links, model artifact inventory and verification, versioned serving configuration, TMDB health/cache controls, and an audit log. `/admin/system/health` reports API, database, TMDB, and model state. Only the explicit TMDB check makes a live health request.

## Movie catalog and metadata

```mermaid
flowchart LR
    Route[Search, details, batch or recommendations] --> Catalog[MovieService local catalog]
    Catalog --> Local[Snapshot metadata and credits]
    Catalog --> TMDB[TMDBClient fixed API origin]
    TMDB --> Cache[Bounded in-memory success and failure cache]
    Cache --> Merge[Merge current details and artwork]
    Local --> Merge
    Merge --> JSON[Movie JSON with poster and backdrop URLs]
    JSON --> Browser[React image component with fallback]
```

`MovieService` loads the historical movie metadata and credits once, during warm-up or on first use. `TMDBClient` requests current details for known IDs using a backend-only credential. Successful results are cached for 24 hours by default; failed lookups for five minutes; the cache is bounded by entry count. Batch enrichment uses a bounded worker pool. A TMDB failure leaves the local record available, and the client can render a poster fallback. Live metadata is for presentation: it does not add a movie to the trained collaborative item maps or retrain any model. `/movies/trending` sorts the local catalog using `vote_average × vote_count^0.4` after a minimum vote filter; this is distinct from the notebook's Bayesian score.

## Deployment and operations

```mermaid
flowchart LR
    Commit[Push to main] --> CI[GitHub Actions: tests, image builds, container start checks]
    CI -->|pass| Deploy[SSH deployment to EC2]
    Deploy --> Pull[Update main and fetch checksummed models]
    Pull --> Compose[Production Docker Compose]
    Compose --> Nginx[nginx static client and TLS]
    Compose --> Gunicorn[gunicorn Flask API]
    Gunicorn --> Volume[(Persistent SQLite volume)]
    Gunicorn --> Mounts[Read-only model and data mounts]
```

Production uses `FLASK_ENV=production` and requires three distinct signing keys, each at least 32 characters and different from the development placeholders. Set `SECRET_KEY`, `JWT_SECRET_KEY`, and `ADMIN_JWT_SECRET_KEY` before deploying a revision with that validation. Flask limits request bodies to 64 KiB; profile and public preview inputs have additional bounds. Keep `.env` files outside version control. nginx sends HSTS, a Content-Security-Policy and framing headers (`frontend/security-headers.conf`). For variable names and API routes, see the [application configuration reference](application_reference.md).

### Operations

| Task | How |
|---|---|
| Deploy | Merge to `main`. The deploy workflow starts only after CI succeeds for that push, fast-forwards the server's `main` checkout, runs `deploy/backup-db.sh` and `deploy/fetch-models.sh`, rebuilds the Compose stack, and prunes old images. A failed backup or model check stops the deploy with the old release still running. It uses the `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`, and `HF_TOKEN` repository secrets; the last is a read-only Hugging Face token, needed only when a model file has to be downloaded. |
| Set up a new server | `HF_TOKEN=<token> bash deploy/setup-ec2.sh`, then copy the data directories, create `backend/.env.production` from the example file, start the Compose stack, and obtain the certificate (below). |
| Process | One gunicorn worker with four threads. The container healthcheck calls `/health`. |
| Models | One release of a private Hugging Face repository: `backend/models.revision` names the commit and `backend/models.sha256` the checksum of every served file. `/health` reports the start of the loaded hybrid file's checksum as `model`. The application downloads missing files from the same release when the directory is writable; the production mount is read-only. |
| Database backup | Every deploy runs `bash deploy/backup-db.sh`, which copies the database to `~/db-backups` and keeps 14 copies; `--install` adds a nightly timer. The copies stay on the same server. |
| Certificate | `sudo bash deploy/renew-cert.sh` obtains or renews the certificate and installs a renewal timer. The site pauses briefly while it runs, and the frontend container does not serve without a certificate. |
| Monitoring | The `Uptime and certificate` workflow runs every six hours and fails if the health check fails, the recommender is in `fallback`, or the certificate expires within 14 days. |

The system is sized for a small audience. Model artifacts are cached per gunicorn process, and TMDB cache entries and rate-limit counters are also process-local. SQLite and a single EC2 instance are reasonable for the present scope but do not provide distributed inference or cache coordination. The [security review](../security/security_review.md) records tested controls and remaining risks.
