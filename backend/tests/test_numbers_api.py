"""Number recognition endpoint tests. The synthetic model exercises the code path only; it says nothing about
real accuracy. The contract test checks the trained experimental bundle when it is present."""

from collections.abc import Callable
from pathlib import Path

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

from app.core.config import BACKEND_DIR, Settings
from app.main import create_app
from app.services.camera_service import CameraService
from app.services.hand_detection_service import HandDetector
from app.services.landmark_features import normalize_hand
from app.services.recognition_service import StaticRecognizer
from tests.conftest import ToggleCapture, blank_frame, load_fixture_image
from tests.test_recognition import synthetic_hand

NUMBER_BUNDLE = BACKEND_DIR.parent / "ai-engine" / "experiments" / "numbers_v1" / "numbers_classifier.joblib"


def write_synthetic_number_model(path: Path) -> None:
    features, labels = [], []
    for seed in range(30):
        features.append(normalize_hand(synthetic_hand(seed, spread=0.05)))
        labels.append("0")
        features.append(normalize_hand(synthetic_hand(seed + 1000, spread=0.5)))
        labels.append("1")
    model = RandomForestClassifier(n_estimators=20, random_state=0).fit(np.vstack(features), labels)
    joblib.dump({"model": model, "labels": list(model.classes_), "feature_count": 63, "version": 1}, path)


def test_number_endpoint_reports_camera_off(client: TestClient) -> None:
    body = client.get("/api/recognition/numbers/latest").json()

    assert body["status"] == "camera_off"
    assert body["label"] is None


def test_number_endpoint_reports_missing_model(settings: Settings, camera_service: CameraService, tmp_path: Path) -> None:
    missing = settings.model_copy(update={"number_model_path": tmp_path / "missing.joblib"})
    with TestClient(create_app(settings=missing, camera_service=camera_service)) as client:
        client.post("/api/camera/start")
        body = client.get("/api/recognition/numbers/latest").json()
        client.post("/api/camera/stop")

    assert body["status"] == "no_model"
    assert body["label"] is None
    assert "No trained model" in body["detail"]


def test_number_endpoint_classifies_a_real_detected_hand(
    settings: Settings,
    hand_detector_factory: Callable[[], HandDetector],
    tmp_path: Path,
) -> None:
    model_path = tmp_path / "numbers.joblib"
    write_synthetic_number_model(model_path)
    number_settings = settings.model_copy(update={"number_model_path": model_path, "number_threshold": 0.0})
    capture = ToggleCapture(load_fixture_image("hand_thumb_up.jpg"), blank_frame())
    service = CameraService(number_settings, capture_factory=lambda _index: capture, detector_factory=hand_detector_factory)
    app = create_app(settings=number_settings, camera_service=service)

    with TestClient(app) as client:
        client.post("/api/camera/start")
        body = {}
        for _ in range(200):
            body = client.get("/api/recognition/numbers/latest").json()
            if body["status"] == "recognized":
                break
        client.post("/api/camera/stop")
    service.shutdown()

    assert body["status"] == "recognized"
    assert body["label"] in {"0", "1"}
    assert body["experimental"] is True


@pytest.mark.skipif(not NUMBER_BUNDLE.is_file(), reason="The trained number bundle is not present")
def test_trained_number_bundle_matches_the_serving_contract() -> None:
    recognizer = StaticRecognizer(NUMBER_BUNDLE, threshold=0.7)

    assert recognizer.available, recognizer.error
    assert recognizer.verification == "unverified_dataset"
    assert recognizer.experimental is True
    assert [str(label) for label in joblib.load(NUMBER_BUNDLE)["labels"]] == [str(digit) for digit in range(10)]
