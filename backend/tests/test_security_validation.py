"""Regression tests for malformed requests and production signing keys."""

import unittest

from flask import Flask

from app import create_app
from app.extensions import db
from app.models import User
from config import validate_production_secrets


class InputValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app("testing")

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.engine.dispose()

    def setUp(self):
        with self.app.app_context():
            db.drop_all()
            db.create_all()
        self.client = self.app.test_client()
        response = self.client.post("/auth/register", json={
            "firstName": "Test", "lastName": "User",
            "email": "security@example.com", "password": "Password123!",
            "favoriteMovies": [862, 603, 155, 550, 13],
        })
        self.assertEqual(response.status_code, 201)
        self.headers = {"Authorization": f"Bearer {response.json['token']}"}

    def test_profile_rejects_malformed_fields_without_partial_update(self):
        response = self.client.put("/user/profile", headers=self.headers, json={
            "firstName": "Changed", "favoriteMovies": [{"id": 550}],
        })
        self.assertEqual(response.status_code, 400)
        profile = self.client.get("/user/profile", headers=self.headers).json
        self.assertEqual(profile["firstName"], "Test")
        self.assertEqual(profile["favoriteMovies"], [862, 603, 155, 550, 13])

    def test_public_endpoints_reject_bad_payloads(self):
        self.assertEqual(self.client.post("/movies/batch", json={"ids": "550"}).status_code, 400)
        self.assertEqual(self.client.post("/movies/preview", json={"movieIds": ["bad"]}).status_code, 400)
        self.assertEqual(self.client.post("/auth/register", json={"firstName": []}).status_code, 400)
        self.assertEqual(self.client.post("/auth/login", json=["bad"]).status_code, 400)
        self.assertEqual(self.client.post("/user/watch", headers=self.headers, json={"movieId": {"id": 550}}).status_code, 400)

    def test_admin_auth_rejects_malformed_payloads(self):
        self.assertEqual(self.client.post("/admin/auth/login", json=["bad"]).status_code, 400)
        self.assertEqual(self.client.post("/admin/auth/login", json={"email": "admin@example.com", "password": []}).status_code, 400)
        self.assertEqual(self.client.post("/admin/auth/reset-password", json=["bad"]).status_code, 400)
        self.assertEqual(self.client.post("/admin/auth/reset-password", json={"token": [], "newPassword": "Password12345!"}).status_code, 400)

    def test_user_token_cannot_access_admin_routes(self):
        self.assertEqual(self.client.get("/admin/summary", headers=self.headers).status_code, 401)
        self.assertEqual(self.client.get("/admin/summary").status_code, 401)
        self.assertEqual(self.client.get("/user/profile").status_code, 401)

    def test_request_size_cap(self):
        response = self.client.put("/user/profile", headers=self.headers,
                                   json={"firstName": "A" * 70000})
        self.assertEqual(response.status_code, 413)

    def test_watched_movies_have_a_server_side_limit(self):
        with self.app.app_context():
            user = User.query.filter_by(email="security@example.com").first()
            user.watched_movies = list(range(1, 1001))
            db.session.commit()
        response = self.client.post("/user/watch", headers=self.headers,
                                    json={"movieId": 1001})
        self.assertEqual(response.status_code, 400)

    def test_production_requires_independent_random_keys(self):
        app = Flask(__name__)
        app.config.update(SECRET_KEY="x" * 40, JWT_SECRET_KEY="y" * 40,
                          ADMIN_JWT_SECRET_KEY="z" * 40)
        validate_production_secrets(app)
        app.config["ADMIN_JWT_SECRET_KEY"] = "y" * 40
        with self.assertRaises(RuntimeError):
            validate_production_secrets(app)
        app.config["ADMIN_JWT_SECRET_KEY"] = "admin-jwt-dev-secret-CHANGE-IN-PROD"
        with self.assertRaises(RuntimeError):
            validate_production_secrets(app)


if __name__ == "__main__":
    unittest.main()
