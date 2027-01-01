"""Quick rounds: what is asked, when, and what an answer does."""

import random
from datetime import timedelta
from unittest.mock import patch

from app import surveys, taste
from app.auth import create_user_token
from app.extensions import db
from app.models import InteractionEvent, Survey, SurveyItem, SurveySetting, User, utc_now
from app.movie_service import movie_service
from tests.fake_catalog import sign_up
from tests.test_taste import AppTest


class SurveyTest(AppTest):
    def setUp(self):
        super().setUp()
        self.me = sign_up(self.client)
        self.user = User.query.one()
        self.user.created_at = utc_now() - timedelta(days=30)
        db.session.commit()

    def post(self, path, **body):
        return self.client.post(f"/user/surveys/{path}", headers=self.me, json=body)

    def round(self, style=None, **body):
        """Ask for a round, optionally of one style."""
        styles = {style: surveys.STYLES[style]} if style else surveys.STYLES
        with patch.object(surveys, "STYLES", styles):
            return self.post("next", **({"requested": True} | body)).json["survey"]

    def setting(self):
        return db.session.get(SurveySetting, self.user.id)


class StyleTests(SurveyTest):
    def build(self, style, seed=0):
        context = surveys.Context(taste.taste_of(self.user), random.Random(seed))
        return surveys.STYLES[style][1](context)

    def test_every_style_asks_five_new_questions_that_fit_a_stored_row(self):
        self.user.watched_movies = [10, 15, 20, 25, 30]
        db.session.commit()
        known = {*self.user.watched_movies, *self.user.favorite_movies}
        for style in surveys.STYLES:
            for seed in range(5):
                round_ = self.build(style, seed)
                self.assertEqual(len(round_.picks), 5, style)
                self.assertLessEqual(len(round_.title), 160)
                self.assertLessEqual(len(round_.intro), 300)
                if style == "versus":
                    self.assertTrue(all({p.tmdb_id, p.other_tmdb_id} <= known for p in round_.picks))
                else:
                    films = [pick.tmdb_id for pick in round_.picks]
                    self.assertEqual(len(set(films)), 5)
                    self.assertFalse(known & set(films), style)

    def test_franchise_round_leads_with_the_series_and_says_how_far_you_are(self):
        round_ = self.build("franchise")
        self.assertEqual({p.tmdb_id for p in round_.picks if p.source == "franchise"}, {11, 12})
        self.assertEqual(round_.title, "More from Saga")
        self.assertIn("2 of the 4 Saga films in our catalog", round_.intro)
        survey = self.round("franchise")
        self.assertEqual([item["extra"] for item in survey["items"]], [False] * 2 + [True] * 3)

    def test_a_directors_round_leaves_out_films_they_only_acted_in(self):
        self.user.watched_movies = [10, 15, 20]  # every fifth film has the same director
        db.session.commit()
        for film in (21, 22, 23):
            movie_service._credits[film]["cast"] = ["D. Rector"]
        for seed in range(5):
            round_ = self.build("person", seed)
            self.assertEqual(round_.title, "More by D. Rector")
            asked = {pick.tmdb_id for pick in round_.picks if pick.source == "person"}
            self.assertTrue(asked)
            self.assertEqual({film % 5 for film in asked}, {0})

    def test_styles_without_enough_history_step_aside(self):
        self.user.favorite_movies = [3]
        db.session.commit()
        for style in ("franchise", "decade", "person", "versus"):
            self.assertIsNone(self.build(style), style)
        self.assertIsNotNone(self.round())

    def test_a_style_does_not_come_twice_in_a_row(self):
        styles = [self.round()["style"] for _ in range(8)]
        self.assertTrue(all(a != b for a, b in zip(styles, styles[1:])))

    def test_a_new_style_needs_only_one_function(self):
        with patch.dict(surveys.STYLES, clear=True):
            @surveys.style("longest", weight=1)
            def longest(context):
                return surveys.Round("Long ones", "", context.sample(context.known, "longest"))
            survey = self.post("next", requested=True).json["survey"]
        self.assertEqual((survey["style"], len(survey["items"])), ("longest", 5))


