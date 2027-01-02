"""Regression tests for request limits, rate limiting, locking and language filtering."""

import threading
import time
import unittest
from unittest.mock import patch

import pandas as pd
import numpy as np
import scipy.sparse as sp
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize

from app import create_app, ml_service
from app.extensions import db, limiter
from app.movie_service import MovieService, movie_service
from config import TestingConfig


def _catalog(rows):
    """Put a tiny catalog into the shared movie service and return a restorer."""
    saved = dict(movie_service.__dict__)
    frame = pd.DataFrame(rows)
    movie_service.df = frame
    movie_service._by_id = {int(r["id"]): r for r in frame.to_dict("records")}
    movie_service._credits = {}
    movie_service._ready = True

    def restore():
        movie_service.__dict__.clear()
        movie_service.__dict__.update(saved)

    return restore


class RequestLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app("testing")
        cls.client = cls.app.test_client()

    def test_list_endpoints_clamp_the_limit_into_range(self):
        with patch.object(movie_service, "search", return_value=[]) as search, \
                patch.object(movie_service, "get_trending", return_value=[]) as trending:
            for raw, expected in (("-1", 1), ("0", 1), ("999999", 50), ("abc", 10)):
                self.client.get(f"/movies/search?q=a&limit={raw}")
                self.assertEqual(search.call_args.kwargs["limit"], expected, raw)
            for raw, expected in (("-1", 1), ("999999", 100)):
                self.client.get(f"/movies/trending?limit={raw}")
                self.assertEqual(trending.call_args.kwargs["limit"], expected, raw)

    def test_search_text_is_bounded(self):
        with patch.object(movie_service, "search", return_value=[]) as search:
            self.client.get("/movies/search?q=" + "a" * 5000)
        self.assertEqual(len(search.call_args.args[0]), 100)


class RateLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(TestingConfig, "RATELIMIT_ENABLED", True), \
                patch.object(TestingConfig, "TRUSTED_PROXY_COUNT", 1):
            cls.app = create_app("testing")

    def setUp(self):
        limiter.reset()
        with self.app.app_context():
            db.drop_all()
            db.create_all()
        self.client = self.app.test_client()

    def _login(self, email, address, path="/auth/login"):
        return self.client.post(
            path, json={"email": email, "password": "wrong-password"},
            headers={"X-Forwarded-For": address},
        )

    def test_repeated_failed_logins_are_blocked_per_address(self):
        codes = [self._login(f"u{i}@example.com", "203.0.113.5").status_code for i in range(11)]
        self.assertEqual(codes, [401] * 10 + [429])
        self.assertIn("error", self._login("x@example.com", "203.0.113.5").json)
        # A different visitor behind the same proxy is not affected.
        self.assertEqual(self._login("u0@example.com", "203.0.113.6").status_code, 401)

    def test_admin_login_is_limited(self):
        codes = [self._login(f"a{i}@example.com", "203.0.113.7", "/admin/auth/login").status_code
                 for i in range(11)]
        self.assertEqual(codes[-1], 429)

    def test_guessing_one_account_from_many_addresses_is_blocked(self):
        codes = [self._login("victim@example.com", f"198.51.100.{i}").status_code
                 for i in range(31)]
        self.assertEqual(codes, [401] * 30 + [429])

    def test_successful_logins_do_not_count(self):
        user = {"firstName": "A", "lastName": "B", "email": "ok@example.com",
                "password": "Password123!",
                "favoriteMovies": [862, 603, 155, 550, 13]}
        self.assertEqual(self.client.post("/auth/register", json=user).status_code, 201)
        codes = {self.client.post("/auth/login", json=user).status_code for _ in range(15)}
        self.assertEqual(codes, {200})

    def test_health_is_never_limited(self):
        codes = {self.client.get("/health").status_code for _ in range(310)}
        self.assertEqual(codes, {200})


