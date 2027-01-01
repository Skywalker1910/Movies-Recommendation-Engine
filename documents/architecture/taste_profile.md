# Taste Profile, Badges, and Quick Rounds

This note describes the features that collect what users think of films and show it back to them: onboarding choices, likes and ratings, the taste card, badges, and quick rounds (short in-app surveys). It covers the rules, the stored data, and where to change things.

## Goals

- Give the recommender more and better signal than a handful of favorites.
- Make giving that signal pleasant, and never require it.
- Show every user what was derived from their films and how.

The catalog contains films only and ends in 2017. There are no TV features, and "complete a series" always means the films in the catalog. The profile page says so.

## Signals

| The user does | Meaning | Effect on recommendations |
|---|---|---|
| Chooses a favorite, likes a film, rates it 4 or 5 | Positive | Seeds the hybrid and the favorites section |
| Rates it 3, or marks it as watched | Seen, no opinion | Left out of recommendations |
| Rates it 1 or 2, or says "not interested" | Rejected | Never a seed, never recommended |

- Rating a film also marks it as watched. Removing it from the watched list removes the rating.
- The latest statement wins: a like replaces a rating of 1 or 2, and such a rating removes a like.
- Accounts linked to a MovieLens user are still ranked mainly by their MovieLens history. Their likes and rejections apply on top of it.
- Choosing between two films in a quick round is stored but not used for ranking yet.

## Onboarding

A new account chooses 5 to 20 favorite films. The server enforces this as well (`MIN_FAVORITES` and `MAX_FAVORITES` in `backend/app/taste.py`, mirrored in `frontend/src/content/favourites.js`). Accounts created before these limits keep what they have: they may replace films or move toward the limits, but not further away.

New accounts also choose film languages. English is preselected, and "Any language" stores an empty list, which every ranking path treats as no filter. Stored choices of existing accounts are not changed. A request without `preferredLanguages` still gets `["en"]`.

The anonymous preview is unchanged: at most 6 genres and 5 films.

## Taste card

`card()` in `backend/app/taste.py` computes the card from catalog fields of the user's films. It uses no model and infers nothing about the person. The same films always give the same card, and each line names the count behind it.

- **Films and hours watched** count films that were marked as watched, rated, or chosen as favorites, once each. Hours come from catalog running times; films without one add no time and are mentioned.
- **Style** is an adjective and a noun. The noun comes from the genre that stands out most against the catalog, because the most common genre would be Drama for almost everyone. The adjective comes from the habit that goes furthest past its threshold.
- **Attributes** are range, series loyalty, throwback, world cinema, deep cuts, stamina, and, from five ratings on, generosity.

With fewer than five films the card says how many are missing.

## Badges

`backend/app/achievements.py` defines the badges. Progress is calculated when it is needed; only the moment a badge was earned is stored. An earned badge is kept even if the catalog gains films later.

| Kind | Badges |
|---|---|
| Films watched | 5, 25, 100, 250 |
| Hours watched | 24, 100 |
| Variety | 3 films in each of 6 or 14 genres, 6 decades, 4 original languages |
| Character | 5 films of two and a half hours or more, 5 films with fewer than 200 votes, 5 films by one director |
| Taking part | 10 and 50 ratings, 3 and 15 finished rounds |
| Studio sets | Marvel Studios (15 films), DC (21), Pixar (18), Studio Ghibli (21) |
| Series | Any TMDB collection with at least three eligible catalog films, shown once the user has seen one of them |

`backend/app/franchises.py` builds the sets from the `belongs_to_collection` and `production_companies` fields. Short films, unreleased films, and films with fewer than 50 votes are left out, so that a set can realistically be completed. The DC set is the DC company credit plus the Batman and Superman collections, without *RED*, *RED 2*, and *The Lego Movie*, which carry the credit but are not what people expect there.

The badge images are original inline SVG drawings in `frontend/src/components/BadgeArt.js`. They show ideas such as a skyline or a comic page, not studio logos or characters. Each ring has one segment per film or step.

## Quick rounds

A round has five questions. For a film the user answers seen (and may rate it), not seen, not interested, or skip. For a pair they choose one, a tie, or skip.

