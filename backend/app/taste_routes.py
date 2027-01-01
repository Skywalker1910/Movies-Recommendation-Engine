"""Likes, ratings, the taste profile, badges and quick rounds.

GET    /user/feedback/<tmdb_id>     What the user said about one film
PUT    /user/feedback/<tmdb_id>     Like, rate, or mark as not interesting
POST   /user/events                 A recommended film was opened
GET    /user/taste                  Profile card, badges and survey setting
DELETE /user/taste                  Erase likes, ratings, survey answers and logs
PUT    /user/surveys/settings       Turn automatic rounds on or off
POST   /user/surveys/next           Ask for a round; the answer may be "not now"
POST   /user/surveys/<id>/start     The user accepted it
POST   /user/surveys/<id>/answers   Answer the open question
POST   /user/surveys/<id>/dismiss   Close it

Every route works on the signed-in user's own rows only.
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy.exc import IntegrityError

from . import achievements, surveys, taste
from .extensions import db, limiter
from .input_validation import MAX_MOVIE_ID, flag, movie_id as valid_movie_id, object_body, stars
from .models import MovieFeedback, Survey, User, delete_taste_data
from .movie_service import movie_service

taste_bp = Blueprint("taste", __name__)

feedback_limit = limiter.limit("60 per minute")


def _user() -> User:
    return User.query.get_or_404(int(get_jwt_identity()))


def _body() -> dict:
    return object_body(request.get_json(silent=True))


def _error(exc):
    db.session.rollback()
    return jsonify({"error": str(exc)}), 400


@taste_bp.errorhandler(IntegrityError)
def _same_row_twice(_exc):
    """Two requests, such as a double click, tried to add the same row."""
    db.session.rollback()
    return jsonify({"error": "That was being saved already. Please try again."}), 409


def placement(data: dict) -> dict:
    """Where the action happened, if the client said so: a list and a place in it."""
    surface, position = data.get("surface"), data.get("position")
    if surface is not None and surface not in taste.SURFACES:
        raise ValueError("Unknown surface")
    if position is not None and (
            isinstance(position, bool) or not isinstance(position, int) or not 0 <= position < 100):
        raise ValueError("position must be a whole number from 0 to 99")
    return {"surface": surface, "position": position}


def save_and_reward(user: User) -> list:
    """Commit what the user just did, then return the badges it earned."""
    db.session.commit()
    _, new = achievements.update_badges(taste.taste_of(user))
    return [achievements.brief(badge) for badge in new]


def _known_film(tmdb_id: int) -> None:
    if not 0 < tmdb_id <= MAX_MOVIE_ID or movie_service.unknown_ids([tmdb_id]):
        raise ValueError("This film is not in the catalog")


def _state(user: User, tmdb_id: int) -> dict:
    row = db.session.get(MovieFeedback, (user.id, tmdb_id))
    return {
        "watched": tmdb_id in user.watched_movies,
        "favorite": tmdb_id in user.favorite_movies,
        "liked": bool(row and row.liked),
        "rating": row.rating if row else None,
        "notInterested": bool(row and row.not_interested),
    }


# ── One film ──────────────────────────────────────────────────────────────────

@taste_bp.route("/feedback/<int:tmdb_id>", methods=["GET"])
@jwt_required()
def get_feedback(tmdb_id):
    if tmdb_id > MAX_MOVIE_ID:
        return jsonify({"error": "Movie not found"}), 404
    return jsonify(_state(_user(), tmdb_id))


@taste_bp.route("/feedback/<int:tmdb_id>", methods=["PUT"])
@feedback_limit
@jwt_required()
def put_feedback(tmdb_id):
    """Body: exactly one of liked, rating (1-5 or null) and notInterested."""
    user = _user()
    try:
        data = _body()
        where = placement(data)
        fields = [name for name in ("liked", "rating", "notInterested") if name in data]
        if len(fields) != 1:
            raise ValueError("Send one of liked, rating or notInterested")
        _known_film(tmdb_id)
        if "liked" in data:
            taste.set_liked(user, tmdb_id, flag(data["liked"], "liked"), **where)
        elif "rating" in data:
            taste.set_rating(user, tmdb_id, stars(data["rating"]), **where)
        else:
            taste.set_not_interested(
                user, tmdb_id, flag(data["notInterested"], "notInterested"), **where)
    except ValueError as exc:
        return _error(exc)
    new_badges = save_and_reward(user)
    return jsonify({**_state(user, tmdb_id), "newBadges": new_badges})


@taste_bp.route("/events", methods=["POST"])
@feedback_limit
@jwt_required()
def record_event():
    """A film was opened from one of our lists. Other visits are not recorded."""
    user = _user()
    try:
        data = _body()
        where = placement(data)
        if data.get("action") != "opened" or where["surface"] is None:
            raise ValueError("Only opening a film from a list is recorded")
        tmdb_id = valid_movie_id(data.get("movieId"))
        _known_film(tmdb_id)
    except ValueError as exc:
        return _error(exc)
    taste.log(user, tmdb_id, "opened", **where)
    db.session.commit()
    return "", 204


# ── The profile ───────────────────────────────────────────────────────────────

@taste_bp.route("/taste", methods=["GET"])
@limiter.limit("60 per minute")
@jwt_required()
def get_taste():
    user = _user()
    profile = taste.taste_of(user)
    badges, _ = achievements.update_badges(profile)
    seen = set(profile.seen_ids)
    return jsonify({
        "card": taste.card(profile),
        "badges": [achievements.describe(badge, seen) for badge in achievements.shown(badges)],
        "surveysEnabled": surveys.surveys_enabled(user),
    })


@taste_bp.route("/taste", methods=["DELETE"])
@limiter.limit("10 per hour")
@jwt_required()
def erase_taste():
    """Erase everything collected beyond the profile itself.

    Favourites and the watched list stay: the user manages those on the same page.
    """
    user = _user()
    keep_off = not surveys.surveys_enabled(user)
    delete_taste_data(user.id)
    if keep_off:
        surveys.setting_for(user).enabled = False
    db.session.commit()
    return jsonify({"message": "Your likes, ratings, answers and activity were deleted"})


# ── Quick rounds ──────────────────────────────────────────────────────────────

@taste_bp.route("/surveys/settings", methods=["PUT"])
@limiter.limit("30 per minute")
@jwt_required()
def survey_settings():
    user = _user()
    try:
        enabled = flag(_body().get("enabled"), "enabled")
    except ValueError as exc:
        return _error(exc)
    setting = surveys.setting_for(user)
    setting.enabled = enabled
    if enabled:
        setting.declined_in_a_row = 0
    db.session.commit()
    return jsonify({"enabled": enabled})


@taste_bp.route("/surveys/next", methods=["POST"])
@limiter.limit("10 per minute;60 per hour")
@jwt_required()
def next_survey():
    user = _user()
    try:
        requested = flag(_body().get("requested", False), "requested")
    except ValueError as exc:
        return _error(exc)
    survey, wait = surveys.next_round(user, requested)
    if survey is None:
        db.session.rollback()
        return jsonify({"survey": None, "retryAfterSeconds": wait})
    db.session.commit()
    return jsonify({"survey": surveys.describe(survey), "retryAfterSeconds": None})


def _own_survey(survey_id: int, user: User) -> Survey:
    return Survey.query.filter_by(
        id=min(survey_id, MAX_MOVIE_ID), user_id=user.id
    ).first_or_404()


@taste_bp.route("/surveys/<int:survey_id>/start", methods=["POST"])
@feedback_limit
@jwt_required()
def start_survey(survey_id):
    survey = _own_survey(survey_id, _user())
    surveys.start(survey)
    db.session.commit()
    return jsonify({"status": survey.status})


@taste_bp.route("/surveys/<int:survey_id>/answers", methods=["POST"])
@feedback_limit
@jwt_required()
def answer_survey(survey_id):
    user = _user()
    survey = _own_survey(survey_id, user)
    try:
        data = _body()
        position = placement({"position": data.get("position")})["position"]
        accepted = surveys.answer(
            user, survey, position, data.get("response"), stars(data.get("rating")))
    except ValueError as exc:
        return _error(exc)
    if not accepted:
        db.session.rollback()
        return jsonify({"error": "This question is not open"}), 409
    new_badges = save_and_reward(user)
    return jsonify({"status": survey.status, "newBadges": new_badges})


@taste_bp.route("/surveys/<int:survey_id>/dismiss", methods=["POST"])
@feedback_limit
@jwt_required()
def dismiss_survey(survey_id):
    user = _user()
    survey = _own_survey(survey_id, user)
    surveys.dismiss(user, survey)
    db.session.commit()
    return jsonify({"status": survey.status})