class ConcurrentLoadTests(unittest.TestCase):
    def test_models_and_catalog_load_once_across_threads(self):
        calls = []

        def slow_models():
            calls.append("models")
            time.sleep(0.05)
            ml_service._cache.update(loaded=True, art={})
            return {}

        def slow_catalog():
            calls.append("catalog")
            time.sleep(0.05)
            service._ready = True

        service = object.__new__(MovieService)
        service._ready = False
        with patch.dict(ml_service._cache, {"loaded": False, "art": None}), \
                patch.object(ml_service, "_load_artifacts", slow_models), \
                patch.object(service, "_load_catalog", slow_catalog):
            threads = [threading.Thread(target=f) for f in [ml_service._load, service._load] * 4]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(sorted(calls), ["catalog", "models"])


class ScoringTests(unittest.TestCase):
    def setUp(self):
        texts = [[3, 1, 0, 0], [2, 2, 0, 1], [0, 0, 4, 1], [1, 0, 1, 3], [0, 3, 1, 0]]
        titles = [f"Film {i}" for i in range(5)]
        self.addCleanup(_catalog([
            {"id": 100 + i, "title": titles[i], "genres_list": [], "vote_average": 7,
             "vote_count": 10, "original_language": lang}
            for i, lang in enumerate(["en", "fr", "en", None, "ja"])
        ]))
        self.art = {
            "tfidf": normalize(sp.csr_matrix(texts, dtype=float)),
            "content_ids": np.array([100 + i for i in range(5)]),
            "content_row": {100 + i: i for i in range(5)},
            "movie2tmdb": {i: 100 + i for i in range(5)},
        }

    def test_content_score_matches_the_mean_of_cosine_similarities(self):
        favourites, candidates = [100, 102, 104], [1, 3]
        tfidf = self.art["tfidf"]
        mean = sum(cosine_similarity(tfidf[i], tfidf).ravel() for i in (0, 2, 4)) / 3
        expected = ml_service._minmax({mid: float(mean[mid]) for mid in candidates})
        actual = ml_service._score_content(favourites, candidates, self.art)
        for mid in candidates:
            self.assertAlmostEqual(actual[mid], expected[mid])

    def test_language_filter_keeps_only_chosen_languages(self):
        mids = [0, 1, 2, 3, 4]
        self.assertEqual(ml_service._filter_by_language(mids, ["fr"], self.art), [1])
        # A movie with no recorded language counts as English.
        self.assertEqual(ml_service._filter_by_language(mids, ["en"], self.art), [0, 2, 3])
        self.assertEqual(movie_service.get_by_id(101, enrich=False)["original_language"], "fr")

    def test_favourites_row_respects_language(self):
        with patch.object(ml_service, "_load", return_value=self.art), \
                patch.object(movie_service, "_tmdb") as tmdb:
            tmdb.configured = False
            result = ml_service._recs_by_favorites([100], [], 5, preferred_languages=["ja"])
        self.assertEqual([movie["id"] for movie in result], [104])


class LogoutTests(unittest.TestCase):
    def test_logout_ends_the_session_and_a_new_login_works(self):
        client = create_app("testing").test_client()
        user = {"firstName": "A", "lastName": "B", "email": "out@example.com",
                "password": "Password123!",
                "favoriteMovies": [862, 603, 155, 550, 13]}
        first = client.post("/auth/register", json=user).json["token"]
        header = lambda token: {"Authorization": f"Bearer {token}"}
        self.assertEqual(client.get("/auth/me", headers=header(first)).status_code, 200)
        self.assertEqual(client.post("/auth/logout", headers=header(first)).status_code, 200)
        self.assertEqual(client.get("/auth/me", headers=header(first)).status_code, 401)
        second = client.post("/auth/login", json=user).json["token"]
        self.assertEqual(client.get("/auth/me", headers=header(second)).status_code, 200)

    def test_logout_needs_a_token(self):
        client = create_app("testing").test_client()
        self.assertEqual(client.post("/auth/logout").status_code, 401)
