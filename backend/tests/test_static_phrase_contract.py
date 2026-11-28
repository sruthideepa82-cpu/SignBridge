"""Contract checks for the static phrase validation panel. They read the existing phrase model and endpoint. Nothing is
trained or changed."""

import joblib
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings

SUPPORTED_STATIC_PHRASES = [
    "change", "happy birthday", "keepsmile", "mistake", "opinion", "problem",
    "questions", "remember", "shift", "sick", "understand",
]


@pytest.fixture()
def phrase_bundle_path(settings: Settings):
    path = settings.phrase_model_path
    if not path.is_file():
        pytest.skip(f"The phrase model is not present at {path}")
    return path


def test_phrase_model_recognises_exactly_the_eleven_supported_phrases(phrase_bundle_path) -> None:
    bundle = joblib.load(phrase_bundle_path)

    assert sorted(str(label) for label in bundle["labels"]) == sorted(SUPPORTED_STATIC_PHRASES)


def test_excluded_phrases_are_unsupported_and_never_predicted(client: TestClient) -> None:
    body = client.get("/api/recognition/phrase/latest", params={"phrase": "open"}).json()

    assert body["status"] == "unsupported"
    assert body.get("label") is None


def test_phrase_model_endpoint_reports_the_experimental_status(client: TestClient) -> None:
    body = client.get("/api/recognition/phrase/model").json()

    assert body["experimental"] is True
    assert body["verification"] == "unverified_dataset"
    assert sorted(body["labels"]) == sorted(SUPPORTED_STATIC_PHRASES)
    assert "open" in body["excluded_phrases"]
