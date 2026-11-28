"""Clip format and validation for dynamic phrase recordings.

A clip is one recorded performance of one phrase. It stores MediaPipe hand landmarks for each frame together with
the frame's time in milliseconds. Nothing else is stored: no images, no audio, no names.

Pure functions only, so the rules can be tested without a camera.
"""

import math
import re
from typing import Any

import numpy as np

SCHEMA_VERSION = 1
LANDMARK_COUNT = 21
HAND_SLOTS = 2  # slot 0 = Left, slot 1 = Right (the same layout as signbridge_training/01_extract_landmarks.py)
VALID_HANDEDNESS = {"Left", "Right"}
PARTICIPANT_PATTERN = re.compile(r"^P\d{3}$")
CONSENT_REF_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
LABEL_STATUS = "candidate_unverified"

# Same hand-visibility rule as the existing collector and training extractor (30% of frames with a hand).
MIN_HAND_FRAME_SHARE = 0.3
MIN_CLIP_SECONDS = 1.5
MAX_CLIP_SECONDS = 8.0
MIN_FRAMES = 10
MAX_FRAMES = 600


def validate_participant(participant: str) -> str:
    if not PARTICIPANT_PATTERN.match(participant or ""):
        raise ValueError("Participant ID must be a pseudonym like P001. Do not use names.")
    return participant


def validate_consent_ref(consent_ref: str) -> str:
    if not CONSENT_REF_PATTERN.match(consent_ref or ""):
        raise ValueError("Consent reference must identify the signed consent record (for example C-2026-001).")
    return consent_ref


def validate_phrase_name(phrase: str, catalog: set[str]) -> str:
    if phrase not in catalog:
        raise ValueError(f"'{phrase}' is not one of the dynamic phrases in the catalog.")
    return phrase


def _hand_ok(hand: dict[str, Any]) -> bool:
    if hand.get("handedness") not in VALID_HANDEDNESS:
        return False
    points = hand.get("landmarks", [])
    if len(points) != LANDMARK_COUNT:
        return False
    return all(len(p) == 3 and all(math.isfinite(float(v)) for v in p) for p in points)


def frame_arrays(frame: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """One frame to (2, 21, 3) landmarks and (2,) presence. Absent hands are zeros."""
    points = np.zeros((HAND_SLOTS, LANDMARK_COUNT, 3), dtype=np.float32)
    present = np.zeros(HAND_SLOTS, dtype=bool)
    for hand in frame.get("hands", []):
        slot = 0 if hand["handedness"] == "Left" else 1
        if present[slot]:
            raise ValueError("Two hands with the same handedness in one frame.")
        points[slot] = np.asarray(hand["landmarks"], dtype=np.float32)
        present[slot] = True
    return points, present


def validate_clip(clip: dict[str, Any], catalog: set[str]) -> list[str]:
    """Return every problem with a clip. An empty list means the clip is accepted."""
    problems: list[str] = []
    try:
        validate_phrase_name(clip.get("phrase", ""), catalog)
    except ValueError as error:
        problems.append(str(error))
    for check, value in (
        (validate_participant, clip.get("participant", "")),
        (validate_consent_ref, clip.get("consent_ref", "")),
    ):
        try:
            check(value)
        except ValueError as error:
            problems.append(str(error))
    if clip.get("schema_version") != SCHEMA_VERSION:
        problems.append("Unknown clip schema version.")
    if clip.get("label_status") != LABEL_STATUS:
        problems.append("Label status must be candidate_unverified until a signer review records otherwise.")

    frames = clip.get("frames", [])
    if not MIN_FRAMES <= len(frames) <= MAX_FRAMES:
        problems.append(f"A clip needs between {MIN_FRAMES} and {MAX_FRAMES} frames; got {len(frames)}.")
        return problems

    times = [frame.get("t_ms") for frame in frames]
    if any(not isinstance(t, (int, float)) or not math.isfinite(t) for t in times):
        problems.append("Every frame needs a finite t_ms timestamp.")
        return problems
    if any(later <= earlier for earlier, later in zip(times, times[1:])):
        problems.append("Frame timestamps must strictly increase.")
    duration = (times[-1] - times[0]) / 1000.0
    if not MIN_CLIP_SECONDS <= duration <= MAX_CLIP_SECONDS:
        problems.append(f"A clip must last {MIN_CLIP_SECONDS} to {MAX_CLIP_SECONDS} seconds; got {duration:.2f}.")

    for index, frame in enumerate(frames):
        hands = frame.get("hands", [])
        if len(hands) > HAND_SLOTS:
            problems.append(f"Frame {index} has more than two hands.")
            break
        if not all(_hand_ok(hand) for hand in hands):
            problems.append(f"Frame {index} has an invalid hand record.")
            break

    hand_frames = sum(1 for frame in frames if frame.get("hands"))
    if hand_frames / len(frames) < MIN_HAND_FRAME_SHARE:
        problems.append(
            f"Hands must be visible in at least {int(MIN_HAND_FRAME_SHARE * 100)}% of frames; "
            f"got {hand_frames}/{len(frames)}."
        )
    return problems


def clip_duration_seconds(clip: dict[str, Any]) -> float:
    frames = clip["frames"]
    return (frames[-1]["t_ms"] - frames[0]["t_ms"]) / 1000.0


def clip_arrays(clip: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A clip to (times in seconds, landmarks (N, 2, 21, 3), presence (N, 2)). Times start at zero."""
    frames = clip["frames"]
    t0 = frames[0]["t_ms"]
    times = np.asarray([(frame["t_ms"] - t0) / 1000.0 for frame in frames], dtype=np.float64)
    points, present = zip(*(frame_arrays(frame) for frame in frames))
    return times, np.stack(points), np.stack(present)
