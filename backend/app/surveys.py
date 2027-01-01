"""Quick rounds: five questions about films, shown now and then.

To add a style, write a function that takes a `Context` and returns a `Round`,
or None when the user's history does not fit, and decorate it with @style. The
scheduler, the API, the web client and the stored records need no change as long
as it asks about single films or pairs.
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from functools import cached_property

from .extensions import db
from .ml_service import rank_catalog, recommender_state
from .models import Survey, SurveyItem, SurveySetting, User, utc_now
from .movie_service import movie_service
from .taste import (
    MAX_WATCHED, Taste, set_not_interested, set_rating, set_watched, taste_of,
)

LENGTH = 5
# How often. An automatic round is at least most of a day after the last one,
# and every refusal in a row pushes the next one further away.
NEW_ACCOUNT_WAIT = timedelta(minutes=2)
GAP_HOURS = (20, 44)
DECLINED_GAP_DAYS = (3, 7, 14)
REQUESTED_PER_DAY = 10
ASK_AGAIN_AFTER = timedelta(days=180)
# People can only answer for films they might have come across.
KNOWN_VOTES = 150

FILM_RESPONSES = ("seen", "not_seen", "not_interested", "skipped")
PAIR_RESPONSES = ("first", "second", "tie", "skipped")


@dataclass(frozen=True)
class Pick:
    tmdb_id: int
    source: str
    score: float | None = None
    other_tmdb_id: int | None = None


@dataclass(frozen=True)
class Round:
    title: str
    intro: str
    picks: list
    theme: str = ""


class Context:
    """What the styles choose from."""

    def __init__(self, taste: Taste, rng: random.Random):
        self.taste, self.rng = taste, rng

    @cached_property
    def _off_limits(self) -> set:
        """Films with an answer already, or asked about in the last months."""
        since = utc_now() - ASK_AGAIN_AFTER
        asked = db.session.query(SurveyItem.tmdb_id).filter(
            SurveyItem.user_id == self.taste.user.id,
            SurveyItem.other_tmdb_id.is_(None),
            SurveyItem.shown_at > since,
        )
        return {
            *self.taste.seen_ids, *self.taste.liked, *self.taste.rejected,
            *(film for film, in asked),
        }

    @cached_property
    def ranked(self) -> list:
        """(film, score) for every film we may ask about, best match first."""
        return [
            (film, score) for film, score in rank_catalog(self.taste.liked)
            if film not in self._off_limits
        ]

    @cached_property
    def known(self) -> list:
        """The part of `ranked` that is well known and in the user's languages."""
        languages = set(self.taste.user.preferred_languages)
        return [
            (film, score) for film, score in self.ranked
            if movie_service.row(film).get("vote_count", 0) >= KNOWN_VOTES
            and (not languages or movie_service.language_of(film) in languages)
        ]

    def matching(self, test) -> list:
        """Known films whose catalog row passes `test`."""
        return [(film, score) for film, score in self.known if test(movie_service.row(film))]

    def sample(self, pairs: list, source: str, count: int = LENGTH, top: int = 15) -> list:
        """A few of the best matches: the same five every time would teach us little."""
        pairs = pairs[:top]
        chosen = sorted(self.rng.sample(range(len(pairs)), min(count, len(pairs))))
        return [Pick(pairs[i][0], source, pairs[i][1]) for i in chosen]

    def fill(self, picks: list) -> list:
        """Top a short round up to five with general picks."""
        have = {pick.tmdb_id for pick in picks}
        rest = [pair for pair in self.known if pair[0] not in have]
        return picks + self.sample(rest, "recommender", LENGTH - len(picks))


STYLES = {}


def style(name: str, weight: int):
    """Register a style. A higher weight makes it come up more often."""
    def register(build):
        STYLES[name] = (weight, build)
        return build
    return register


@style("picks", weight=2)
def _picks(context: Context):
    picks = context.sample(context.known, "recommender", top=40)
    return Round("Five quick picks", "Chosen from your favourites and likes. Seen any?", picks)


@style("franchise", weight=5)
def _franchise(context: Context):
    """More films from a series or studio the user has been watching."""
    index = movie_service.franchises
    started = Counter(key for film in context.taste.seen_ids for key in index.of(film))
    open_films = {film: score for film, score in context.ranked}
    options = {}
    for key, seen in started.items():
        group = index.groups[key]
        # One film is enough to ask about a series, but not about a whole studio.
        if seen >= (1 if group.kind == "series" else 2):
            films = [(film, open_films[film]) for film in group.film_ids if film in open_films]
            if len(films) >= 2:
                options[key] = films
    if not options:
        return None
    key = context.rng.choices(list(options), [started[k] for k in options])[0]
    group = index.groups[key]
    picks = context.sample(sorted(options[key], key=lambda p: -(p[1] or 0)), "franchise")
    short = len(picks) < LENGTH
    return Round(
        f"More from {group.name}",
        f"You have seen {started[key]} of the {len(group.film_ids)} {group.name} films in our "
        f"catalog. How about {'these, and a few others' if short else 'these'}?",
        context.fill(picks), theme=key,
    )


