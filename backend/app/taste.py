"""What we know about a user's taste, and the card drawn from it.

    favourites, likes, 4-5 stars      -> positive: they feed the recommender
    3 stars, watched without a rating -> seen, no opinion
    1-2 stars, "not interested"       -> rejected: never a seed, never recommended

`watched_movies` on the user stays the list of watched films. Rating a film adds
it there, and removing it from there removes the rating.

The card is arithmetic over catalog fields of the user's films, so every line on
it can say which count produced it. Nothing about the person is guessed.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta
from functools import cached_property

from sqlalchemy.exc import IntegrityError

from . import ml_service
from .extensions import db
from .models import (
    InteractionEvent, MovieFeedback, RecommendationImpression, User, utc_now,
)
from .movie_service import movie_service

MIN_FAVORITES, MAX_FAVORITES = 5, 20
MAX_WATCHED = 1000
MAX_FEEDBACK = 3000
KEEP_EVENTS = 5000
KEEP_IMPRESSIONS = 300
SAME_LIST_MINUTES = 30

# Where in the app something happened. Fixed, so the log stays easy to read.
SURFACES = ("recommended", "favorites", "trending", "hero", "similar", "details", "survey", "badge")

# The genres offered at sign-up. The catalog also has "Foreign" and "TV Movie",
# which say nothing about taste.
GENRES = (
    "Action", "Adventure", "Animation", "Comedy", "Crime", "Documentary", "Drama",
    "Family", "Fantasy", "History", "Horror", "Music", "Mystery", "Romance",
    "Science Fiction", "Thriller", "War", "Western",
)


# ── Favourites ────────────────────────────────────────────────────────────────

def check_favorites(new: list, current: list | None = None) -> None:
    """Enforce 5 to 20 favourites without locking out older accounts.

    Accounts from before these limits may hold fewer or more. They can keep what
    they have or move towards the limits, just not further away from them.
    """
    minimum = MIN_FAVORITES if current is None else min(MIN_FAVORITES, len(current))
    maximum = MAX_FAVORITES if current is None else max(MAX_FAVORITES, len(current))
    if len(new) < minimum:
        raise ValueError(f"Choose at least {minimum} favorite films")
    if len(new) > maximum:
        raise ValueError(f"Choose at most {maximum} favorite films")
    unknown = movie_service.unknown_ids(set(new) - set(current or []))
    if unknown:
        raise ValueError("A favorite film is not in the catalog")


# ── Signals for the recommender ───────────────────────────────────────────────

def feedback_rows(user: User) -> list:
    return (
        MovieFeedback.query.filter_by(user_id=user.id)
        .order_by(MovieFeedback.updated_at.desc()).all()
    )


def signals(user: User, rows: list | None = None):
    """Return (liked, rejected) film IDs; favourites lead, then the newest likes."""
    rows = feedback_rows(user) if rows is None else rows
    rejected = {row.tmdb_id for row in rows if row.rejected}
    liked = [film for film in user.favorite_movies if film not in rejected]
    known = set(liked)
    liked += [row.tmdb_id for row in rows if row.positive and row.tmdb_id not in known]
    return liked, rejected


def recommend_for(user: User, n: int, section: str = "recommended") -> list:
    liked, rejected = signals(user)
    watched = [] if user.include_watched else user.watched_movies
    return ml_service.get_recommendations(
        favorite_movie_tmdb_ids=liked,
        favorite_genres=user.favorite_genres,
        watched_tmdb_ids=[*watched, *rejected],
        movielens_user_id=user.movielens_user_id,
        preferred_languages=user.preferred_languages,
        n=n,
        section=section,
    )


# ── Changing what a user thinks of a film ─────────────────────────────────────

def _feedback(user: User, tmdb_id: int) -> MovieFeedback:
    row = db.session.get(MovieFeedback, (user.id, tmdb_id))
    if row is None:
        if MovieFeedback.query.filter_by(user_id=user.id).count() >= MAX_FEEDBACK:
            raise ValueError("Feedback limit reached")
        row = MovieFeedback(user_id=user.id, tmdb_id=tmdb_id, liked=False, not_interested=False)
        db.session.add(row)
    return row


def _drop_if_empty(row: MovieFeedback) -> None:
    if row.liked or row.not_interested or row.rating is not None:
        return
    if row in db.session.new:
        db.session.expunge(row)
    else:
        db.session.delete(row)


def log(user: User, tmdb_id: int, action: str, value=None, surface=None, position=None) -> None:
    db.session.add(InteractionEvent(
        user_id=user.id, tmdb_id=tmdb_id, action=action, value=value,
        surface=surface, position=position,
    ))
    _keep_newest(InteractionEvent, user.id, KEEP_EVENTS)


def _keep_newest(model, user_id: int, keep: int) -> None:
    """Bound a per-user log: delete everything older than the newest `keep` rows."""
    last = (
        db.session.query(model.id).filter_by(user_id=user_id)
        .order_by(model.id.desc()).offset(keep - 1).limit(1).scalar()
    )
    if last is not None:
        model.query.filter(model.user_id == user_id, model.id < last).delete()


def set_watched(user: User, tmdb_id: int, watched: bool, **where) -> None:
    films = user.watched_movies
    if watched == (tmdb_id in films):
        return
    if watched:
        if len(films) >= MAX_WATCHED:
            raise ValueError("Watched movie limit reached")
        user.watched_movies = [*films, tmdb_id]
    else:
        user.watched_movies = [film for film in films if film != tmdb_id]
        row = db.session.get(MovieFeedback, (user.id, tmdb_id))
        if row is not None and row.rating is not None:
            row.rating = None
            _drop_if_empty(row)
    log(user, tmdb_id, "watched" if watched else "unwatched", **where)


def set_liked(user: User, tmdb_id: int, liked: bool, **where) -> None:
    row = _feedback(user, tmdb_id)
    changed = row.liked != liked
    if liked:
        # The latest word counts: a like replaces an earlier low rating.
        row.not_interested = False
        if row.rating is not None and row.rating <= 2:
            row.rating = None
    row.liked = liked
    _drop_if_empty(row)
    if changed:
        log(user, tmdb_id, "liked" if liked else "unliked", **where)


def set_rating(user: User, tmdb_id: int, rating: int | None, **where) -> None:
    if rating is not None:
        set_watched(user, tmdb_id, True, **where)
    row = _feedback(user, tmdb_id)
    changed = row.rating != rating
    row.rating = rating
    if rating is not None:
        row.not_interested = False
        if rating <= 2:
            row.liked = False
    _drop_if_empty(row)
    if changed:
        log(user, tmdb_id, "rated" if rating else "unrated", value=rating, **where)


def set_not_interested(user: User, tmdb_id: int, value: bool, **where) -> None:
    row = _feedback(user, tmdb_id)
    changed = row.not_interested != value
    row.not_interested = value
    if value:
        row.liked = False
    _drop_if_empty(row)
    if changed:
        log(user, tmdb_id, "not_interested" if value else "interested", **where)


# ── What was shown ────────────────────────────────────────────────────────────

def _ranker(films: list) -> str:
    parts = films[0].get("scoreComponents") or {}
    if "ease" in parts:
        return "hybrid"
    if parts.get("funkSvd") is not None:
        return "linked"
    if "contentSimilarity" in parts:
        return "similarity"
    if "genreOverlap" in parts:
        return "genre"
    return "blend" if parts else "popularity"


def record_impression(user: User, section: str, films: list) -> None:
    """Keep the list a user was sent. Reloading the same list does not repeat it."""
    if not films:
        return
    ids = json.dumps([film["id"] for film in films])
    last = (
        RecommendationImpression.query.filter_by(user_id=user.id, section=section)
        .order_by(RecommendationImpression.id.desc()).first()
    )
    recent = utc_now() - timedelta(minutes=SAME_LIST_MINUTES)
    if last and last.tmdb_ids_json == ids and last.created_at > recent:
        return
    db.session.add(RecommendationImpression(
        user_id=user.id, section=section, ranker=_ranker(films), tmdb_ids_json=ids,
    ))
    _keep_newest(RecommendationImpression, user.id, KEEP_IMPRESSIONS)
    db.session.commit()


# ── The taste profile ─────────────────────────────────────────────────────────

@dataclass
class Taste:
    """One user's films, with the counts that the card, badges and surveys share."""

    user: User
    rows: list
    liked: list = field(init=False)
    rejected: set = field(init=False)

    def __post_init__(self):
        self.liked, self.rejected = signals(self.user, self.rows)

    @cached_property
    def seen_ids(self) -> list:
        """Films marked as watched (which includes rated ones) or chosen as favourites."""
        return list(dict.fromkeys([*self.user.watched_movies, *self.user.favorite_movies]))

    @cached_property
    def seen(self) -> list:
        return movie_service.local_films(self.seen_ids)

    @cached_property
    def films(self) -> list:
        """The films behind the card: seen ones, plus liked ones not marked as watched."""
        known = set(self.seen_ids)
        return self.seen + movie_service.local_films(
            [film for film in self.liked if film not in known]
        )

    @cached_property
    def ratings(self) -> dict:
        return {row.tmdb_id: row.rating for row in self.rows if row.rating is not None}

    @cached_property
    def minutes(self) -> int:
        return sum(film["runtime"] or 0 for film in self.seen)

    def weight(self, film) -> int:
        """Liked films count double and rejected ones not at all."""
        if film["id"] in self.rejected:
            return 0
        return 2 if film["id"] in self._liked_set else 1

    @cached_property
    def _liked_set(self) -> set:
        return set(self.liked)

    @cached_property
    def genre_shares(self) -> dict:
        """Share of the user's (weighted) films in each genre, most common first."""
        counts = Counter()
        for film in self.films:
            for genre in film["genres"]:
                if genre in GENRES:
                    counts[genre] += self.weight(film)
        total = sum(self.weight(film) for film in self.films) or 1
        return {
            genre: count / total
            for genre, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
            if count
        }

    @cached_property
    def decades(self) -> Counter:
        return Counter(film["year"] // 10 * 10 for film in self.films if film["year"])

    @cached_property
    def directors(self) -> Counter:
        return Counter(film["director"] for film in self.seen if film["director"])


def taste_of(user: User) -> Taste:
    return Taste(user, feedback_rows(user))


_NOUNS = {
    "Action": "Thrill Chaser", "Adventure": "Map Maker", "Animation": "Frame Dreamer",
    "Comedy": "Laugh Collector", "Crime": "Case Cracker", "Documentary": "Fact Finder",
    "Drama": "Story Seeker", "Family": "Feel-Good Finder", "Fantasy": "World Wanderer",
    "History": "Chronicle Keeper", "Horror": "Midnight Viewer", "Music": "Rhythm Reader",
    "Mystery": "Clue Collector", "Romance": "Meet-Cute Expert",
    "Science Fiction": "Star Drifter", "Thriller": "Suspense Hunter",
    "War": "Front-Line Witness", "Western": "Trail Rider",
}
DEEP_CUT_VOTES = 500


def _signature_genre(shares: dict):
    """The genre that stands out most against the catalog, not simply the commonest.

    Almost half of all known films are dramas, so the commonest genre would call
    nearly everybody a drama fan.
    """
    usual = movie_service.genre_shares()
    strong = {g: s for g, s in shares.items() if s >= 0.25} or shares
    return max(strong, key=lambda g: (strong[g] - usual.get(g, 0), strong[g], g))


def _percent(part, whole) -> int:
    return round(100 * part / whole) if whole else 0


def _traits(taste: Taste) -> list:
    """Attributes from 0 to 100, each with the count it comes from."""
    films, total = taste.films, len(taste.films)
    genres = [g for g in GENRES if taste.genre_shares.get(g)]
    deep = sum(film["vote_count"] < DEEP_CUT_VOTES for film in films)
    older = sum(bool(film["year"]) and film["year"] < 2000 for film in films)
    world = sum(film.get("original_language", "en") != "en" for film in films)
    series = sum(bool(movie_service.franchises.of(film["id"])) for film in films)
    lengths = [film["runtime"] for film in films if film["runtime"]]
    average = sum(lengths) / len(lengths) if lengths else 0
    traits = [
        ("range", "Range", _percent(len(genres), len(GENRES)),
         f"Your films cover {len(genres)} of {len(GENRES)} genres."),
        ("series", "Series loyalty", _percent(series, total),
         f"{series} of {total} films belong to a series or studio set."),
        ("throwback", "Throwback", _percent(older, total),
         f"{older} of {total} films came out before 2000."),
        ("world", "World cinema", _percent(world, total),
         f"{world} of {total} films were made in a language other than English."),
        ("deep", "Deep cuts", _percent(deep, total),
         f"{deep} of {total} films have fewer than {DEEP_CUT_VOTES} votes in our catalog."),
        # 80 minutes reads as 0 and 160 minutes as 100.
        ("stamina", "Stamina", min(max(round((average - 80) / 0.8), 0), 100),
         f"Your films run {round(average)} minutes on average."),
    ]
    if len(taste.ratings) >= 5:
        mean = sum(taste.ratings.values()) / len(taste.ratings)
        traits.append((
            "generosity", "Generosity", round((mean - 1) / 4 * 100),
            f"You give {mean:.1f} of 5 stars on average, over {len(taste.ratings)} ratings.",
        ))
    return [dict(zip(("key", "label", "value", "why"), trait)) for trait in traits]


def _adjective(taste: Taste, traits: dict):
    """The habit that goes furthest past its threshold gives the style its first word."""
    lengths = [film["runtime"] for film in taste.films if film["runtime"]]
    average = sum(lengths) / len(lengths) if lengths else 105
    votes = sorted(film["vote_count"] for film in taste.films)
    middle = votes[len(votes) // 2]
    options = [
        (traits["deep"]["value"] / 35, "Deep-Cut", traits["deep"]["why"]),
        (traits["throwback"]["value"] / 50, "Classic-Reel", traits["throwback"]["why"]),
        (traits["world"]["value"] / 30, "Globe-Trotting", traits["world"]["why"]),
        (traits["series"]["value"] / 65, "Saga-Loving", traits["series"]["why"]),
        (traits["range"]["value"] / 75, "Anything-Goes", traits["range"]["why"]),
        (average / 130, "Epic-Length", traits["stamina"]["why"]),
        (95 / max(average, 1), "Quick-Cut", traits["stamina"]["why"]),
        (middle / 5000, "Blockbuster",
         f"Half of your films have at least {middle:,} votes in our catalog."),
    ]
    strength, word, why = max(options)
    return (word, why) if strength >= 1 else ("All-Round", "No single habit dominates your list.")


def card(taste: Taste) -> dict:
    """The profile card. `ready` is false until there are enough films to describe."""
    result = {
        "filmsWatched": len(taste.seen),
        "minutesWatched": taste.minutes,
        "hoursWatched": taste.minutes // 60,
        "filmsWithoutRuntime": sum(not film["runtime"] for film in taste.seen),
        "filmsLiked": len(taste.liked),
        "filmsRated": len(taste.ratings),
        "basedOn": len(taste.films),
        "ready": len(taste.films) >= MIN_FAVORITES and bool(taste.genre_shares),
        "needed": max(MIN_FAVORITES - len(taste.films), 0),
    }
    if not result["ready"]:
        return result

    shares = taste.genre_shares
    genre = _signature_genre(shares)
    traits = _traits(taste)
    word, why = _adjective(taste, {trait["key"]: trait for trait in traits})
    usual = movie_service.genre_shares().get(genre, 0)
    because = [
        f"{genre} makes up {_percent(shares[genre], 1)}% of your films, "
        f"against {_percent(usual, 1)}% of well-known films in the catalog.",
        why,
    ]
    if taste.decades:
        decade, count = max(taste.decades.items(), key=lambda pair: (pair[1], pair[0]))
        because.append(f"Your busiest decade is the {decade}s, with {count} films.")
    director, count = max(taste.directors.items(), key=lambda p: (p[1], p[0]), default=("", 0))
    if count >= 2:
        because.append(f"You have seen {count} films by {director}, more than by any other director.")
    return {
        **result,
        "style": f"{word} {_NOUNS[genre]}",
        "signatureGenre": genre,
        "because": because,
        "genres": [
            {"name": name, "share": _percent(share, 1)} for name, share in list(shares.items())[:5]
        ],
        "traits": traits,
    }


def commit_or_conflict() -> bool:
    """Commit, or roll back and return False when a second request got there first."""
    try:
        db.session.commit()
        return True
    except IntegrityError:
        db.session.rollback()
        return False
