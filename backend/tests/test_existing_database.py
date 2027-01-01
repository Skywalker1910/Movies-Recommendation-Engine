"""The live database has no migrations: new code has to start on an old file."""

import pathlib
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
from app.extensions import db
from app.models import TASTE_MODELS, User
from config import TestingConfig
from tests.fake_catalog import install

# The users table as it was before the taste tables existed.
OLD_USERS = """
CREATE TABLE users (
    id INTEGER NOT NULL PRIMARY KEY, first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL, email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL, favorite_genres TEXT, favorite_movies TEXT,
    watched_movies TEXT, include_watched BOOLEAN, watching_frequency VARCHAR(50),
    preferred_languages TEXT, movielens_user_id INTEGER, created_at DATETIME, updated_at DATETIME
)"""


class ExistingDatabaseTests(unittest.TestCase):
    def test_an_old_database_gets_the_new_tables_and_keeps_its_users(self):
        install(self)
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "old.sqlite").as_posix()
            old = sqlite3.connect(path)
            old.execute(OLD_USERS)
            columns = [row[1] for row in old.execute("PRAGMA table_info(users)")]
            old.execute(
                "INSERT INTO users (first_name, last_name, email, password_hash, favorite_movies,"
                " watched_movies) VALUES ('Old', 'User', 'old@example.com', 'x', '[1, 2]', '[11]')")
            old.commit()
            old.close()

            for _ in range(2):  # the second start finds its own tables
                with patch.object(TestingConfig, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{path}"):
                    app = create_app("testing")
                with app.app_context():
                    try:
                        self._check(app, columns)
                    finally:
                        db.session.remove()
                        db.engine.dispose()

    def _check(self, app, columns):
        from app.auth import create_user_token

        names = [c["name"] for c in db.inspect(db.engine).get_columns("users")]
        self.assertEqual(names, columns)
        for model in TASTE_MODELS:
            model.query.count()
        user = User.query.one()
        self.assertEqual((user.favorite_movies, user.watched_movies), ([1, 2], [11]))
        client, headers = app.test_client(), {"Authorization": f"Bearer {create_user_token(user)}"}
        self.assertEqual(client.get("/user/taste", headers=headers).json["card"]["filmsWatched"], 3)
        self.assertEqual(client.put("/user/feedback/20", headers=headers,
                                    json={"liked": True}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
