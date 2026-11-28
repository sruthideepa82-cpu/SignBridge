"""Tests for the dynamic-phrase recording and manifest pipeline. Synthetic landmarks only: no real participant data."""

import copy
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

AI_ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ENGINE_DIR / "collection" / "dynamic_phrases"))

import build_dynamic_manifest as build_manifest  # noqa: E402
import dynamic_catalog as catalog  # noqa: E402
import record_clip  # noqa: E402
from clip_format import LABEL_STATUS, SCHEMA_VERSION, validate_clip  # noqa: E402
from time_window import WINDOW_SAMPLES, time_window  # noqa: E402


def hand(handedness: str, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    points = (rng.normal(0.5, 0.05, size=(21, 3))).tolist()
    return {"handedness": handedness, "score": 0.95, "landmarks": points}


def synthetic_clip(phrase="open", participant="P001", session="1", seconds=2.0, fps=10, seed=0, hands=True) -> dict:
    count = int(seconds * fps) + 1
    frames = []
    for i in range(count):
        frame_hands = [hand("Right", seed + i)] if hands else []
        frames.append({"t_ms": int(round(i * 1000 / fps)), "hands": frame_hands})
    return {
        "schema_version": SCHEMA_VERSION,
        "clip_id": f"{participant}-s{session}-{seed:08d}",
        "phrase": phrase,
        "participant": participant,
        "consent_ref": "C-2026-001",
        "session": session,
        "recorded_at": "2026-11-28T10:00:00+00:00",
        "source": "video_file",
        "fps_nominal": fps,
        "label_status": LABEL_STATUS,
        "condition": {},
        "frames": frames,
    }


def test_catalog_lists_28_dynamic_phrases_as_candidates_only() -> None:
    result = catalog.build_catalog()

    assert result["count"] == 28
    assert "open" in {entry["phrase"] for entry in result["phrases"]}
    assert all(entry["status"] == "candidate_unverified" for entry in result["phrases"])
    assert '"verified": true' not in json.dumps(result)


def test_a_valid_clip_is_accepted() -> None:
    clip = synthetic_clip()

    assert validate_clip(clip, {"open"}) == []


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda c: c.update(phrase="not a phrase"), "not one of the dynamic phrases"),
        (lambda c: c.update(participant="Alice"), "pseudonym"),
        (lambda c: c.update(consent_ref=""), "Consent reference"),
        (lambda c: c.update(label_status="verified"), "candidate_unverified"),
        (lambda c: c.update(schema_version=99), "schema version"),
        (lambda c: c["frames"].__setitem__(slice(None), c["frames"][:5]), "between"),
        (lambda c: c["frames"][3].update(t_ms=c["frames"][2]["t_ms"]), "strictly increase"),
        (lambda c: c.update(frames=[dict(f, t_ms=f["t_ms"] // 10) for f in c["frames"]]), "last"),
    ],
)
def test_invalid_clips_are_rejected_with_a_reason(mutate, expected) -> None:
    clip = synthetic_clip()
    mutate(clip)

    problems = validate_clip(clip, {"open"})

    assert problems
    assert any(expected in problem for problem in problems)


def test_clip_with_too_few_hand_frames_is_rejected() -> None:
    clip = synthetic_clip()
    for index, frame in enumerate(clip["frames"]):
        if index > 2:
            frame["hands"] = []

    assert any("at least 30%" in problem for problem in validate_clip(clip, {"open"}))


def test_time_window_uses_whole_short_clip_and_last_seconds_of_long_clip() -> None:
    short = synthetic_clip(seconds=2.0, fps=10)
    times, points, present = build_manifest.clip_arrays(short)
    window, info = time_window(times, points, present, window_seconds=3.6)

    assert window.shape == (WINDOW_SAMPLES, 2, 21, 3)
    assert info["window_start_s"] == 0.0
    assert info["span_s"] == pytest.approx(2.0)

    long = synthetic_clip(seconds=6.0, fps=10)
    times, points, present = build_manifest.clip_arrays(long)
    _, info = time_window(times, points, present, window_seconds=3.6)
    assert info["span_s"] == pytest.approx(3.6)
    assert info["window_start_s"] == pytest.approx(6.0 - 3.6)


def test_time_window_interpolates_linear_motion_over_time() -> None:
    times = np.linspace(0.0, 2.0, 21)
    points = np.zeros((21, 2, 21, 3), dtype=np.float32)
    points[:, 0, :, 0] = times[:, None]  # x grows linearly with time for the Left hand
    present = np.zeros((21, 2), dtype=bool)
    present[:, 0] = True

    window, info = time_window(times, points, present, window_seconds=3.6)

    assert np.allclose(window[:, 0, 0, 0], np.linspace(0.0, 2.0, WINDOW_SAMPLES), atol=1e-5)
    assert np.all(window[:, 1] == 0)
    assert info["max_gap_s"] == pytest.approx(0.1)


def test_split_is_grouped_by_participant_and_deterministic() -> None:
    participants = [f"P{i:03d}" for i in range(1, 11)]

    first = build_manifest.assign_splits(participants)
    second = build_manifest.assign_splits(list(reversed(participants)))

    assert first == second
    assert set(first.values()) == {"train", "val", "test"}
    assert len(first) == 10


def test_with_fewer_than_three_participants_everything_is_train() -> None:
    assert set(build_manifest.assign_splits(["P001", "P002"]).values()) == {"train"}


def test_near_duplicate_detection_finds_copies_but_not_distinct_clips() -> None:
    a = synthetic_clip(seed=1)
    b = copy.deepcopy(a)
    c = synthetic_clip(seed=2)
    windows = []
    for clip in (a, b, c):
        times, points, present = build_manifest.clip_arrays(clip)
        windows.append(time_window(times, points, present)[0])

    pairs = build_manifest.near_duplicate_pairs(np.stack(windows))

    assert (0, 1) in pairs
    assert (0, 2) not in pairs and (1, 2) not in pairs


def test_write_clip_refuses_invalid_clips_and_never_overwrites(tmp_path: Path) -> None:
    catalog_set = {"open"}
    bad = synthetic_clip(participant="Alice")

    with pytest.raises(ValueError):
        record_clip.write_clip(bad, tmp_path, catalog_set)

    good = synthetic_clip()
    path = record_clip.write_clip(good, tmp_path, catalog_set)
    assert path.parent.name == "open"
    with pytest.raises(FileExistsError):
        record_clip.write_clip(good, tmp_path, catalog_set)


def test_clip_file_stores_landmarks_and_timestamps_only(tmp_path: Path) -> None:
    path = record_clip.write_clip(synthetic_clip(), tmp_path, {"open"})
    stored = json.loads(path.read_text(encoding="utf-8"))

    assert set(stored) == {
        "schema_version", "clip_id", "phrase", "participant", "consent_ref", "session", "recorded_at",
        "source", "fps_nominal", "label_status", "condition", "frames",
    }
    assert set(stored["frames"][0]) == {"t_ms", "hands"}


def test_build_manifest_end_to_end_with_split_and_leakage_checks(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    processed = tmp_path / "processed"
    catalog_path = tmp_path / "catalog.json"
    catalog.write_catalog(catalog_path)
    phrases = [entry["phrase"] for entry in json.loads(catalog_path.read_text(encoding="utf-8"))["phrases"]]
    phrase = "open" if "open" in phrases else phrases[0]

    for index, participant in enumerate(["P001", "P002", "P003", "P004", "P005"]):
        for session in ("1", "2"):
            clip = synthetic_clip(phrase=phrase, participant=participant, session=session, seed=index * 10 + int(session))
            record_clip.write_clip(clip, raw, {phrase} | set(phrases))

    # A deliberate leak: the same window recorded under another participant, to test the removal rule.
    leaked = synthetic_clip(phrase=phrase, participant="P009", session="1", seed=1)
    record_clip.write_clip(leaked, raw, {phrase} | set(phrases))
    raw_before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in raw.rglob("*.json")}

    summary = build_manifest.build(raw_dir=raw, out_dir=processed, catalog_path=catalog_path)

    assert summary["accepted"] >= 10
    assert (processed / "manifest.csv").is_file()
    assert (processed / "class_report.csv").is_file()
    leakage = json.loads((processed / "leakage_report.json").read_text(encoding="utf-8"))
    assert "near_duplicates_removed" in leakage
    windows = np.load(processed / "windows.npz", allow_pickle=True)
    assert windows["X"].shape[1:] == (WINDOW_SAMPLES, 2, 21, 3)
    assert set(windows["split"].tolist()) <= {"train", "val", "test"}
    raw_after = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in raw.rglob("*.json")}
    assert raw_after == raw_before, "Raw recordings must not be changed by the manifest build"


def test_leaked_window_in_another_split_is_removed_from_the_non_train_split(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    catalog_set = {"open"}
    for participant in ("P001", "P002", "P003", "P004"):
        record_clip.write_clip(synthetic_clip(participant=participant, seed=int(participant[1:])), raw, catalog_set)
    dup = synthetic_clip(participant="P004", session="9", seed=4)
    dup["clip_id"] = "dup-copy"
    dup["frames"] = copy.deepcopy(synthetic_clip(participant="P001", seed=1)["frames"])
    record_clip.write_clip(dup, raw, catalog_set)
    catalog_path = tmp_path / "catalog.json"
    catalog.write_catalog(catalog_path)

    summary = build_manifest.build(raw_dir=raw, out_dir=tmp_path / "out", catalog_path=catalog_path)

    leakage = json.loads((tmp_path / "out" / "leakage_report.json").read_text(encoding="utf-8"))
    assert summary["near_duplicates_removed"] >= 1
    assert leakage["near_duplicates_removed"]
    removed = leakage["near_duplicates_removed"][0]
    assert removed["removed_split"] != "train"