class AnswerTests(SurveyTest):
    def answer(self, survey, position, response, **body):
        return self.post(f"{survey['id']}/answers", position=position, response=response, **body)

    def test_a_whole_round_is_stored_and_acted_on(self):
        survey = self.round("picks")
        films = [item["film"]["id"] for item in survey["items"]]
        self.post(f"{survey['id']}/start")
        self.answer(survey, 0, "seen", rating=5)
        self.answer(survey, 1, "seen", rating=1)
        self.answer(survey, 2, "not_seen")
        self.answer(survey, 3, "not_interested")
        self.assertEqual(self.answer(survey, 4, "skipped").json["status"], "completed")

        liked, rejected = taste.signals(self.user)
        self.assertIn(films[0], liked)
        self.assertEqual(rejected, {films[1], films[3]})
        self.assertEqual(self.user.watched_movies, films[:2])
        items = SurveyItem.query.order_by(SurveyItem.position).all()
        self.assertEqual([i.response for i in items],
                         ["seen", "seen", "not_seen", "not_interested", "skipped"])
        self.assertEqual([i.rating for i in items], [5, 1, None, None, None])
        self.assertTrue(all(i.shown_at and i.answered_at and i.source == "recommender"
                            and i.score is not None for i in items))
        self.assertEqual({(e.surface, e.position) for e in InteractionEvent.query},
                         {("survey", 0), ("survey", 1), ("survey", 3)})

    def test_a_choice_between_two_films_is_stored_and_changes_no_opinion(self):
        self.user.watched_movies = [10, 15, 20, 25, 30]
        db.session.commit()
        before = taste.signals(self.user)
        survey = self.round("versus")
        self.post(f"{survey['id']}/start")
        self.assertIsNotNone(survey["items"][0]["other"])
        self.assertEqual(self.answer(survey, 0, "seen").status_code, 400)
        self.assertEqual(self.answer(survey, 0, "second").status_code, 200)
        self.assertEqual(taste.signals(self.user), before)

    def test_answers_out_of_turn_or_out_of_range_change_nothing(self):
        survey = self.round("picks")
        self.assertEqual(self.answer(survey, 0, "seen").status_code, 409)  # not started
        self.post(f"{survey['id']}/start")
        for body, status in (
            ({"position": 1, "response": "seen"}, 409), ({"position": 7, "response": "seen"}, 409),
            ({"response": "seen"}, 409), ({"position": -1, "response": "seen"}, 400),
            ({"position": 0, "response": "maybe"}, 400), ({"position": 0, "response": ["seen"]}, 400),
            ({"position": 0}, 400), ({"position": 0, "response": "seen", "rating": 9}, 400),
            ({"position": 0, "response": "not_seen", "rating": 3}, 400),
        ):
            self.assertEqual(self.post(f"{survey['id']}/answers", **body).status_code, status, body)
        self.assertEqual(self.user.watched_movies, [])
        self.assertEqual(self.answer(survey, 0, "skipped").status_code, 200)
        self.assertEqual(self.answer(survey, 0, "seen").status_code, 409)  # only once

    def test_films_are_not_asked_about_again(self):
        survey = self.round("picks")
        self.post(f"{survey['id']}/start")
        for position in range(5):
            self.answer(survey, position, "not_seen")
        asked = {item["film"]["id"] for item in survey["items"]}
        for _ in range(4):
            again = {item["film"]["id"] for item in self.round("picks")["items"]}
            self.assertFalse(asked & again)


class ScheduleTests(SurveyTest):
    def auto(self):
        return self.post("next").json

    def test_one_automatic_round_then_a_long_break(self):
        self.assertIsNotNone(self.auto()["survey"])
        self.assertEqual(self.auto(), {"survey": None, "retryAfterSeconds": None})
        wait = self.setting().next_at - utc_now()
        self.assertTrue(timedelta(hours=19) < wait <= timedelta(hours=44))

    def test_each_refusal_makes_the_break_longer_until_something_is_answered(self):
        for days in (3, 7, 14, 14):
            survey = self.auto()["survey"]
            self.post(f"{survey['id']}/dismiss")
            self.assertAlmostEqual((self.setting().next_at - utc_now()) / timedelta(days=1), days, 1)
            self.setting().next_at = None
            db.session.commit()
        survey = self.auto()["survey"]
        self.post(f"{survey['id']}/start")
        self.post(f"{survey['id']}/answers", position=0, response="skipped")
        self.post(f"{survey['id']}/dismiss")
        self.assertEqual(self.setting().declined_in_a_row, 0)
        self.assertLess(self.setting().next_at - utc_now(), timedelta(days=2))

    def test_opting_out_stops_automatic_rounds_but_not_requested_ones(self):
        put = lambda value: self.client.put(
            "/user/surveys/settings", headers=self.me, json={"enabled": value})
        self.assertEqual(put("no").status_code, 400)
        put(False)
        self.assertIsNone(self.auto()["survey"])
        self.assertFalse(self.client.get("/user/taste", headers=self.me).json["surveysEnabled"])
        self.assertIsNotNone(self.round())
        self.assertFalse(self.setting().enabled)

    def test_a_new_account_is_left_alone_for_a_moment(self):
        self.user.created_at = utc_now()
        db.session.commit()
        # A token from before the account existed is refused, so sign in again.
        self.me = {"Authorization": f"Bearer {create_user_token(self.user)}"}
        reply = self.auto()
        self.assertIsNone(reply["survey"])
        self.assertTrue(0 < reply["retryAfterSeconds"] <= 120)

    def test_requested_rounds_are_capped_per_day(self):
        with patch.object(surveys, "REQUESTED_PER_DAY", 2):
            self.assertIsNotNone(self.round())
            self.assertIsNotNone(self.round())
            self.assertIsNone(self.round())

    def test_nothing_waits_for_models_that_are_still_loading(self):
        with patch.object(surveys, "recommender_state", lambda: "loading"), \
                patch.object(surveys, "rank_catalog", side_effect=AssertionError):
            self.assertEqual(self.auto(), {"survey": None, "retryAfterSeconds": 60})
        self.assertEqual(Survey.query.count(), 0)


