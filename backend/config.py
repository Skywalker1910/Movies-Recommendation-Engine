"""
Multi-environment configuration.

Tech-stack rationale:
  - Flask: lightweight, battle-tested, great ML-library interop (scipy, numpy)
  - Flask-JWT-Extended: stateless auth → horizontal scaling on EC2 / App Service
  - SQLAlchemy: ORM abstraction over SQLite and PostgreSQL
  - Flask-Bcrypt: industry-standard password hashing (bcrypt cost factor ≥ 12)
"""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).with_name(".env"))


class Config:
    """Shared base settings."""
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-CHANGE-IN-PROD")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 64 * 1024
    RATELIMIT_ENABLED = True
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_HEADERS_ENABLED = True
    TRUSTED_PROXY_COUNT = 0

    # JWT access tokens are checked against account and revocation state.
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "jwt-dev-secret-CHANGE-IN-PROD")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        hours=int(os.environ.get("JWT_EXPIRES_HOURS", 24))
    )

    # CORS — comma-separated allowed origins
    CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",")

    # Administration uses an independent account store and signing key.
    ADMIN_JWT_SECRET_KEY = os.environ.get(
        "ADMIN_JWT_SECRET_KEY", "admin-jwt-dev-secret-CHANGE-IN-PROD"
    )
    ADMIN_SESSION_HOURS = int(os.environ.get("ADMIN_SESSION_HOURS", 4))
    FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")
    PASSWORD_RESET_MINUTES = int(os.environ.get("PASSWORD_RESET_MINUTES", 30))

    # Optional: override ML model directory for cloud deployments (e.g., S3 mount)
    MODELS_DIR = os.environ.get("MODELS_DIR", None)


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///movie_db.sqlite"
    )


class ProductionConfig(Config):
    DEBUG = False
    # The current EC2 deployment uses SQLite; DATABASE_URL can override it.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///movie_db.sqlite")
    JWT_COOKIE_SECURE = True
    TRUSTED_PROXY_COUNT = 1  # the nginx container


class TestingConfig(Config):
    TESTING = True
    RATELIMIT_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=5)


config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}


def validate_production_secrets(app):
    """Refuse known development, short, or reused signing keys in production."""
    keys = [app.config.get(name) for name in (
        "SECRET_KEY", "JWT_SECRET_KEY", "ADMIN_JWT_SECRET_KEY"
    )]
    if any(
        not isinstance(key, str) or len(key) < 32
        or key.startswith(("dev-", "jwt-dev-", "admin-jwt-dev-", "CHANGE_ME"))
        for key in keys
    ) or len(set(keys)) != len(keys):
        raise RuntimeError("Production signing keys must be distinct values of at least 32 characters; generate random keys")
