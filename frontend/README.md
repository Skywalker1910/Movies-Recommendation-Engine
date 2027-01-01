# React Client

This package contains the React client. It calls the Flask API through Axios. Consumer JWTs are stored in browser `localStorage`; the isolated administrator portal stores its separate JWT in `sessionStorage`. See [system architecture](../documents/architecture/system_architecture.md) for the request and authentication flows.

## Main routes

| Route | Access | Purpose |
|---|---|---|
| `/` | Public | Landing page: how the recommender works, the data and models, and offline results |
| `/login` | Public | Account login |
| `/register` | Public | Registration and preference collection |
| `/preview` | Public | Recommendation preview from up to 6 genres and 5 films; `?embed=true` hides the header |
| `/reset-password` | Public | Set a new password from a reset link |
| `/admin/setup` | Public | Set an administrator password from a setup token |
| `/dashboard` | Authenticated | Recommendation sections and featured movie |
| `/movie/:id` | Authenticated | Movie metadata and similar titles |
| `/profile` | Authenticated | User settings and watch history |
| `/admin` | Administrator | Isolated account, model, and integration controls |

## Local setup

Use the [repository setup guide](../documents/development/local_setup.md) for installation, development servers, and tests. In production the API is proxied on the same origin, so the Axios base URL is empty. The development server has no proxy: set `REACT_APP_API_URL=http://localhost:5000` before `npm start`.

Signing out removes the stored token and asks the API to revoke it. The landing page reads its scores from `src/content/modelResults.json`, which `scripts/train_hybrid.py` writes.

## Scripts

| Command | Purpose |
|---|---|
| `npm start` | Start the development server |
| `npm test -- --watchAll=false` | Run the test suite once |
| `npm run build` | Create an optimized production build |

## Poster handling

Poster URLs are remote and may be missing or stale. `PosterImage` centralizes image-error handling for cards, registration search results, and movie details. A failed request is replaced with a local styled fallback rather than a broken image element.

## Current tests

The component suite covers poster fallback, TMDB attribution, the landing, preview, and dashboard pages, administrator interactions, and stale search-response handling. Broader accessibility and end-to-end browser coverage remain future work.
