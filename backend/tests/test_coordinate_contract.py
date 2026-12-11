"""Coordinate regressions, not validation of a person's physical camera movements.

No training or model writes. Static alphabet input must stay 21 image-space xyz triples.
"""
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import joblib
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_camera_service, get_recognizer
from app.api.recognition import router
from app.services.hand_detection_service import DetectedHand, HandDetectionResult, LandmarkPoint, _to_result
from app.services.landmark_features import normalize_hand
from app.services.recognition_service import Prediction, StaticRecognizer


def points():
    return np.array([[0.3 + i * 0.006, 0.7 - i * 0.012, -i * 0.003] for i in range(21)])


def as_hand(array, side="Left"):
    return DetectedHand(side, 0.99, tuple(
        LandmarkPoint(i, f"P{i}", float(x), float(y), float(z))
        for i, (x, y, z) in enumerate(array)
    ))


@pytest.mark.parametrize("offset", [-0.15, 0.15], ids=["image-right-to-left", "image-left-to-right"])
def test_horizontal_translation_is_not_reflection(offset):
    raw = points()
    moved = raw + [offset, 0, 0]
    np.testing.assert_allclose(normalize_hand(raw), normalize_hand(moved))
    reflected = raw.copy()
    reflected[:, 0] = 1 - reflected[:, 0]
    # A blind X flip would change the classifier's features, unlike a translation.
    assert not np.allclose(normalize_hand(raw), normalize_hand(reflected))


@pytest.mark.parametrize("scale", [1.5, 0.65], ids=["approaching-scale-proxy", "receding-scale-proxy"])
def test_apparent_palm_scale_is_removed_without_reversing_relative_depth(scale):
    raw = points()
    moved = (raw - raw[0]) * scale + raw[0]
    palm_ratio = np.linalg.norm(moved[9, :2] - moved[0, :2]) / np.linalg.norm(raw[9, :2] - raw[0, :2])
    box_ratio = np.prod(np.ptp(moved[:, :2], axis=0)) / np.prod(np.ptp(raw[:, :2], axis=0))
    assert palm_ratio == pytest.approx(scale)
    assert box_ratio == pytest.approx(scale**2)
    features = normalize_hand(moved).reshape(21, 3)
    np.testing.assert_allclose(features.ravel(), normalize_hand(raw))
    assert features[8, 2] < 0
    assert features[0, 2] == 0  # No absolute camera distance exists in these features.


def test_63_features_use_training_formula_order_and_depth_sign():
    raw = points()
    expected = (raw - raw[0]) / np.linalg.norm((raw[9] - raw[0])[:2])
    actual = normalize_hand(raw)
    assert actual.shape == (63,)
    np.testing.assert_allclose(actual, expected.reshape(-1))
    assert actual[8 * 3 + 2] < 0


@pytest.mark.parametrize("side", ["Left", "Right"])
@pytest.mark.parametrize("screen_x", [0.15, 0.75])
def test_anatomical_category_is_preserved_independently_of_image_position(side, screen_x):
    # Exercises category plumbing, not the correctness of MediaPipe's anatomical prediction.
    raw = SimpleNamespace(
        hand_landmarks=[[SimpleNamespace(x=screen_x, y=0.5, z=-0.01) for _ in range(21)]],
        handedness=[[SimpleNamespace(category_name=side, score=0.9)]],
    )
    hand = _to_result(raw).hands[0]
    assert hand.handedness == side
    assert hand.landmarks[0].x == screen_x
    assert hand.landmarks[0].z == -0.01


@pytest.mark.parametrize("x", [0.2, 0.7])
def test_backend_overlay_uses_same_image_space_as_video(hand_detector, x):
    raw = np.array([[x, 0.2 + i * 0.025, 0] for i in range(21)])
    hand = as_hand(raw)
    frame = np.zeros((400, 600, 3), dtype=np.uint8)
    drawn = hand_detector.annotate(frame, HandDetectionResult((hand,)))
    px, py = int(x * 600), int(0.2 * 400)
    assert np.any(np.all(drawn[py - 4:py + 5, px - 4:px + 5] == [0, 255, 0], axis=2))
    # Reflecting the complete composed image moves dots and pixels together.
    mirrored = cv2.flip(drawn, 1)
    mirror_x = 599 - px
    assert np.array_equal(drawn[py, px], mirrored[py, mirror_x])
    assert not frame.any(), "annotation must not mutate detector input"


def test_existing_alphabet_api_matches_direct_63_feature_model(settings, hand_detector):
    path = settings.recognition_model_path
    if not path.is_file():
        pytest.skip(f"Alphabet model missing: {path}")
    bundle = joblib.load(path)
    assert bundle["feature_count"] == 63
    assert bundle["model"].n_features_in_ == 63
    recognizer = StaticRecognizer(path, settings.recognition_threshold)
    assert recognizer.available, recognizer.error
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_recognizer] = lambda: recognizer

    # No webcam used: run a bundled photo through real MediaPipe and compare both API paths
    # to direct model inference using the unchanged training formula.
    from tests.conftest import load_fixture_image
    hands = hand_detector.detect(load_fixture_image("hand_thumb_up.jpg")).hands
    assert hands
    hand = hands[0]
    raw = np.array([[p.x, p.y, p.z] for p in hand.landmarks])
    reference = ((raw - raw[0]) / np.linalg.norm((raw[9] - raw[0])[:2])).reshape(1, 63)
    probabilities = bundle["model"].predict_proba(reference)[0]
    best = int(np.argmax(probabilities))
    confidence = float(probabilities[best])
    expected = str(bundle["labels"][best]) if confidence >= recognizer.threshold else None
    camera = SimpleNamespace(landmark_snapshot=lambda: SimpleNamespace(running=True, frame_sequence=1, hands=(hand,)))
    app.dependency_overrides[get_camera_service] = lambda: camera
    with TestClient(app) as client:
        browser = client.post("/api/recognition/landmarks", json={"hands": [raw.tolist()], "frame_sequence": 1})
        legacy = client.get("/api/recognition/latest")
    assert browser.status_code == legacy.status_code == 200
    assert browser.json() == legacy.json()
    assert browser.json()["label"] == expected
    assert browser.json()["confidence"] == pytest.approx(confidence)


def test_legacy_no_hand_clears_letter_and_confidence_without_calling_classifier():
    recognizer = Mock(available=True, threshold=0.7, experimental=True, verification="unverified_dataset")
    recognizer.predict.return_value = Prediction("A", 0.9, True)
    snapshot = SimpleNamespace(running=True, frame_sequence=1, hands=(as_hand(points()),))
    camera = SimpleNamespace(landmark_snapshot=lambda: snapshot)
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_recognizer] = lambda: recognizer
    app.dependency_overrides[get_camera_service] = lambda: camera
    with TestClient(app) as client:
        assert client.get("/api/recognition/latest").json()["label"] == "A"
        recognizer.predict.assert_called_once()
        snapshot.hands = ()
        snapshot.frame_sequence = 2
        body = client.get("/api/recognition/latest").json()
        assert body["status"] == "no_hand"
        assert body["label"] is None
        assert body["confidence"] is None
        recognizer.predict.assert_called_once()  # No empty hand reaches the model.
        snapshot.hands = (as_hand(points()),)
        snapshot.frame_sequence = 3
        assert client.get("/api/recognition/latest").json()["label"] == "A"
        assert recognizer.predict.call_count == 2
