"""
Application factory — creates a fully configured Flask instance.

Blueprint layout:
  /auth   → auth.py         (register, login, /me)
  /user   → user_routes.py  (profile CRUD, watch history)
  /user   → taste_routes.py (likes, ratings, taste profile, badges, quick rounds)
  /movies → movie_routes.py (search, details, trending, batch)
  /movies → recommendation_routes.py (/recommendations, /similar/:id)
  /admin  → admin_routes.py   (users, ML diagnostics, model controls, audit)
"""
from datetime import timezone
import truststore

truststore.inject_into_ssl()

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix
from .extensions import db, jwt, bcrypt, limiter


def create_app(env: str = "development") -> Flask:
    app = Flask(__name__)
    from .models import utc_now

    app.extensions["started_at"] = utc_now()

    # Load config
    from config import config as cfg_map
    app.config.from_object(cfg_map.get(env, cfg_map["default"]))
    if env == "production":
        from config import validate_production_secrets
        validate_production_secrets(app)

    # Initialise extensions
    CORS(app, origins=app.config.get("CORS_ORIGINS", ["http://localhost:3000"]))
    db.init_app(app)
    jwt.init_app(app)
    bcrypt.init_app(app)
    limiter.init_app(app)

    # Behind nginx every request arrives from the proxy, so read the real client
    # address from the header nginx appends. Trust only as many hops as we run.
    if app.config.get("TRUSTED_PROXY_COUNT"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config["TRUSTED_PROXY_COUNT"])

    @jwt.token_in_blocklist_loader
    def token_is_revoked(_header, payload):
        from .admin_service import get_security_state
        from .models import User, UserTokenState

        try:
            user_id = int(payload.get("sub"))
        except (TypeError, ValueError):
            return True
        user = db.session.get(User, user_id)
        if not user:
            return True
        security = get_security_state(user)
        if security and (not security.is_active or security.password_reset_required):
            return True
        issued_at = payload.get("authIssuedAt")
        # SQLite can give a deleted user's ID to the next sign-up: a token from
        # before this account existed belongs to somebody else.
        if (issued_at is not None and user.created_at
                and float(issued_at) < user.created_at.replace(tzinfo=timezone.utc).timestamp()):
            return True
        token_state = db.session.get(UserTokenState, user_id)
        if token_state:
            # Stored as naive UTC; without the zone it would be read as local time.
            valid_after = token_state.valid_after.replace(tzinfo=timezone.utc)
            if issued_at is None or float(issued_at) < valid_after.timestamp():
                return True
        return False

    @jwt.revoked_token_loader
    def revoked_token(_header, _payload):
        # 401, like an expired token: the web client answers it by signing out.
        return jsonify({"error": "This session is no longer valid"}), 401

    # Register blueprints
    from .auth import auth_bp
    from .user_routes import user_bp
    from .taste_routes import taste_bp
    from .movie_routes import movie_bp
    from .recommendation_routes import rec_bp
    from .admin_routes import admin_bp

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(user_bp, url_prefix="/user")
    # Same prefix on purpose: nginx already forwards /user/.
    app.register_blueprint(taste_bp, url_prefix="/user")
    app.register_blueprint(movie_bp, url_prefix="/movies")
    app.register_blueprint(rec_bp, url_prefix="/movies")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    from .admin_cli import register_admin_commands

    register_admin_commands(app)

    # Health / readiness probe (used by AWS ALB / Azure App Service)
    @app.route("/health")
    @limiter.exempt
    def health():
        from .ml_service import model_version, recommender_state
        from .movie_service import movie_service

        return jsonify({
            "status": "ok",
            "env": env,
            "recommender": recommender_state(),
            "model": model_version(),
            "integrations": {
                "tmdb": "configured" if movie_service.tmdb_enabled else "disabled"
            },
        })

    # Global error handlers
    @app.errorhandler(429)
    def too_many_requests(_e):
        return jsonify({"error": "Too many requests. Please wait a moment and try again."}), 429

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(500)
    def server_error(_e):
        return jsonify({"error": "Internal server error"}), 500

    # Create DB tables on first run (safe for concurrent gunicorn workers)
    with app.app_context():
        import sqlalchemy
        try:
            db.create_all()
        except sqlalchemy.exc.OperationalError:
            pass  # Another worker already created the tables

        # Migrate: add new columns to existing tables
        _migrate_columns = [
            ("users", "preferred_languages", "TEXT DEFAULT '[]'"),
        ]
        for table, column, col_type in _migrate_columns:
            try:
                db.session.execute(sqlalchemy.text(
                    f"ALTER TABLE {table} ADD COLUMN {column} {col_type}"
                ))
                db.session.commit()
            except sqlalchemy.exc.OperationalError:
                db.session.rollback()
        from .admin_service import ensure_default_model_config

        try:
            ensure_default_model_config()
        except sqlalchemy.exc.OperationalError:
            pass

    return app

