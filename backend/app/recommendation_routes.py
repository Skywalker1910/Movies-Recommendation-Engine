"""
Recommendation endpoints.

GET  /movies/recommendations?section=recommended|favorites|trending&n=20
     JWT required — returns personalised picks for the current user.

GET  /movies/similar/<tmdb_id>?n=10
     Public — content-based similar movies for any given film.
"""
import logging

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy.exc import SQLAlchemyError

from .models import User
from .ml_service import get_recommendations
from .extensions import db, limiter
from .input_validation import object_body, string_list, movie_ids, bounded_int
from .taste import recommend_for, record_impression

logger = logging.getLogger(__name__)
rec_bp = Blueprint("recommendations", __name__)


@rec_bp.route("/recommendations", methods=["GET"])
@jwt_required()
def recommendations():
    user = User.query.get_or_404(int(get_jwt_identity()))

    section = request.args.get("section", "recommended")
    if section not in ("recommended", "favorites", "trending"):
        section = "recommended"
    n = bounded_int(request.args.get("n"), 20, 1, 50)

    recs = recommend_for(user, n, section)
    try:
        record_impression(user, section, recs)
    except SQLAlchemyError:
        # A busy database must not cost anyone their recommendations.
        db.session.rollback()
        logger.warning("Could not record a recommendation list", exc_info=True)
    return jsonify(recs)


@rec_bp.route("/similar/<int:tmdb_id>", methods=["GET"])
def similar_movies(tmdb_id):
    """Content-based similar movies — no auth required."""
    n = bounded_int(request.args.get("n"), 10, 1, 30)
    recs = get_recommendations(
        favorite_movie_tmdb_ids=[tmdb_id],
        n=n,
        section="favorites",
    )
    return jsonify(recs)


@rec_bp.route("/preview", methods=["POST"])
@limiter.limit("20 per minute")
def preview_recommendations():
    """Public preview — returns recommendations for given genres + movies without auth."""
    try:
        body = object_body(request.get_json(silent=True))
        genres = string_list(body.get("genres", []), "genres", 6)
        ids = movie_ids(body.get("movieIds", []), "movieIds", 5)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not genres and not ids:
        return jsonify({"error": "Provide genres or movieIds"}), 400

    n = bounded_int(body.get("n"), 12, 1, 30)

    recs = get_recommendations(
        favorite_movie_tmdb_ids=ids,
        favorite_genres=genres,
        n=n,
        section="recommended",
    )
    return jsonify(recs)
