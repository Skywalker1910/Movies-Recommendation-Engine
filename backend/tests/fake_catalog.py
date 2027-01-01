"""A small catalog, so tests need neither the dataset nor the models."""

from unittest.mock import patch

import pandas as pd

from app import surveys
from app.franchises import FranchiseIndex
from app.movie_service import movie_service

FAVORITES = [1, 2, 3, 4, 5]
ACCOUNT = {"firstName": "A", "lastName": "B", "password": "Password123!",
           "favoriteMovies": FAVORITES}


def _film(film_id, **changes):
    """Films 1-60: three genres, decades from the 1980s on, and a series of 1, 2, 11 and 12."""
    return {
        "id": film_id, "title": f"Film {film_id}",
        "genres_list": [["Comedy"], ["Drama"], ["Horror", "Drama"]][film_id % 3],
        "year": 1980 + film_id, "runtime": 100, "vote_average": 7, "vote_count": 1000,
        "original_language": "en", **changes,
    }


def series_rows(ids, name="Saga", key=7, votes="1000", company=""):
    return [{
        "id": str(i), "belongs_to_collection": str({"id": key, "name": f"{name} Collection"}),
        "production_companies": str([{"name": company}]) if company else "[]",
        "genres": "[{'id': 1, 'name': 'Fantasy'}]", "status": "Released",
        "release_date": f"{1980 + i}-01-01", "runtime": "100", "vote_count": votes,
    } for i in ids]


def install(test, films=None, groups=None):
    """Put the catalog in place for one test and make films rank by their ID."""
    saved = dict(movie_service.__dict__)

    def restore():
        movie_service.__dict__.clear()
        movie_service.__dict__.update(saved)

    test.addCleanup(restore)
    rows = films or [_film(i) for i in range(1, 61)]
    movie_service.df = pd.DataFrame(rows)
    movie_service._by_id = {row["id"]: row for row in rows}
    movie_service._credits = {
        row["id"]: {"director": "D. Rector" if row["id"] % 5 == 0 else None, "cast": []}
        for row in rows
    }
    movie_service.franchises = FranchiseIndex.from_rows(
        series_rows([1, 2, 11, 12]) if groups is None else groups)
    movie_service._ready = True
    for target, name, value in (
        (movie_service, "_tmdb", None),
        (surveys, "recommender_state", lambda: "hybrid"),
        (surveys, "rank_catalog",
         lambda liked: [(row["id"], 1 - row["id"] / 100) for row in rows]),
    ):
        patcher = patch.object(target, name, value) if value else patch.object(target, name)
        mock = patcher.start()
        test.addCleanup(patcher.stop)
        if value is None:
            mock.configured = False


def sign_up(client, email="a@example.com", **changes):
    """Register an account and return its request headers."""
    response = client.post("/auth/register", json={**ACCOUNT, "email": email, **changes})
    assert response.status_code == 201, response.json
    return {"Authorization": f"Bearer {response.json['token']}"}
