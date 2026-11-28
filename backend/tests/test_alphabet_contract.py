"""Contract checks for the existing alphabet model. They read the bundle and the endpoint; nothing is trained or changed."""

import joblib
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.services.recognition_service import StaticRecognizer

EXPECTED_LETTERS = ["A", "B", "C", "D", "F", "G", "I", "K", "M", "N", "P", "R", "S", "T", "W", "X"]


@pytest.fixture()
def alphabet_bundle_path(settings: Settings):
    path = settings.recognition_model_path
    if not path.is_file():
        pytest.skip(f"The alphabet model is not present at {path}")
    return path


def test_alphabet_bundle_has_the_16_letters_and_feature_contract(alphabet_bundle_path) -> None:
    bundle = joblib.load(alphabet_bundle_path)

    assert [str(label) for label in bundle["labels"]] == EXPECTED_LETTERS
    assert bundle["feature_count"] == 63
    assert list(bundle["model"].classes_) == EXPECTED_LETTERS


def test_alphabet_recognizer_loads_and_reports_its_verification_status(alphabet_bundle_path, settings: Settings) -> None:
    recognizer = StaticRecognizer(alphabet_bundle_path, settings.recognition_threshold)

    assert recognizer.available, recognizer.error
    assert recognizer.verification == "unverified_dataset"
    assert recognizer.experimental is True


def test_alphabet_endpoint_reports_camera_off_with_the_model_status(client: TestClient) -> None:
    body = client.get("/api/recognition/latest").json()

    assert body["status"] == "camera_off"
    assert body["experimental"] is True
    assert body["verification"] == "unverified_dataset"
    assert body["threshold"] == pytest.approx(0.7)
