"""Create varied demo accounts in the local development database.

These accounts exercise onboarding and cold-start recommendations. They do not
add MovieLens ratings or alter the trained collaborative models.
"""

import os
import secrets
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# Always use the local Flask development database, regardless of shell settings.
os.environ["DATABASE_URL"] = "sqlite:///movie_db.sqlite"

from app import create_app  # noqa: E402
from app.extensions import bcrypt, db  # noqa: E402
from app.models import User  # noqa: E402


PROFILES = [
    ("Avery", "Science Fiction", ["Science Fiction", "Adventure"], [27205, 157336, 603], [155, 348], ["en"]),
    ("Jordan", "Crime Drama", ["Crime", "Drama"], [238, 680, 550], [278, 155], ["en"]),
    ("Morgan", "Family Animation", ["Animation", "Family", "Comedy"], [862, 508442, 129], [105], ["en", "ja"]),
    ("Taylor", "Horror Thriller", ["Horror", "Thriller"], [348, 694, 539], [550], ["en"]),
    ("Riley", "World Cinema", ["Drama", "Romance"], [496243, 194, 372058], [597], ["ko", "fr", "ja"]),
    ("Casey", "Action Adventure", ["Action", "Adventure"], [76341, 98, 24428], [299534], ["en"]),
]


def main():
    app = create_app("development")
    password = os.environ.get("DEMO_USER_PASSWORD") or secrets.token_urlsafe(18)
    created = []
    with app.app_context():
        database = Path(db.engine.url.database).resolve()
        if db.engine.url.get_backend_name() != "sqlite" or not database.is_relative_to(ROOT):
            raise RuntimeError("Demo users can only be created in this repository's SQLite database")
        for first_name, label, genres, favorites, watched, languages in PROFILES:
            email = f"demo.{first_name.lower()}@example.invalid"
            if User.query.filter_by(email=email).first():
                continue
            user = User(
                first_name=first_name,
                last_name=label,
                email=email,
                password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
            )
            user.favorite_genres = genres
            user.favorite_movies = favorites
            user.watched_movies = watched
            user.preferred_languages = languages
            db.session.add(user)
            created.append(email)
        db.session.commit()

    print(f"Created {len(created)} local demo accounts.")
    if created:
        print("Accounts:", ", ".join(created))
        print("Password for newly created accounts:", password)


if __name__ == "__main__":
    main()
