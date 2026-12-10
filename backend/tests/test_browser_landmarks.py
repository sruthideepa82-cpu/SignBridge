"""Contract tests with a fake classifier; these do not measure recognition accuracy."""
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_recognizer
from app.api.recognition import router
from app.services.recognition_service import Prediction


@pytest.fixture
def browser_api():
    recognizer = Mock(available=True, threshold=0.7, experimental=True, verification="unverified_dataset")
    recognizer.predict.return_value = Prediction(label="A", confidence=0.9, accepted=True)
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_recognizer] = lambda: recognizer
    with TestClient(app) as client:
        yield client, recognizer


def test_recognizes_without_camera_service(browser_api):
    client, recognizer = browser_api
    hand = [[0.1, 0.2, 0.0]] * 21
    response = client.post("/api/recognition/landmarks", json={"hands": [hand], "frame_sequence": 4})
    assert response.status_code == 200
    assert response.json()["label"] == "A"
    assert response.json()["frame_sequence"] == 4
    assert response.json()["experimental"] is True
    recognizer.predict.assert_called_once()


def test_empty_hands_do_not_predict(browser_api):
    client, recognizer = browser_api
    response = client.post("/api/recognition/landmarks", json={"hands": [], "frame_sequence": 1})
    assert response.json()["status"] == "no_hand"
    recognizer.predict.assert_not_called()


def test_missing_model_never_guesses(browser_api):
    client, recognizer = browser_api
    recognizer.available = False
    recognizer.error = "No trained model"
    response = client.post("/api/recognition/landmarks", json={"hands": [], "frame_sequence": 1})
    assert response.json()["status"] == "no_model"
    recognizer.predict.assert_not_called()


@pytest.mark.parametrize("payload", [
    {"hands": [[[0, 0, 0]] * 20], "frame_sequence": 1},
    {"hands": [[[0, 0, 0]] * 21] * 3, "frame_sequence": 1},
    {"hands": [[["NaN", 0, 0]] * 21], "frame_sequence": 1},
    {"hands": [], "frame_sequence": -1},
    {"hands": [], "frame_sequence": 1, "video": "unexpected"},
])
def test_rejects_malformed_payload(browser_api, payload):
    client, recognizer = browser_api
    assert client.post("/api/recognition/landmarks", json=payload).status_code == 422
    recognizer.predict.assert_not_called()


def test_degenerate_hand_is_uncertain(browser_api):
    client, recognizer = browser_api
    recognizer.predict.side_effect = ValueError("Hand is degenerate")
    response = client.post("/api/recognition/landmarks", json={"hands": [[[0, 0, 0]] * 21], "frame_sequence": 1})
    assert response.json()["status"] == "uncertain"
    assert response.json()["label"] is None
