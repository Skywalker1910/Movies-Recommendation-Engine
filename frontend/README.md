# React Client

This package contains the React client. It calls the Flask API through Axios. Consumer JWTs are stored in browser `localStorage`; the isolated administrator portal stores its separate JWT in `sessionStorage`. See [system architecture](../documents/architecture/system_architecture.md) for the request and authentication flows.

## Main routes

| Route | Access | Purpose |
|---|---|---|
| `/` | Public | Project landing page |
| `/login` | Public | Account login |
| `/register` | Public | Registration and preference collection |
| `/preview` | Public | Recommendation preview from selected films and genres |
| `/dashboard` | Authenticated | Recommendation sections and featured movie |
| `/movie/:id` | Authenticated | Movie metadata and similar titles |
| `/profile` | Authenticated | User settings and watch history |
| `/admin` | Administrator | Isolated account, model, and integration controls |

## Local setup

Use the [repository setup guide](../documents/development/local_setup.md) for installation, development servers, and tests. In production the API is proxied on the same origin; `REACT_APP_API_URL` can override the Axios base URL for another deployment.

## Scripts

| Command | Purpose |
|---|---|
| `npm start` | Start the development server |
| `npm test -- --watchAll=false` | Run the test suite once |
| `npm run build` | Create an optimized production build |

## Poster handling

Poster URLs are remote and may be missing or stale. `PosterImage` centralizes image-error handling for cards, registration search results, and movie details. A failed request is replaced with a local styled fallback rather than a broken image element.

## Current tests

The component suite covers poster fallback, the landing and dashboard pages, administrator interactions, and stale search-response handling. Broader accessibility and end-to-end browser coverage remain future work.