@style("genre", weight=3)
def _genre(context: Context):
    top = [g for g, share in list(context.taste.genre_shares.items())[:4] if share >= 0.2]
    context.rng.shuffle(top)
    for genre in top:
        films = context.matching(lambda row: genre in row.get("genres_list", []))
        if len(films) >= LENGTH:
            return Round(f"{genre} deep dive", f"You keep coming back to {genre}. Seen these?",
                         context.sample(films, "genre"), theme=genre)
    return None


@style("decade", weight=2)
def _decade(context: Context):
    decades = [d for d, count in context.taste.decades.most_common(3) if count >= 2]
    context.rng.shuffle(decades)
    for decade in decades:
        films = context.matching(lambda row: (row.get("year") or 0) // 10 * 10 == decade)
        if len(films) >= LENGTH:
            return Round(f"Back to the {decade}s", f"The {decade}s come up a lot on your list. "
                         "Seen these?", context.sample(films, "decade"), theme=str(decade))
    return None


@style("person", weight=3)
def _person(context: Context):
    """A director or actor who keeps turning up in films the user did not dislike."""
    films = [film for film in context.taste.films if film["id"] not in context.taste.rejected]
    directors = Counter(film["director"] for film in films if film["director"])
    actors = Counter(name for film in films for name in film["cast"])
    candidates = {name: "directed" for name, count in directors.items() if count >= 2}
    for name, count in actors.items():
        if count >= 3:
            candidates.setdefault(name, "acted")
    known = dict(context.known)
    options = {
        name: [film for film in ids if film in known]
        for name, ids in movie_service.films_of(candidates).items()
    }
    options = {name: ids for name, ids in options.items() if len(ids) >= 3}
    if not options:
        return None
    name = context.rng.choice(sorted(options))
    pairs = sorted(((film, known[film]) for film in options[name]), key=lambda p: -(p[1] or 0))
    directed = candidates[name] == "directed"
    return Round(
        f"More {'by' if directed else 'with'} {name}",
        f"{directors[name] if directed else actors[name]} films on your list were "
        f"{'directed by' if directed else 'made with'} {name}.",
        context.fill(context.sample(pairs, "person")), theme=name,
    )


@style("classics", weight=1)
def _classics(context: Context):
    """Films nearly everyone knows, whatever the recommender thinks.

    The other styles only ask about films the recommender already favours. These
    answers show what it would otherwise never find out.
    """
    famous = sorted(context.known, key=lambda p: -movie_service.row(p[0])["vote_count"])
    return Round("The big ones", "Some of the most-watched films in our catalog. Seen them?",
                 context.sample(famous, "popular", top=60))


@style("versus", weight=3)
def _versus(context: Context):
    """Which of two films did you prefer? Two seen films with a genre in common."""
    films = [film for film in context.taste.seen if film["id"] not in context.taste.rejected]
    if len(films) < 4:
        return None
    asked = {
        frozenset(pair) for pair in
        db.session.query(SurveyItem.tmdb_id, SurveyItem.other_tmdb_id)
        .filter(SurveyItem.user_id == context.taste.user.id, SurveyItem.other_tmdb_id.isnot(None))
    }
    used, picks = Counter(), []
    # Random draws instead of all pairs: 1,000 seen films have half a million.
    for _ in range(300):
        one, two = context.rng.sample(films, 2)
        pair = frozenset((one["id"], two["id"]))
        if (pair in asked or used[one["id"]] >= 2 or used[two["id"]] >= 2
                or not set(one["genres"]) & set(two["genres"])):
            continue
        asked.add(pair)
        used.update(pair)
        picks.append(Pick(one["id"], "versus", other_tmdb_id=two["id"]))
        if len(picks) == LENGTH:
            return Round("Which did you prefer?", "Two films you have seen, one choice.", picks)
    return None


# ── Scheduling ────────────────────────────────────────────────────────────────

def setting_for(user: User) -> SurveySetting:
    row = db.session.get(SurveySetting, user.id)
    if row is None:
        row = SurveySetting(user_id=user.id, enabled=True, declined_in_a_row=0)
        db.session.add(row)
    return row


def surveys_enabled(user: User) -> bool:
    row = db.session.get(SurveySetting, user.id)
    return row is None or row.enabled


def next_round(user: User, requested: bool, rng: random.Random | None = None):
    """Return (survey, None), or (None, seconds to wait or None for "not today")."""
    rng = rng or random.Random()
    now = utc_now()
    if recommender_state() == "loading":
        return None, 60
    if len(user.watched_movies) >= MAX_WATCHED:
        return None, None
    if requested:
        today = Survey.query.filter(
            Survey.user_id == user.id, Survey.requested.is_(True),
            Survey.created_at > now - timedelta(days=1),
        ).count()
        if today >= REQUESTED_PER_DAY:
            return None, None
    else:
        setting = db.session.get(SurveySetting, user.id)
        if setting and (not setting.enabled or (setting.next_at and setting.next_at > now)):
            return None, None
        age = now - user.created_at if user.created_at else NEW_ACCOUNT_WAIT
        if age < NEW_ACCOUNT_WAIT:
            return None, max(int((NEW_ACCOUNT_WAIT - age).total_seconds()), 1)

    name, round_ = _choose(user, rng)
    if round_ is None:
        return None, None
    survey = Survey(
        user_id=user.id, style=name, theme=round_.theme[:120], title=round_.title[:160],
        intro=round_.intro[:300], requested=requested, status="offered",
    )
    db.session.add(survey)
    db.session.flush()
    for position, pick in enumerate(round_.picks):
        db.session.add(SurveyItem(
            survey_id=survey.id, user_id=user.id, position=position, tmdb_id=pick.tmdb_id,
            other_tmdb_id=pick.other_tmdb_id, source=pick.source, score=pick.score,
        ))
    # Counting from the offer, so closing the tab does not bring it straight back.
    setting_for(user).next_at = now + timedelta(hours=rng.uniform(*GAP_HOURS))
    return survey, None


def _choose(user: User, rng: random.Random):
    context = Context(taste_of(user), rng)
    last = (
        db.session.query(Survey.style).filter_by(user_id=user.id)
        .order_by(Survey.id.desc()).limit(1).scalar()
    )
    # A weighted shuffle, with the previous style last: it only comes up again
    # when nothing else fits.
    order = sorted(STYLES, key=lambda name: rng.random() ** (1 / STYLES[name][0]), reverse=True)
    order.sort(key=lambda name: name == last)
    for name in order:
        round_ = STYLES[name][1](context)
        if round_ and len(round_.picks) == LENGTH:
            return name, round_
    return None, None


# ── Answers ───────────────────────────────────────────────────────────────────

def items_of(survey: Survey) -> list:
    return SurveyItem.query.filter_by(survey_id=survey.id).order_by(SurveyItem.position).all()


def start(survey: Survey) -> None:
    if survey.status == "offered":
        survey.status, survey.started_at = "started", utc_now()
        items_of(survey)[0].shown_at = survey.started_at


def answer(user: User, survey: Survey, position: int, response: str, rating: int | None) -> bool:
    """Store one answer and act on it. False if that question is not open."""
    if survey.status != "started":
        return False
    items = items_of(survey)
    current = next((item for item in items if item.response is None), None)
    if current is None or current.position != position:
        return False
    allowed = PAIR_RESPONSES if current.other_tmdb_id else FILM_RESPONSES
    if response not in allowed:
        raise ValueError(f"response must be one of: {', '.join(allowed)}")
    if rating is not None and response != "seen":
        raise ValueError("Only a film you have seen can be rated")

    now = utc_now()
    current.response, current.rating, current.answered_at = response, rating, now
    where = {"surface": "survey", "position": position}
    if response == "seen":
        set_watched(user, current.tmdb_id, True, **where)
        if rating is not None:
            set_rating(user, current.tmdb_id, rating, **where)
    elif response == "not_interested":
        set_not_interested(user, current.tmdb_id, True, **where)

    setting_for(user).declined_in_a_row = 0
    if position + 1 < len(items):
        items[position + 1].shown_at = now
    else:
        survey.status, survey.finished_at = "completed", now
    return True


def dismiss(user: User, survey: Survey) -> None:
    if survey.status not in ("offered", "started"):
        return
    answered = any(item.response for item in items_of(survey))
    survey.status, survey.finished_at = "dismissed", utc_now()
    if answered or survey.requested:
        return
    setting = setting_for(user)
    setting.declined_in_a_row += 1
    days = DECLINED_GAP_DAYS[min(setting.declined_in_a_row, len(DECLINED_GAP_DAYS)) - 1]
    setting.next_at = utc_now() + timedelta(days=days)


def describe(survey: Survey) -> dict:
    items = items_of(survey)
    ids = [i for item in items for i in (item.tmdb_id, item.other_tmdb_id) if i]
    films = {film["id"]: film for film in movie_service.get_by_ids(list(dict.fromkeys(ids)))}

    def film(tmdb_id):
        full = films.get(tmdb_id)
        return full and {key: full.get(key) for key in (
            "id", "title", "year", "genres", "director", "poster_url", "poster_thumb_url",
        )}

    return {
        "id": survey.id, "style": survey.style, "title": survey.title, "intro": survey.intro,
        "requested": survey.requested,
        "items": [{
            "position": item.position,
            # A short themed round is topped up; say so on the films that do not fit it.
            "extra": survey.style != "picks" and item.source == "recommender",
            "film": film(item.tmdb_id),
            "other": film(item.other_tmdb_id) if item.other_tmdb_id else None,
        } for item in items],
    }
