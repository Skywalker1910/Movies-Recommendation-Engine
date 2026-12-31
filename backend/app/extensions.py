"""
Shared Flask extension singletons.

Defined here (not in __init__.py) to break circular import chains:
  models.py imports db  →  auth.py imports db + models  →  __init__.py imports all
"""
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from flask_bcrypt import Bcrypt
from flask import request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

db = SQLAlchemy()
jwt = JWTManager()
bcrypt = Bcrypt()

# Per client IP. Counters live in memory, which is correct for one worker process.
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["300 per minute"],
    default_limits_exempt_when=lambda: request.method == "OPTIONS",
)
