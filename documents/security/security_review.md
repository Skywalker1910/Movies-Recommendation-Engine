# Security review

## Scope and method

This review covered the Flask backend authentication, separate administrator authentication, user profile and recommendation endpoints, TMDB request path, configuration, and dependency declarations. Testing used the local Flask test client and local application source only. No production system, AWS resource, or external service was probed. The checks included malformed JSON and type confusion, oversized inputs, authentication boundaries, signing key configuration, source searches for dangerous execution and request patterns, and Python source compilation.

## Findings and changes

The findings below are from the original review and are fixed.

| Severity | Finding and local reproduction | Resolution |
| --- | --- | --- |
| High | Production inherited predictable development signing keys when environment variables were absent. An attacker who knew a deployed fallback JWT key could forge a user token; the distinct administrator key had the same configuration weakness. | Production startup now fails unless `SECRET_KEY`, `JWT_SECRET_KEY`, and `ADMIN_JWT_SECRET_KEY` are distinct strings of at least 32 characters and do not use known development prefixes. This checks configuration shape and known defaults; it cannot prove randomness. Generate and store cryptographically random values in deployment secrets. |
| Medium | JSON arrays or unexpected field types on login, password reset, administrator login/reset, profile update, movie batch, and preview could raise unhandled exceptions or enter invalid values into user state. Examples: `POST /admin/auth/login` with `["bad"]`, `POST /movies/batch` with `{"ids":"550"}`, and `PUT /user/profile` with `{"firstName":"Changed","favoriteMovies":[{"id":550}]}`. | Routes now require object bodies, typed strings and lists, positive integer movie IDs, and bounded values. Invalid profile updates roll back completely and return HTTP 400. |
| Medium | A client could send very large JSON bodies to authentication and profile endpoints, and repeatedly append watched movies without a server limit. | Flask request bodies are capped at 64 KiB, returning HTTP 413 when exceeded. Registration and profile fields have bounded lengths and lists. Watched history is capped at 1,000 IDs; favorites at 500 IDs. |
| Low | An authenticated user token might be mistakenly accepted as an administrator token after future changes. | A regression test confirms a user token and an unauthenticated request both receive HTTP 401 on `/admin/summary`. The two token stores and signing keys remain separate. |
| High | The direct Axios dependency was pinned to the outdated 0.24 release line, and `npm audit` reported high severity advisories for it. | Updated the direct dependency and lockfile to Axios 1.22.0 (since raised to 1.23.0). A repeat audit no longer reported an Axios finding; frontend tests and production build passed. |

The TMDB client uses a fixed TMDB API origin and configured API credentials; no user supplied URL is passed to the HTTP client. The source search found no shell execution or dynamic template rendering in the reviewed backend paths. The backend does load pickled model files, which are trusted deployment inputs. Existing `ast.literal_eval` usage parses catalog fields and does not execute Python code.

## Validation limits

- User and administrator passwords are bounded at 128 characters on creation, login, change, and reset. Registration requires at least 8 characters; administrator setup requires at least 12.
- User names have a 100 character limit; registration email has a 255 character limit. Genre lists have at most 50 entries, preferred languages at most 30, and preview input at most 6 genres and 5 movie IDs.
- Recommendation response size is limited to 50 items for authenticated requests and 30 for public similar/preview requests. Movie batch accepts at most 100 IDs.
- The 64 KiB limit applies to every Flask request body, including administration requests. Deployments with another request size policy should keep the proxy and application limits aligned.

## Verification

- `python -m unittest tests.test_security_validation -q` from `backend`: 7 tests passed. These cover malformed public and administrator requests, atomic profile updates, the user/admin authentication boundary, watched history limit, oversized body rejection, and production signing key checks.
- `python -m unittest tests.test_tmdb_client tests.test_security_validation tests.test_admin -q`: 18 tests passed across the available standard-library test modules.
- All 16 backend Python sources compiled in memory. A source search covered dynamic execution, shell calls, deserialization, outbound HTTP calls, and SQL execution sites.
- Installed `pytest` in the repository's shared `.venv` and ran `python -m pytest tests/ -q` from `backend`: 22 tests passed. The run emitted dependency deprecation and short development-key warnings, plus a cache-write warning; no test assertions failed.
- After the Axios update, the frontend test suite passed 8 tests and the optimized production build completed.
- `npm audit --omit=dev` reported 102 findings in the remaining installed dependency tree (7 low, 54 moderate, 36 high, 5 critical). Many trace through the older Create React App toolchain; the audit count does not establish that every finding is reachable in the served static bundle. Migrating that toolchain requires a separate dependency and build review.
- `pip-audit` and `bandit` are not installed in the shared virtual environment, so no Python package advisory scan or automated static analyzer result is claimed.

## Controls added since the review

- Rate limits per client address on every route except `/health`, tighter limits for sign-in, sign-up, password reset and change, search, and preview, a per-account limit on failed sign-ins, and bounded list sizes.
- Signing out revokes the account's tokens on the server.
- nginx sends HSTS, a Content-Security-Policy, `nosniff`, a referrer policy, and framing headers (framing is allowed only for `/preview`). CI checks the headers.
- `.dockerignore` files keep environment files and databases out of the images.
- Python versions are pinned in `backend/constraints.txt`.
- The application downloads pickled model files from one pinned revision. The hybrid model holds plain arrays, is loaded with pickle disabled, and is checked against a checksum at deploy.
- Deployment starts only after CI succeeds on `main`, and the SSH action is pinned to a commit.
- Scripts back up the database and renew the certificate; a scheduled workflow checks the site and the certificate's expiry.

## Residual risks and follow-up

Rate-limit counters are held in memory, which is correct only while there is one gunicorn worker process; use a shared store such as Redis before adding workers or servers. Sign-in and sign-up still have known trade-offs around account privacy and availability. Application-level limits do not stop a large distributed flood, which needs a CDN or firewall in front of the server.

The npm audit counts above date from the review and have not been re-run here. The remaining findings need triage by whether each package runs in the browser, in the build stage, or only in the development server. The production frontend image serves compiled static files through nginx. Do not apply a broad automatic dependency fix without testing the build and application behavior.

The project uses SQLite by default, including in production when no `DATABASE_URL` is supplied. Keep the database file outside public paths and restrict filesystem access. Backups made by `deploy/backup-db.sh` stay on the same server. Model files remain trusted inputs, so control who can publish them. The configured signing key checks cannot assess entropy; supply generated secrets through the deployment secret mechanism. Finally, this review did not include a live deployment penetration test, a Python dependency advisory lookup, or a third party TMDB service test.
