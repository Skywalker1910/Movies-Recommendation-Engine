"""Onboarding limits, likes and ratings, the taste card, badges, and who can see what."""

import json
import unittest
from unittest.mock import patch

from app import create_app, ml_service, taste
from app.extensions import bcrypt, db, limiter
from app.franchises import FranchiseIndex
from app.models import (
    TASTE_MODELS, AdminAccount, BadgeAward, InteractionEvent, MovieFeedback,
    RecommendationImpression, User,
)
from app.movie_service import movie_service
from app.admin_service import delete_user
from config import TestingConfig
from tests.fake_catalog import ACCOUNT, FAVORITES, install, series_rows, sign_up


class AppTest(unittest.TestCase):
    def setUp(self):
        install(self)
        self.app = create_app("testing")
        self.client = self.app.test_client()
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)

    def put(self, film, **body):
        return self.client.put(f"/user/feedback/{film}", headers=self.me, json=body)

    def state(self, film):
        return self.client.get(f"/user/feedback/{film}", headers=self.me).json


class OnboardingTests(AppTest):
    def _register(self, films, email="new@example.com"):
        return self.client.post("/auth/register", json={
            **ACCOUNT, "email": email, "favoriteMovies": films})

    def test_sign_up_needs_five_to_twenty_different_catalog_films(self):
        for films in ([], [1, 2, 3, 4], [1, 1, 2, 2, 3], list(range(1, 22)), [1, 2, 3, 4, 999]):
            response = self._register(films)
            self.assertEqual(response.status_code, 400, films)
            self.assertIn("favorite film", response.json["error"])
        self.assertEqual(User.query.count(), 0)
        self.assertEqual(self._register(list(range(1, 21))).status_code, 201)
        self.assertEqual(self._register(FAVORITES, "b@example.com").status_code, 201)

    def _account_with(self, films):
        me = sign_up(self.client)
        user = User.query.one()
        user.favorite_movies = films
        db.session.commit()
        return lambda new: self.client.put(
            "/user/profile", headers=me, json={"favoriteMovies": new}).status_code

    def test_an_older_account_with_few_favourites_keeps_working(self):
        save = self._account_with([1, 2])
        self.assertEqual(save([1, 3]), 200)        # swapping one is fine
        self.assertEqual(save([1, 3, 4]), 200)     # so is getting closer to five
        self.assertEqual(save([1, 3]), 400)        # but not going back
        self.assertEqual(save(FAVORITES), 200)
        self.assertEqual(save([1, 2, 3, 4]), 400)

    def test_an_older_account_with_many_favourites_can_only_shorten_the_list(self):
        save = self._account_with(list(range(1, 31)))
        self.assertEqual(save(list(range(1, 32))), 400)
        self.assertEqual(save(list(range(1, 30))), 200)

    def test_the_anonymous_preview_stays_small(self):
        with patch("app.recommendation_routes.get_recommendations", return_value=[]):
            for body, status in (
                ({"movieIds": [1]}, 200), ({"movieIds": [1, 2, 3, 4, 5]}, 200),
                ({"movieIds": [1, 2, 3, 4, 5, 6]}, 400), ({"genres": ["a"] * 7}, 400), ({}, 400),
            ):
                self.assertEqual(self.client.post("/movies/preview", json=body).status_code, status)


