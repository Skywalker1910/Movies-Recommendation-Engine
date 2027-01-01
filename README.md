# Movie Recommendation Engine

<img src="frontend/public/mre-logo.png" alt="Movie Recommendation Engine logo" width="72" height="72">

A graduate-level study of movie recommendation methods with a Flask API, React application, and small AWS EC2 deployment. The project began in **CPSC 8740: AI Receptive Software Engineering** in Fall 2024 and extends the [original course repository](https://github.com/Skywalker1910/Movies-Recommendation-Engine) with reproducible notebooks and a usable web application.

**[Live application](https://movies.adityamore.dev)** · **[Documentation](documents/README.md)** · **[Local setup](documents/development/local_setup.md)**

## Purpose

The research compares content retrieval, memory-based collaborative filtering, matrix factorization, neural recommenders, and hybrid ranking. The application serves a hybrid of EASE, a Mult-VAE neural network, and recent popularity, which works from the films a new user says they like. Accounts linked to a MovieLens user add FunkSVD to content, genre, and popularity signals instead; synthetic demo accounts do not retrain models.

## System at a glance

```mermaid
flowchart LR
    Sources[MovieLens, TMDB snapshot, IMDb] --> Notebooks[Research notebooks]
    Notebooks --> Artifacts[Catalog and model artifacts]
    Viewer[Movie viewer] --> Client[React routes and separate user/admin sessions]
    Client --> Axios[Axios API clients]
    Axios --> Proxy[nginx and TLS]
    Proxy --> Auth[Flask account routes]
    Proxy --> Movies[Flask movie routes]
    Proxy --> Recs[Flask recommendation routes]
    Proxy --> Admin[Flask admin routes]
    Auth --> DB[(SQLite account and admin state)]
    Admin --> DB
    Movies --> Catalog[Catalog and TMDB enrichment]
    Recs --> ML[Hybrid ML service]
    ML --> Artifacts
    ML --> Catalog
    Admin --> ML
    Catalog --> TMDB[TMDB API]
```

The notebooks produce offline model artifacts. The API loads them when recommendations are first requested, combines available signals, and enriches returned movies through TMDB. [System architecture](documents/architecture/system_architecture.md) explains the inference, authentication, catalog, and deployment subsystems. The [interactive GitDiagram map](https://gitdiagram.com/skywalker1910/movies-recommendation-engine) provides a source-linked view of the repository modules.

## Models and evidence

| Method | Role in this project | Selected result |
|---|---|---|
| TF-IDF and cosine similarity | Similar films and favorite-film cold start | Precision@10 **0.6990** using genre overlap as a proxy |
| User- and item-based CF | Offline memory-based baselines | RMSE **0.9653** and **0.9647** |
| User-mean TruncatedSVD | Offline latent-factor baseline | RMSE **0.9582**; NDCG@10 **0.1123** |
| FunkSVD | Rating predictor used for mapped MovieLens users | RMSE **0.7600** |
| NeuMF | Neural collaborative filtering study, not served | Local v2 RMSE **0.8543**; notebook v1 **1.0725** |
| EASE + Mult-VAE + recency | Served to new users | NDCG@10 **0.373** for users giving 5 liked films (popular since 2014: 0.325); [details](documents/data_science/10_hybrid_recommender.md) |

These are **not one common benchmark**. Content precision uses genre overlap; rating experiments sample users with substantial histories, with later retraining scripts using their own sampled evaluation sets; the notebook hybrid uses a separate 5,000-pair validation sample. The Ridge meta-learner was evaluated on its training sample and is **not** served. See the [model guide](documents/data_science/models.md) for data splits, formulas, model versions, settings, evaluation protocols, and links to each experiment.

## Application highlights

- Onboarding records favorite genres and films to support new accounts.
- The dashboard shows personalized picks, favorites-based discovery, trending titles, and a rotating featured film.
- Signed-in users can like, rate, or reject films, and their recommendations follow.
- New accounts choose 5 to 20 favorite films and the film languages they want, or any language.
- A taste card describes each user's viewing in plain counts, with badges for series, studios, and habits. Quick rounds of five questions ask about more films, at most about once a day and with an opt-out. [Details](documents/architecture/taste_profile.md).
- Profiles manage preferences and watched films; large lists display in pages.
- Movie details and posters use cached TMDB enrichment with local metadata fallbacks.
- An isolated `/admin` portal provides account controls, model inventory, configuration versions, TMDB checks, and audit records.

## Technology

| Area | Tools |
|---|---|
| Research | Python, pandas, SciPy, scikit-learn, PyTorch, Jupyter |
| API and persistence | Flask, SQLAlchemy, Flask-JWT-Extended, Flask-Bcrypt, SQLite; PostgreSQL in development Docker Compose |
| Client | React 18, React Router 6, Axios |
| Delivery | Docker, nginx, gunicorn, GitHub Actions, AWS EC2 |
| External metadata | TMDB API; credentials stay on the backend |

## Repository map

| Path | Contents |
|---|---|
| `data_science/notebooks/` | Nine data analysis, preprocessing, modeling, and evaluation notebooks |
| `data_science/processed/`, `models/` | Processed data and serialized model artifacts |
| `backend/` | REST API, recommendation service, accounts, admin controls, and tests |
| `frontend/` | React client and production nginx configuration |
| `documents/` | Model methods, architecture, local setup, and engineering reports |
| `.github/workflows/` | Test, build, and deployment workflows |

## Documentation

- [Documentation index](documents/README.md)
- [Model guide and evaluation protocols](documents/data_science/models.md)
- [Detailed system architecture](documents/architecture/system_architecture.md)
- [Local development and verification](documents/development/local_setup.md)
- [Security review](documents/security/security_review.md) and [refactoring report](documents/development/refactor_report.md)

This is a research application for a small audience. The trained collaborative models only cover MovieLens users and movies represented in their artifacts. The catalog is based on a historical snapshot; live TMDB calls enrich existing results rather than continuously retraining the models.

## License

This project is for educational and portfolio purposes.
