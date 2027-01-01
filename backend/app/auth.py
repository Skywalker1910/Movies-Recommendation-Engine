"""
Authentication routes: register, login, current user, and password reset.

POST /auth/register  — Creates user account + returns JWT
POST /auth/login     — Validates credentials + returns JWT
GET  /auth/me        — Returns current user profile (JWT required)
"""
import hashlib
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from .extensions import db, bcrypt
from .models import PasswordResetToken, User, delete_taste_data, utc_now
from .input_validation import object_body, text_value, string_list, movie_ids
from .limits import login_limits, signup_limit, reset_limit
from .taste import check_favorites

auth_bp = Blueprint("auth", __name__)


def create_user_token(user):
    return create_access_token(
        identity=str(user.id),
        additional_claims={
            "authIssuedAt": datetime.now(timezone.utc).timestamp(),
            "authScope": "user",
        },
    )


@auth_bp.route("/register", methods=["POST"])
@signup_limit
def register():
    try:
        data = object_body(request.get_json(silent=True))
        first_name = text_value(data.get("firstName"), "firstName")
        last_name = text_value(data.get("lastName"), "lastName")
        email = text_value(data.get("email"), "email", 255).lower()
        password = data.get("password")
        if "@" not in email or not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise ValueError("A valid email and an 8 to 128 character password are required")
        favorite_genres = string_list(data.get("favoriteGenres", []), "favoriteGenres")
        favorite_movies = movie_ids(data.get("favoriteMovies", []), "favoriteMovies")
        check_favorites(favorite_movies)
        preferred_languages = string_list(data.get("preferredLanguages", ["en"]), "preferredLanguages", 30, 8)
        include_watched = data.get("includeWatched", False)
        if not isinstance(include_watched, bool):
            raise ValueError("includeWatched must be a boolean")
        watching_frequency = data.get("watchingFrequency", "weekly")
        if watching_frequency not in ("daily", "weekly", "monthly"):
            raise ValueError("Invalid watchingFrequency")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "An account with this email already exists"}), 409

    # ── Create user ─────────────────────────────────────────────────────────
    user = User(
        first_name=first_name,
        last_name=last_name,
        email=email,
        password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
        include_watched=include_watched,
        watching_frequency=watching_frequency,
    )
    user.favorite_genres = favorite_genres
    user.favorite_movies = favorite_movies
    user.preferred_languages = preferred_languages

    db.session.add(user)
    db.session.flush()
    # In case an earlier account with this ID was removed straight from the database.
    delete_taste_data(user.id)
    db.session.commit()

    token = create_user_token(user)
    return jsonify({"token": token, "user": user.to_dict()}), 201


@auth_bp.route("/login", methods=["POST"])
@login_limits
def login():
    data     = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "A JSON object is required"}), 400
    email    = data.get("email", "")
    password = data.get("password", "")
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Email and password must be strings"}), 400
    email = email.strip().lower()

    if not email or not password or len(email) > 255 or len(password) > 128:
        return jsonify({"error": "Email and password are required"}), 400

    user = User.query.filter_by(email=email).first()
    if not user or not bcrypt.check_password_hash(user.password_hash, password):
        # Always return the same message to avoid user-enumeration attacks
        return jsonify({"error": "Invalid email or password"}), 401

    from .admin_service import get_security_state

    security = get_security_state(user)
    if security:
        if not security.is_active:
            return jsonify({"error": "This account is inactive"}), 403
        if security.password_reset_required:
            return jsonify({"error": "A password reset is required for this account"}), 403

    token = create_user_token(user)
    return jsonify({"token": token, "user": user.to_dict()}), 200


@auth_bp.route("/logout", methods=["POST"])
@jwt_required()
def logout():
    """End every session this account has open: tokens issued before now stop working."""
    from .admin_service import revoke_user_tokens

    user = db.session.get(User, int(get_jwt_identity()))
    revoke_user_tokens(user)
    db.session.commit()
    return jsonify({"message": "Signed out"}), 200


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def me():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify(user.to_dict())


@auth_bp.route("/reset-password", methods=["POST"])
@reset_limit
def reset_password():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "A JSON object is required"}), 400
    raw_token = data.get("token", "")
    new_password = data.get("newPassword", "")
    if (not isinstance(raw_token, str) or not isinstance(new_password, str)
            or not raw_token or len(raw_token) > 256
            or not 8 <= len(new_password) <= 128):
        return jsonify({"error": "A valid token and an 8-character password are required"}), 400

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    reset = PasswordResetToken.query.filter_by(
        token_hash=token_hash,
        used_at=None,
    ).first()
    if not reset or reset.expires_at <= utc_now():
        return jsonify({"error": "This reset link is invalid or expired"}), 400

    user = db.session.get(User, reset.user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404

    now = utc_now()
    user.password_hash = bcrypt.generate_password_hash(new_password).decode("utf-8")
    PasswordResetToken.query.filter_by(user_id=user.id, used_at=None).update(
        {"used_at": now}
    )

    from .admin_service import get_security_state, revoke_user_tokens

    security = get_security_state(user, create=True)
    security.password_reset_required = False
    revoke_user_tokens(user, when=now)
    db.session.commit()
    return jsonify({"message": "Password reset successfully"})
