"""Badges: what they need, how far a user is, and which ones they have earned.

Progress is always recomputed from the user's films. Only the moment a badge was
earned is stored, together with the count that earned it:
  - taking films off the watched list can take a badge away again;
  - a later, larger catalog cannot. Whoever finished a series when it had eight
    films here keeps the badge when a ninth is added.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .extensions import db
from .models import BadgeAward, Survey, utc_now
from .movie_service import movie_service
from .taste import GENRES, Taste, commit_or_conflict

SERIES_SHOWN = 8  # series badges listed beyond the earned ones


@dataclass
class Badge:
    key: str
    name: str
    description: str
    progress: int
    target: int
    art: str  # the motif the web client draws
    kind: str = "habit"  # "habit", "studio" or "series"
    film_ids: tuple = ()
    earned_at: object = None

    @property
    def complete(self) -> bool:
        return self.progress >= self.target


def _habit_badges(taste: Taste) -> list:
    seen = taste.seen
    genres = Counter(g for film in seen for g in film["genres"] if g in GENRES)
    explored = sum(count >= 3 for count in genres.values())
    decades = len({film["year"] // 10 for film in seen if film["year"]})
    languages = len({film.get("original_language", "en") for film in seen})
    long_films = sum((film["runtime"] or 0) >= 150 for film in seen)
    deep_cuts = sum(0 < film["vote_count"] < 200 for film in seen)
    by_director = max(taste.directors.values(), default=0)
    hours = taste.minutes // 60
    rounds = Survey.query.filter_by(user_id=taste.user.id, status="completed").count()
    films, rated = len(seen), len(taste.ratings)
    return [
        Badge("films-5", "Opening Night", "See 5 films", films, 5, "ticket"),
        Badge("films-25", "Regular", "See 25 films", films, 25, "ticket"),
        Badge("films-100", "Triple Digits", "See 100 films", films, 100, "reel"),
        Badge("films-250", "Permanent Seat", "See 250 films", films, 250, "seat"),
        Badge("hours-24", "Round the Clock", "Watch 24 hours of film", hours, 24, "clock"),
        Badge("hours-100", "Hundred Hours", "Watch 100 hours of film", hours, 100, "clock"),
        Badge("genres-6", "Genre Explorer", "See 3 films in each of 6 genres", explored, 6, "compass"),
        Badge("genres-14", "Genre Atlas", "See 3 films in each of 14 genres", explored, 14, "atlas"),
        Badge("decades-6", "Time Traveller", "See films from 6 different decades", decades, 6, "hourglass"),
        Badge("languages-4", "Stamped Passport", "See films in 4 original languages", languages, 4, "globe"),
        Badge("long-5", "Long Haul", "See 5 films of two and a half hours or more", long_films, 5, "road"),
        Badge("deep-5", "Deep Diver", "See 5 films with fewer than 200 votes in our catalog", deep_cuts, 5, "gem"),
        Badge("director-5", "Director's Regular", "See 5 films by one director", by_director, 5, "clapper"),
        Badge("ratings-10", "First Reviews", "Rate 10 films", rated, 10, "star"),
        Badge("ratings-50", "House Critic", "Rate 50 films", rated, 50, "star"),
        Badge("rounds-3", "Good Sport", "Finish 3 quick rounds", rounds, 3, "question"),
        Badge("rounds-15", "Front Row Player", "Finish 15 quick rounds", rounds, 15, "question"),
    ]


def _group_badges(taste: Taste) -> list:
    """One badge per studio set, and one per series the user has started."""
    index, seen = movie_service.franchises, set(taste.seen_ids)
    started = {key for film in seen for key in index.of(film)}
    badges = []
    for key, group in index.groups.items():
        if group.kind != "studio" and key not in started:
            continue
        badges.append(Badge(
            key, group.name,
            f"See all {len(group.film_ids)} {group.name} films in our catalog",
            progress=sum(film in seen for film in group.film_ids),
            target=len(group.film_ids),
            art=key.split(":")[1] if group.kind == "studio" else group.genre,
            kind=group.kind, film_ids=tuple(group.film_ids),
        ))
    return badges


def update_badges(taste: Taste):
    """Return (every badge, the ones earned just now) and store the change."""
    badges = _habit_badges(taste) + _group_badges(taste)
    if not movie_service.has_catalog:
        return badges, []  # without films every count is 0: do not take badges away
    awards = {row.badge_key: row for row in BadgeAward.query.filter_by(user_id=taste.user.id)}
    new = []
    for badge in badges:
        award = awards.pop(badge.key, None)
        if award is not None and badge.progress < award.progress:
            db.session.delete(award)
            award = None
        if award is None and badge.complete:
            award = BadgeAward(
                user_id=taste.user.id, badge_key=badge.key,
                progress=badge.progress, earned_at=utc_now(),
            )
            db.session.add(award)
            new.append(badge)
        badge.earned_at = award.earned_at if award else None
    # Left over: series the user no longer has any film from. A series that is
    # not in this catalog at all is kept, in case it comes back.
    for award in awards.values():
        if award.badge_key in movie_service.franchises.groups:
            db.session.delete(award)
    if not commit_or_conflict():
        new = []  # another request stored, and announced, the same badges
    return badges, new


def shown(badges: list) -> list:
    """Every habit and studio badge, and the series closest to being finished."""
    series = [badge for badge in badges if badge.kind == "series"]
    earned = [badge for badge in series if badge.earned_at]
    open_ = sorted(
        (badge for badge in series if not badge.earned_at),
        key=lambda b: (-b.progress / b.target, -b.progress, b.name),
    )
    return [b for b in badges if b.kind != "series"] + earned + open_[:SERIES_SHOWN]


def brief(badge: Badge) -> dict:
    return {"key": badge.key, "name": badge.name, "art": badge.art,
            "description": badge.description, "target": badge.target}


def describe(badge: Badge, seen: set) -> dict:
    return {
        **brief(badge),
        "kind": badge.kind,
        "progress": badge.progress,
        "earnedAt": badge.earned_at.isoformat() if badge.earned_at else None,
        "films": [
            {"id": film["id"], "title": film["title"], "year": film["year"],
             "seen": film["id"] in seen}
            for film in movie_service.local_films(badge.film_ids)
        ],
    }
