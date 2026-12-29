"""Shared limits for endpoints that accept passwords or create accounts."""

from flask import request
from flask_limiter.util import get_remote_address

from .extensions import limiter


def _failed(response):
    return response.status_code >= 400


def _account_key():
    """Count guesses against one account even when they come from many addresses."""
    data = request.get_json(silent=True)
    email = data.get("email") if isinstance(data, dict) else None
    if isinstance(email, str) and email.strip():
        return f"account:{email.strip().lower()[:255]}"
    return f"address:{get_remote_address()}"


def login_limits(view):
    """Only failed attempts count, so normal sign-ins are never slowed down."""
    view = limiter.limit("10 per minute;100 per hour", deduct_when=_failed)(view)
    return limiter.limit("30 per hour", key_func=_account_key, deduct_when=_failed)(view)


signup_limit = limiter.limit("5 per minute;20 per hour")
reset_limit = limiter.limit("5 per minute;20 per hour")
password_change_limit = limiter.limit("5 per minute", deduct_when=_failed)
