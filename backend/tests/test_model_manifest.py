"""The committed manifest is what the server runs, so it must match the code."""
import pathlib
import re

from app import ml_service

BACKEND = pathlib.Path(__file__).resolve().parents[1]


def manifest():
    lines = (BACKEND / "models.sha256").read_text().splitlines()
    return dict(reversed(line.split()) for line in lines if line)


def test_manifest_lists_every_file_the_app_loads():
    assert set(manifest()) == {*ml_service._REQUIRED_FILES, ml_service.HYBRID_FILE}
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in manifest().values())


def test_revision_is_a_full_commit_hash():
    assert re.fullmatch(r"[0-9a-f]{40}", ml_service.MODEL_REVISION)


def test_health_reports_which_model_is_loaded(monkeypatch):
    monkeypatch.setitem(ml_service._cache, "art", {"hybrid_version": "0123456789ab"})
    assert ml_service.model_version() == "0123456789ab"
    monkeypatch.setitem(ml_service._cache, "art", None)
    assert ml_service.model_version() is None
