"""The EASE + Mult-VAE hybrid: scoring, filtering and when it is used."""

import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import scipy.sparse as sp

from app import create_app, ml_service, taste
from app.extensions import db
from app.hybrid import FORMAT_VERSION, HybridModel
from app.models import User
from app.movie_service import movie_service

# Five films. Liking film 0 speaks for 1 (strongly) and 2; liking 3 speaks for 4.
FILMS = [
    (100, "Seed", "en", ["Action"]),
    (101, "Close Match", "en", ["Drama"]),
    (102, "Weak Match", "fr", ["Comedy"]),
    (103, "Other Seed", "en", ["Horror"]),
    (104, "Other Match", "ja", ["Horror"]),
]
MOVIE_IDS = [10, 11, 12, 13, 14]


def _arrays(format_version=FORMAT_VERSION):
    ease = sp.csr_matrix(np.array([
        [0, 1.0, 0.5, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 0, 0, 0, 1.0],
        [0, 0, 0, 0, 0],
    ], dtype=np.float32))
    return {
        "meta": np.array(json.dumps({"format": format_version})),
        "movie_ids": np.array(MOVIE_IDS),
        "ease_data": ease.data, "ease_indices": ease.indices, "ease_indptr": ease.indptr,
        "enc_w": np.zeros((5, 3), np.float16), "enc_b": np.zeros(3, np.float32),
        "mu_w": np.zeros((3, 2), np.float16), "mu_b": np.zeros(2, np.float32),
        "dec_w": np.zeros((2, 3), np.float16), "dec_b": np.zeros(3, np.float32),
        "out_w": np.zeros((3, 5), np.float16), "out_b": np.zeros(5, np.float32),
        "recent": np.zeros(5, np.float32),
        "weights": np.array([1.0, 0.1], np.float32),
    }


