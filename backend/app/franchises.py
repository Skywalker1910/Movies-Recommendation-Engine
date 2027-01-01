"""Which catalog films belong together, for series badges and surveys.

Two kinds of group come out of movies_metadata.csv:
  series  the TMDB collection a film belongs to ("Harry Potter Collection")
  studio  films credited to one production company, listed in STUDIOS below

"All the films" in a group always means the films in this catalog. The catalog
is a 2017 snapshot, so later films are missing, and it also lists shorts,
direct-to-video spin-offs and films that were not out yet. Those are left out,
because nobody would expect to need them to finish a series.
"""
from __future__ import annotations

import ast
import re
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

MIN_MINUTES = 40
MIN_VOTES = 50
MIN_FILMS = 3


@dataclass(frozen=True)
class Studio:
    key: str
    name: str
    companies: frozenset
    min_votes: int
    collections: frozenset = frozenset()
    leave_out: frozenset = frozenset()


STUDIOS = (
    # 1,000 votes separates the cinema releases from the animated home videos.
    Studio("marvel-studios", "Marvel Studios", frozenset({"Marvel Studios"}), 1000),
    Studio(
        "dc", "DC", frozenset({"DC Comics", "DC Entertainment"}), 1000,
        # The older Batman and Superman films carry no DC credit in the catalog.
        collections=frozenset({"Batman Collection", "Superman Collection"}),
        # RED, RED 2 and The Lego Movie are credited to DC but are not DC stories.
        leave_out=frozenset({39514, 146216, 137106}),
    ),
    Studio("pixar", "Pixar", frozenset({"Pixar Animation Studios"}), 500),
    Studio("ghibli", "Studio Ghibli", frozenset({"Studio Ghibli"}), MIN_VOTES),
)


@dataclass
class Group:
    key: str
    name: str
    kind: str  # "series" or "studio"
    genre: str = ""  # the most common genre, which picks the badge artwork
    film_ids: list = field(default_factory=list)  # oldest first


def _names(raw) -> list:
    try:
        return [item["name"] for item in ast.literal_eval(raw)]
    except (ValueError, SyntaxError, TypeError, KeyError):
        return []


def _collection(raw):
    try:
        value = ast.literal_eval(raw)
        return int(value["id"]), str(value["name"])
    except (ValueError, SyntaxError, TypeError, KeyError):
        return None


def _display_name(name: str) -> str:
    return re.sub(r"\s+Collection$", "", name).strip()


class FranchiseIndex:
    def __init__(self, groups=()):
        self.groups = {group.key: group for group in groups}
        self._of = {}
        for group in self.groups.values():
            for film_id in group.film_ids:
                self._of.setdefault(film_id, []).append(group.key)

    def of(self, film_id: int) -> list:
        """Keys of the groups a film belongs to."""
        return self._of.get(film_id, [])

    @classmethod
    def from_csv(cls, path) -> "FranchiseIndex":
        # In pieces, and only these columns: the company and collection text is
        # large and nothing else needs it.
        columns = ["id", "belongs_to_collection", "production_companies", "genres",
                   "status", "release_date", "runtime", "vote_count"]
        frames = pd.read_csv(path, usecols=columns, dtype=str, chunksize=5000)
        return cls.from_rows(
            row for frame in frames
            for row in frame.fillna("").to_dict("records")
        )

    @classmethod
    def from_rows(cls, rows) -> "FranchiseIndex":
        wanted = {name for studio in STUDIOS for name in studio.companies}
        members, names, genres = {}, {}, {}
        for row in rows:
            in_collection = row["belongs_to_collection"].startswith("{")
            companies = row["production_companies"]
            if not in_collection and not any(name in companies for name in wanted):
                continue
            try:
                film_id = int(row["id"])
                votes = float(row["vote_count"] or 0)
                minutes = float(row["runtime"] or 0)
            except ValueError:
                continue
            # 0 minutes means the catalog has no running time, not a short film.
            if (votes < MIN_VOTES or 0 < minutes < MIN_MINUTES
                    or row["status"] not in ("Released", "")):
                continue
            film = (row["release_date"] or "9999", film_id)
            genres[film_id] = _names(row["genres"])
            collection = _collection(row["belongs_to_collection"]) if in_collection else None
            if collection:
                key = f"series:{collection[0]}"
                names[key] = _display_name(collection[1])
                members.setdefault(key, set()).add(film)
            credited = set(_names(companies))
            for studio in STUDIOS:
                by_credit = votes >= studio.min_votes and credited & studio.companies
                by_series = collection and collection[1] in studio.collections
                if (by_credit or by_series) and film_id not in studio.leave_out:
                    key = f"studio:{studio.key}"
                    names[key] = studio.name
                    members.setdefault(key, set()).add(film)

        groups = []
        # Studio sets first, in the order of STUDIOS; series follow as they came.
        order = [f"studio:{studio.key}" for studio in STUDIOS if f"studio:{studio.key}" in members]
        for key in dict.fromkeys([*order, *members]):
            films = members[key]
            ids = [film_id for _, film_id in sorted(films)]
            if len(ids) < MIN_FILMS:
                continue
            common = Counter(genre for film_id in ids for genre in genres[film_id])
            groups.append(Group(
                key=key, name=names[key], kind=key.split(":")[0],
                genre=common.most_common(1)[0][0] if common else "", film_ids=ids,
            ))
        return cls(groups)