class FeedbackTests(AppTest):
    def setUp(self):
        super().setUp()
        self.me = sign_up(self.client)
        self.user = User.query.one()

    def test_like_and_unlike(self):
        self.assertTrue(self.put(20, liked=True).json["liked"])
        self.assertFalse(self.state(20)["watched"])
        self.put(20, liked=False)
        self.assertEqual(MovieFeedback.query.count(), 0)  # nothing said, nothing kept

    def test_rating_marks_as_watched_and_unwatching_removes_the_rating(self):
        state = self.put(20, rating=4).json
        self.assertEqual((state["watched"], state["rating"]), (True, 4))
        self.client.delete("/user/watch/20", headers=self.me)
        state = self.state(20)
        self.assertEqual((state["watched"], state["rating"]), (False, None))

    def test_the_latest_word_about_a_film_counts(self):
        self.put(20, liked=True)
        self.assertFalse(self.put(20, rating=2).json["liked"])
        self.assertIsNone(self.put(20, liked=True).json["rating"])
        self.assertFalse(self.put(20, notInterested=True).json["liked"])
        self.assertFalse(self.put(20, rating=5).json["notInterested"])

    def test_only_positive_films_count_as_liked(self):
        self.put(10, liked=True)
        for film, rating in ((11, 1), (12, 2), (13, 3), (14, 4), (15, 5)):
            self.put(film, rating=rating)
        self.put(16, notInterested=True)
        self.put(FAVORITES[0], rating=1)  # a favourite they went off
        liked, rejected = taste.signals(self.user)
        self.assertEqual(set(liked), {2, 3, 4, 5, 10, 14, 15})
        self.assertEqual(rejected, {1, 11, 12, 16})

    def test_rejected_films_stay_hidden_even_when_rewatching_is_on(self):
        self.put(11, rating=1)
        self.put(13, rating=3)
        self.user.include_watched = True
        db.session.commit()
        with patch.object(ml_service, "get_recommendations", return_value=[]) as recommend:
            self.client.get("/movies/recommendations", headers=self.me)
        self.assertEqual(recommend.call_args.kwargs["watched_tmdb_ids"], [11])

    def test_bad_input_is_refused(self):
        for body in ({}, {"liked": 1}, {"rating": 0}, {"rating": 6}, {"rating": 4.5},
                     {"rating": True}, {"liked": True, "rating": 5}, [],
                     {"liked": True, "surface": "elsewhere"}, {"liked": True, "position": 100},
                     {"liked": True, "position": "1"}):
            response = self.client.put("/user/feedback/20", headers=self.me, json=body)
            self.assertEqual(response.status_code, 400, body)
        for film in (0, 999, 2**40):
            self.assertEqual(self.put(film, liked=True).status_code, 400, film)
        self.assertEqual(self.client.get(f"/user/feedback/{2**70}", headers=self.me).status_code, 404)
        self.assertEqual(MovieFeedback.query.count() + InteractionEvent.query.count(), 0)

    def test_feedback_per_user_is_bounded(self):
        with patch.object(taste, "MAX_FEEDBACK", 2):
            codes = [self.put(film, liked=True).status_code for film in (20, 21, 22)]
            self.assertEqual(codes, [200, 200, 400])
            self.assertEqual(self.put(21, rating=5).status_code, 200)

    def test_what_happened_is_logged_with_its_place_and_the_log_is_bounded(self):
        self.put(20, liked=True, surface="recommended", position=3)
        self.put(20, liked=True, surface="recommended", position=3)  # no change, no entry
        event = InteractionEvent.query.one()
        self.assertEqual((event.action, event.tmdb_id, event.surface, event.position),
                         ("liked", 20, "recommended", 3))
        with patch.object(taste, "KEEP_EVENTS", 3):
            for film in range(21, 27):
                self.put(film, liked=True)
        self.assertEqual([e.tmdb_id for e in InteractionEvent.query.order_by("id")], [24, 25, 26])

    def test_only_films_opened_from_a_list_are_recorded(self):
        post = lambda **body: self.client.post("/user/events", headers=self.me, json=body).status_code
        self.assertEqual(post(action="opened", movieId=20, surface="hero", position=0), 204)
        self.assertEqual(post(action="opened", movieId=20), 400)
        self.assertEqual(post(action="typed", movieId=20, surface="hero"), 400)
        self.assertEqual(InteractionEvent.query.count(), 1)

    def test_shown_lists_are_recorded_once(self):
        films = [{"id": i, "scoreComponents": {"ease": 1}} for i in (30, 31)]
        get = lambda: self.client.get("/movies/recommendations?section=recommended", headers=self.me)
        with patch.object(ml_service, "get_recommendations", return_value=films):
            get(), get()
        row = RecommendationImpression.query.one()
        self.assertEqual((row.ranker, json.loads(row.tmdb_ids_json)), ("hybrid", [30, 31]))
        with patch.object(ml_service, "get_recommendations", return_value=films[:1]):
            get()
        self.assertEqual(RecommendationImpression.query.count(), 2)

    def test_recommendations_survive_a_failed_record(self):
        from sqlalchemy.exc import OperationalError
        busy = OperationalError("insert", {}, Exception("database is locked"))
        with patch.object(ml_service, "get_recommendations", return_value=[{"id": 30}]), \
                patch("app.recommendation_routes.record_impression", side_effect=busy):
            response = self.client.get("/movies/recommendations", headers=self.me)
        self.assertEqual((response.status_code, response.json), (200, [{"id": 30}]))


