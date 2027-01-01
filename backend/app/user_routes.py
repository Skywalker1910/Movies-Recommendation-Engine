"""
User profile routes.

GET  /user/profile           — Get current user data
PUT  /user/profile           — Update name, genres, movies, preferences
PUT  /user/password          — Change password (requires current password); returns a new JWT
POST /user/watch             — Add movie to watched list
DELETE /user/watch/<tmdb_id> — Remove movie from watched list
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from .auth import create_user_token
from .extensions import db, bcrypt
from .limits import password_change_limit
from .models import User
from .input_validation import object_body, text_value, string_list, movie_ids, movie_id as valid_movie_id

user_bp = Blueprint("user", __name__)


def _current_user():
    return User.query.get_or_404(int(get_jwt_identity()))


@user_bp.route("/profile", methods=["GET"])
@jwt_required()
def get_profile():
    return jsonify(_current_user().to_dict())


@user_bp.route("/profile", methods=["PUT"])
@jwt_required()
def update_profile():
    user = _current_user()
    try:
        data = object_body(request.get_json(silent=True))
        if "firstName" in data:
            user.first_name = text_value(data["firstName"], "firstName")
        if "lastName" in data:
            user.last_name = text_value(data["lastName"], "lastName")
        if "favoriteGenres" in data:
            user.favorite_genres = string_list(data["favoriteGenres"], "favoriteGenres")
        if "favoriteMovies" in data:
            user.favorite_movies = movie_ids(data["favoriteMovies"], "favoriteMovies")
        if "preferredLanguages" in data:
            user.preferred_languages = string_list(data["preferredLanguages"], "preferredLanguages", 30, 8)
        if "preferences" in data:
            prefs = object_body(data["preferences"])
            if "includeWatched" in prefs:
                if not isinstance(prefs["includeWatched"], bool):
                    raise ValueError("includeWatched must be a boolean")
                user.include_watched = prefs["includeWatched"]
            if "watchingFrequency" in prefs:
                if prefs["watchingFrequency"] not in ("daily", "weekly", "monthly"):
                    raise ValueError("Invalid watchingFrequency")
                user.watching_frequency = prefs["watchingFrequency"]
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400

    db.session.commit()
    return jsonify(user.to_dict())


@user_bp.route("/password", methods=["PUT"])
@password_change_limit
@jwt_required()
def change_password():
    user = _current_user()
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "A JSON object is required"}), 400
    current     = data.get("currentPassword", "")
    new_password = data.get("newPassword", "")

    if (not isinstance(current, str) or not isinstance(new_password, str)
            or len(current) > 128):
        return jsonify({"error": "Passwords must be strings"}), 400
    if not bcrypt.check_password_hash(user.password_hash, current):
        return jsonify({"error": "Current password is incorrect"}), 403
    if not 8 <= len(new_password) <= 128:
        return jsonify({"error": "New password must be 8 to 128 characters"}), 400

    user.password_hash = bcrypt.generate_password_hash(new_password).decode("utf-8")

    from .admin_service import get_security_state, revoke_user_tokens

    security = get_security_state(user, create=True)
    security.password_reset_required = False
    revoke_user_tokens(user)
    db.session.commit()
    # Every session ends, including this one, so hand this device a new token.
    return jsonify({
        "message": "Password updated successfully",
        "token": create_user_token(user),
    })


@user_bp.route("/watch", methods=["POST"])
@jwt_required()
def mark_watched():
    user = _current_user()
    try:
        data = object_body(request.get_json(silent=True))
        movie_id = valid_movie_id(data.get("movieId"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    watched = user.watched_movies
    if movie_id not in watched:
        if len(watched) >= 1000:
            return jsonify({"error": "Watched movie limit reached"}), 400
        watched.append(movie_id)
        user.watched_movies = watched
        db.session.commit()

    return jsonify({"watchedMovies": user.watched_movies})


@user_bp.route("/watch/<int:movie_id>", methods=["DELETE"])
@jwt_required()
def remove_watched(movie_id):
    user = _current_user()
    watched = user.watched_movies
    if movie_id in watched:
        watched.remove(movie_id)
        user.watched_movies = watched
        db.session.commit()
    return jsonify({"watchedMovies": user.watched_movies})