| Style | Asks about | Weight |
|---|---|---:|
| `franchise` | More films from a series or studio the user has started | 5 |
| `genre` | One of the user's genres | 3 |
| `person` | A director or actor who keeps turning up | 3 |
| `versus` | Which of two seen films they preferred | 3 |
| `decade` | One of the user's decades | 2 |
| `picks` | The recommender's top films | 2 |
| `classics` | Very well-known films, whatever the recommender thinks | 1 |

`classics` exists because the other styles only ask about films the recommender already favors. The same style does not come twice in a row when another one fits. If a themed round has too few films, top recommendations fill it and the card marks them as a wildcard.

**Adding a style** takes one function in `backend/app/surveys.py` that receives a `Context` and returns a `Round` or `None`, with the `@style(name, weight)` decorator. The scheduler, API, client, and storage do not change.

### When a round is offered

- On the dashboard or a film page, 25 to 75 seconds after the app is opened, and not in the first two minutes of a new account.
- At most once per 20 to 44 hours, chosen at random. Refusing extends this to 3, then 7, then 14 days; answering anything resets it.
- Never after the user turned it off, on the card itself or in the profile.
- On request from the profile, at most 10 a day. This also works when automatic rounds are off.

The card sits in a corner, takes no focus, and does not cover the page. Any failure to get a round is silent. Buttons are inactive for a third of a second between steps, so that a double click on "Seen it" cannot become a low rating.

## Stored data

All of this is in seven new tables. No existing table changes, because `db.create_all()` adds missing tables but never columns. Each table is filled only for signed-in users.

| Table | Contents | Kept |
|---|---|---|
| `movie_feedback` | Current like, rating, or "not interested" per film | Up to 3,000 per user |
| `interaction_events` | Each change and each film opened from a list, with surface, position, and time | Newest 5,000 per user |
| `recommendation_impressions` | Each list sent to the user: section, ranker, film IDs in order, time | Newest 300 per user |
| `surveys`, `survey_items` | Rounds offered, and per question the film, its source and score, response, and times | Until erased |
| `survey_settings` | Opt-out and next due time | Until the account is deleted |
| `badge_awards` | Badge and time earned | Until erased |

An impression means the list was sent, not that every film in it was on screen. Impressions and opened films together allow click-through by position and ranker to be measured later; nothing does so yet.

The profile page lists this in plain words. `DELETE /user/taste` erases everything except favorites, watched films, and the round setting. Deleting a user removes all rows in these tables: a listener on the `User` model does it, because SQLite does not enforce foreign keys here and can reuse the ID of a deleted account.

## API

All routes need a user JWT and act only on that user's rows.

| Method | Route | Purpose | Limit |
|---|---|---|---|
| `GET` | `/user/feedback/<tmdb_id>` | What the user said about a film | General |
| `PUT` | `/user/feedback/<tmdb_id>` | One of `liked`, `rating` (1 to 5 or null), `notInterested` | 60 a minute |
| `POST` | `/user/events` | A film was opened from a list | 60 a minute |
| `GET` | `/user/taste` | Card, badges, and round setting | 60 a minute |
| `DELETE` | `/user/taste` | Erase the data above | 10 an hour |
| `PUT` | `/user/surveys/settings` | Turn automatic rounds on or off | 30 a minute |
| `POST` | `/user/surveys/next` | Get a round if one is due or requested | 10 a minute, 60 an hour |
| `POST` | `/user/surveys/<id>/start`, `/answers`, `/dismiss` | Work through a round | 60 a minute |
| `DELETE` | `/admin/users/<id>` | Delete an account and all its data (administrator JWT) | General |

They share the `/user/` and `/admin/` prefixes, so the nginx configuration is unchanged. The Content-Security-Policy is unchanged too: badges are inline SVG elements, and posters come from TMDB as before.

## Sessions after a password change

`PUT /user/password` revokes every earlier token and returns a fresh one, so the device that changed the password stays signed in. A revoked token is now answered with HTTP 401 instead of 403. The client then removes it and shows the sign-in page with a short explanation.