class CardAndBadgeTests(AppTest):
    def setUp(self):
        super().setUp()
        self.me = sign_up(self.client)
        self.user = User.query.one()

    def taste(self):
        return self.client.get("/user/taste", headers=self.me).json

    def badge(self, key):
        return next((b for b in self.taste()["badges"] if b["key"] == key), None)

    def watch(self, *films):
        for film in films:
            response = self.client.post("/user/watch", headers=self.me, json={"movieId": film})
        return response.json

    def test_counts_every_film_once(self):
        self.watch(5, 6)  # 5 is also a favourite
        card = self.taste()["card"]
        self.assertEqual((card["filmsWatched"], card["minutesWatched"], card["hoursWatched"]),
                         (6, 600, 10))

    def test_the_card_is_repeatable_and_explains_itself(self):
        self.watch(6, 9, 12, 15)  # comedies
        first, second = self.taste()["card"], self.taste()["card"]
        self.assertEqual(first, second)
        self.assertEqual(first["signatureGenre"], "Comedy")
        self.assertTrue(first["style"].endswith("Laugh Collector"))
        self.assertTrue(all(trait["why"] and 0 <= trait["value"] <= 100 for trait in first["traits"]))

    def test_disliked_films_do_not_shape_the_card(self):
        self.watch(6, 9, 12, 15)
        for film in (3, 6, 9, 12, 15):
            self.put(film, rating=1)
        self.assertNotEqual(self.taste()["card"]["signatureGenre"], "Comedy")

    def test_an_account_with_two_films_gets_no_card_yet(self):
        self.user.favorite_movies = [1, 2]
        db.session.commit()
        card = self.taste()["card"]
        self.assertEqual((card["ready"], card["needed"]), (False, 3))
        self.assertNotIn("style", card)

    def test_finishing_a_series_earns_its_badge_once(self):
        # The favourites include two of the four films.
        self.assertEqual(self.badge("series:7")["progress"], 2)
        self.watch(11)
        self.assertEqual([b["key"] for b in self.watch(12)["newBadges"]], ["series:7"])
        badge = self.badge("series:7")
        self.assertIsNotNone(badge["earnedAt"])
        self.assertEqual([f["id"] for f in badge["films"] if f["seen"]], [1, 2, 11, 12])
        self.assertEqual(self.watch(30)["newBadges"], [])

    def test_taking_films_back_takes_the_badge_back(self):
        self.watch(11, 12)
        self.client.delete("/user/watch/12", headers=self.me)
        self.assertIsNone(self.badge("series:7")["earnedAt"])

    def test_a_larger_catalog_does_not_take_badges_away(self):
        self.watch(11, 12)
        movie_service.franchises = FranchiseIndex.from_rows(series_rows([1, 2, 11, 12, 13]))
        badge = self.badge("series:7")
        self.assertEqual((badge["progress"], badge["target"]), (4, 5))
        self.assertIsNotNone(badge["earnedAt"])

    def test_a_missing_catalog_does_not_take_badges_away(self):
        self.watch(11, 12)
        before = BadgeAward.query.count()
        with patch.object(movie_service, "_by_id", {}):
            self.assertEqual(self.client.get("/user/taste", headers=self.me).status_code, 200)
        self.assertEqual(BadgeAward.query.count(), before)


class FranchiseTests(unittest.TestCase):
    def test_shorts_obscure_and_unreleased_films_are_not_needed(self):
        rows = series_rows([1, 2, 3, 4, 5, 6])
        rows[1]["runtime"], rows[2]["vote_count"], rows[3]["status"] = "12", "3", "Post Production"
        group = FranchiseIndex.from_rows(rows).groups["series:7"]
        self.assertEqual((group.name, group.genre, group.film_ids), ("Saga", "Fantasy", [1, 5, 6]))

    def test_two_films_are_not_a_series(self):
        self.assertEqual(FranchiseIndex.from_rows(series_rows([1, 2])).groups, {})

    def test_studio_sets_use_the_company_credit(self):
        rows = series_rows([1, 2, 3], company="Marvel Studios", votes="5000")
        rows += series_rows([4], company="Marvel Studios", votes="80")  # a home-video spin-off
        index = FranchiseIndex.from_rows(rows)
        self.assertEqual(index.groups["studio:marvel-studios"].film_ids, [1, 2, 3])
        self.assertEqual(index.of(4), ["series:7"])

    def test_damaged_rows_are_skipped(self):
        rows = series_rows([1, 2, 3])
        broken = dict(rows[0], id="1997-08-20", belongs_to_collection="{'id': 7")
        self.assertEqual(len(FranchiseIndex.from_rows([broken, *rows]).groups), 1)


