# Frontend Refactoring Report

## Scope

This pass reviewed the dashboard, profile editor, and public recommendation preview. It did not change the recommendation algorithm or API response format.

## Changes

### Shared movie search

Profile and preview each implemented their own debounced search request. Both copies allowed an older request to finish after a newer query and replace its results. The two implementations also handled empty queries and loading state differently.

`frontend/src/hooks/useMovieSearch.js` now owns the debounce, query trimming, loading state, result clearing, and stale-response guard. Profile uses a two-character minimum and a 300 ms delay. Preview retains its one-character minimum and 350 ms delay. Profile filters already selected IDs from the hook's results, so changing a favorite does not repeat the same network search.

Removed the duplicate search effects and request handlers from `ProfilePage.js` and `PreviewPage.js`.

### Dashboard recommendation requests

The dashboard previously called a recommendation hook with a null section for its recommended row and could make an additional trending request when the personalized list was empty. It now fetches the three displayed sections once each and passes their results to the row component. The hero reuses the already fetched trending row as its fallback.

The recommendation hook also ignores responses after unmount, preventing stale state updates during navigation.

## Verification

- Frontend test suite: 5 suites, 8 tests passed.
- Frontend production build completed successfully.
- `git diff --check` passed.
- Added a regression test that resolves an older search request after a newer one and verifies that the newer result remains visible.

## Remaining limits

In-flight search requests are ignored when stale but are not canceled at the transport layer. The profile still receives all favorite and watched movie IDs in the account response; it fetches detailed movie data only for the visible page. Server-side pagination would become useful if these lists grow well beyond hundreds of movies.