class HybridModelTests(unittest.TestCase):
    def test_a_saved_model_loads_without_pickle_and_ranks_co_liked_films_first(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "hybrid_model.npz"
            np.savez(path, **_arrays())
            model = HybridModel.load(path)
        liked = model.rows_for([10, 10, 999])
        self.assertEqual(liked.tolist(), [0])
        total, parts = model.score(liked)
        self.assertEqual(np.argsort(-total)[:2].tolist(), [1, 2])
        self.assertEqual(set(parts), {"ease", "multVae", "recency"})
        self.assertEqual(model.because_of(liked, 1), 0)
        self.assertIsNone(model.because_of(liked, 4))

    def test_network_output_matches_a_direct_calculation(self):
        rng = np.random.default_rng(0)
        arrays = _arrays()
        for name in ("enc_w", "enc_b", "mu_w", "mu_b", "dec_w", "dec_b", "out_w", "out_b"):
            arrays[name] = rng.normal(size=arrays[name].shape).astype(np.float32)
        model = HybridModel(arrays)
        x = np.zeros(5, np.float32)
        x[[0, 3]] = 1 / np.sqrt(2)
        n = model.net
        latent = np.tanh(x @ n["enc_w"] + n["enc_b"]) @ n["mu_w"] + n["mu_b"]
        expected = np.tanh(latent @ n["dec_w"] + n["dec_b"]) @ n["out_w"] + n["out_b"]
        np.testing.assert_allclose(model._vae(np.array([0, 3])), expected, rtol=1e-5)

    def test_unknown_format_and_empty_input_are_refused(self):
        with self.assertRaises(ValueError):
            HybridModel(_arrays(format_version=99))
        with self.assertRaises(ValueError):
            HybridModel(_arrays()).score(np.array([], dtype=int))


class HybridRankingTests(unittest.TestCase):
    def setUp(self):
        saved = dict(movie_service.__dict__)

        def restore():
            movie_service.__dict__.clear()
            movie_service.__dict__.update(saved)

        self.addCleanup(restore)
        rows = [{"id": tmdb, "title": title, "original_language": language,
                 "genres_list": genres, "vote_average": 7, "vote_count": 10}
                for tmdb, title, language, genres in FILMS]
        movie_service.df = pd.DataFrame(rows)
        movie_service._by_id = {row["id"]: row for row in rows}
        movie_service._credits = {}
        movie_service._ready = True
        tmdb = patch.object(movie_service, "_tmdb")
        tmdb.start().configured = False
        self.addCleanup(tmdb.stop)

        model = HybridModel(_arrays())
        movie2tmdb = dict(zip(MOVIE_IDS, (film[0] for film in FILMS)))
        self.art = {
            "hybrid": model,
            "hybrid_films": ml_service._catalog_facts(model, movie2tmdb),
            "movie2tmdb": movie2tmdb,
            "tmdb2movie": {t: m for m, t in movie2tmdb.items()},
        }

    def _recommend(self, **kwargs):
        with patch.object(ml_service, "_load", return_value=self.art), \
                patch.object(ml_service, "_serving_config",
                             return_value={"genreBoost": 0.25, "candidatePoolSize": 50}):
            return ml_service.get_recommendations(n=3, **kwargs)

    def test_new_users_get_the_hybrid_with_a_reason_and_no_known_films(self):
        result = self._recommend(favorite_movie_tmdb_ids=[100], watched_tmdb_ids=[103])
        self.assertEqual([film["id"] for film in result], [101, 102, 104])
        self.assertEqual(result[0]["reason"], "Because you liked Seed")
        self.assertEqual(result[2]["reason"], "Popular with other viewers")
        self.assertIn("ease", result[0]["scoreComponents"])

    def test_language_choice_is_applied_before_the_top_n(self):
        result = self._recommend(favorite_movie_tmdb_ids=[100], preferred_languages=["ja"])
        self.assertEqual([film["id"] for film in result], [104])

    def test_a_language_no_film_has_is_ignored(self):
        result = self._recommend(favorite_movie_tmdb_ids=[100], preferred_languages=["xx"])
        self.assertEqual(result[0]["id"], 101)

    def test_genre_choice_adds_to_the_score(self):
        result = self._recommend(favorite_movie_tmdb_ids=[100], watched_tmdb_ids=[103],
                                 favorite_genres=["Horror"])
        components = {film["id"]: film["scoreComponents"]["genre"] for film in result}
        self.assertEqual(components[104], 0.25)
        self.assertEqual(components[101], 0.0)

    def test_likes_and_ratings_of_a_user_change_the_ranking(self):
        """A like moves the real ranking; a low rating takes the film out of it."""
        loaded = patch.object(ml_service, "_load", return_value=self.art)
        loaded.start()
        self.addCleanup(loaded.stop)
        with create_app("testing").app_context():
            user = User(first_name="A", last_name="B", email="h@example.com", password_hash="x")
            user.favorite_movies, user.preferred_languages = [100], []
            db.session.add(user)
            db.session.commit()
            picks = lambda: taste.recommend_for(user, 5)
            order = lambda: [film["id"] for film in picks()]
            self.assertEqual(order(), [101, 102, 103, 104])
            taste.set_liked(user, 103, True)  # speaks for film 104
            self.assertEqual(order(), [101, 104, 102])
            self.assertEqual(picks()[1]["reason"], "Because you liked Other Seed")
            taste.set_rating(user, 103, 1)
            self.assertEqual(order(), [101, 102, 104])
            taste.set_rating(user, 103, 5)
            self.assertEqual(order(), [101, 104, 102])

    def test_any_language_at_sign_up_or_in_the_profile_removes_the_filter(self):
        loaded = patch.object(ml_service, "_load", return_value=self.art)
        loaded.start()
        self.addCleanup(loaded.stop)
        app = create_app("testing")
        client = app.test_client()

        def sign_up(email, **choice):
            films = patch("app.auth.check_favorites", return_value=None)
            with films:
                response = client.post("/auth/register", json={
                    "firstName": "A", "lastName": "B", "email": email,
                    "password": "Password123!", "favoriteMovies": [100], **choice})
            self.assertEqual(response.status_code, 201, response.json)
            return {"Authorization": f"Bearer {response.json['token']}"}

        def profile(me):
            return client.get("/user/profile", headers=me).json["preferredLanguages"]

        def films(me):
            result = client.get("/movies/recommendations?section=recommended", headers=me).json
            return {film["id"] for film in result}

        with app.app_context():
            anywhere = sign_up("any@example.com", preferredLanguages=[])
            self.assertEqual(profile(anywhere), [])
            self.assertEqual(films(anywhere), {101, 102, 103, 104})

            english = sign_up("en@example.com", preferredLanguages=["en"])
            self.assertEqual(films(english), {101, 103})
            response = client.put("/user/profile", headers=english, json={"preferredLanguages": []})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(profile(english), [])
            self.assertEqual(films(english), {101, 102, 103, 104})

            # Older clients that send no choice still get the stored default.
            self.assertEqual(profile(sign_up("old@example.com")), ["en"])

    def test_linked_accounts_and_unknown_films_do_not_use_the_hybrid(self):
        with patch.object(ml_service, "_hybrid_ranked") as hybrid, \
                patch.object(ml_service, "_diversified_candidate_pool", return_value=[]), \
                patch.object(movie_service, "get_trending", return_value=[]):
            self._recommend(favorite_movie_tmdb_ids=[100], movielens_user_id=7)
            self._recommend(favorite_movie_tmdb_ids=[555])
        hybrid.assert_not_called()


if __name__ == "__main__":
    unittest.main()