class OwnershipTests(AppTest):
    def setUp(self):
        super().setUp()
        self.me = sign_up(self.client)
        self.other = sign_up(self.client, "b@example.com")

    def _fill(self, headers):
        self.client.put("/user/feedback/20", headers=headers, json={"rating": 5})
        survey = self.client.post("/user/surveys/next", headers=headers,
                                  json={"requested": True}).json["survey"]
        with patch.object(ml_service, "get_recommendations", return_value=[{"id": 30}]):
            self.client.get("/movies/recommendations", headers=headers)
        return survey["id"]

    def _rows(self, user_id):
        return [model.query.filter_by(user_id=user_id).count() for model in TASTE_MODELS]

    def test_every_route_needs_a_session(self):
        calls = [("get", "/user/taste"), ("delete", "/user/taste"), ("get", "/user/feedback/1"),
                 ("put", "/user/feedback/1"), ("post", "/user/events"),
                 ("put", "/user/surveys/settings"), ("post", "/user/surveys/next"),
                 ("post", "/user/surveys/1/start"), ("post", "/user/surveys/1/answers"),
                 ("post", "/user/surveys/1/dismiss")]
        listed = {rule.rule for rule in self.app.url_map.iter_rules()
                  if rule.endpoint.startswith("taste.")}
        self.assertEqual(len(listed), len({path for _, path in calls}))  # none forgotten here
        for method, path in calls:
            self.assertEqual(getattr(self.client, method)(path, json={}).status_code, 401, path)

    def test_nobody_reaches_another_users_data(self):
        survey = self._fill(self.me)
        for action in ("start", "answers", "dismiss"):
            response = self.client.post(f"/user/surveys/{survey}/{action}", headers=self.other,
                                        json={"position": 0, "response": "seen"})
            self.assertEqual(response.status_code, 404)
        seen = self.client.get("/user/feedback/20", headers=self.other).json
        self.assertEqual((seen["rating"], seen["watched"]), (None, False))

    def test_erasing_touches_only_your_own_rows_and_keeps_the_opt_out(self):
        self._fill(self.me), self._fill(self.other)
        self.client.put("/user/surveys/settings", headers=self.me, json={"enabled": False})
        self.assertEqual(self.client.delete("/user/taste", headers=self.me).status_code, 200)
        self.assertEqual(sum(self._rows(1)), 1)
        self.assertFalse(self.client.get("/user/taste", headers=self.me).json["surveysEnabled"])
        self.assertTrue(all(self._rows(2)))
        self.assertIn(20, User.query.first().watched_movies)

    def test_deleting_a_user_leaves_nothing_behind(self):
        self._fill(self.me), self._fill(self.other)
        self.assertTrue(all(self._rows(1)))
        db.session.delete(db.session.get(User, 1))
        db.session.commit()
        self.assertEqual(sum(self._rows(1)), 0)
        self.assertTrue(all(self._rows(2)))

    def test_an_administrator_can_delete_a_user(self):
        self._fill(self.other)
        db.session.add(AdminAccount(
            email="admin@example.com", display_name="Admin",
            password_hash=bcrypt.generate_password_hash("Admin-Password-1").decode()))
        db.session.commit()
        token = self.client.post("/admin/auth/login", json={
            "email": "admin@example.com", "password": "Admin-Password-1"}).json["token"]
        admin = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.client.delete("/admin/users/2", headers=self.me).status_code, 401)
        self.assertEqual(self.client.delete("/admin/users/2", headers=admin).status_code, 200)
        self.assertEqual(self.client.delete("/admin/users/2", headers=admin).status_code, 404)
        self.assertEqual(sum(self._rows(2)), 0)
        self.assertEqual(self.client.get("/user/taste", headers=self.other).status_code, 401)
        newest = self.client.get("/admin/audit-log", headers=admin).json[0]
        self.assertEqual((newest["action"], newest["details"]), ("user.deleted", {"userId": 2}))

    def test_a_deleted_users_token_does_not_open_the_next_account(self):
        delete_user(db.session.get(User, 2))
        db.session.commit()
        newcomer = sign_up(self.client, "c@example.com")
        self.assertEqual(User.query.order_by(User.id.desc()).first().id, 2)  # ID reused
        self.assertEqual(self.client.get("/auth/me", headers=self.other).status_code, 401)
        self.assertEqual(self.client.get("/auth/me", headers=newcomer).status_code, 200)

    def test_a_reused_id_does_not_inherit_old_rows(self):
        self._fill(self.other)
        db.session.execute(db.text("DELETE FROM users WHERE id = 2"))  # past the ORM
        db.session.commit()
        sign_up(self.client, "c@example.com")
        self.assertEqual(User.query.order_by(User.id.desc()).first().id, 2)
        self.assertEqual(sum(self._rows(2)), 0)


class RateLimitTests(unittest.TestCase):
    def test_writes_and_rounds_are_limited(self):
        install(self)
        with patch.object(TestingConfig, "RATELIMIT_ENABLED", True):
            client = create_app("testing").test_client()
        self.addCleanup(limiter.reset)
        limiter.reset()
        me = sign_up(client)
        codes = [client.put("/user/feedback/20", headers=me, json={"liked": True}).status_code
                 for _ in range(61)]
        self.assertEqual((codes[59], codes[60]), (200, 429))
        codes = [client.post("/user/surveys/next", headers=me, json={}).status_code
                 for _ in range(11)]
        self.assertEqual((codes[9], codes[10]), (200, 429))


if __name__ == "__main__":
    unittest.main()
