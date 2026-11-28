"""Record one dynamic-phrase clip as timestamped MediaPipe landmarks. Landmark-only: no image or audio is written.

Consent and identity gates (the same rules as the existing collector):
- participant must be a pseudonym (P001), consent reference must be present;
- phrase must be in the dynamic catalog;
- the clip must pass clip_format.validate_clip before anything is written;
- an existing clip file is never overwritten.

Every clip is written with label_status = candidate_unverified. A recording does not verify a phrase.

Usage (repository root, backend environment):
  backend\\.venv\\Scripts\\python.exe ai-engine\\collection\\dynamic_phrases\\record_clip.py ^
      --phrase "good morning" --participant P001 --consent-ref C-2026-001 --session 1 --seconds 3 --camera 0
  ... or --video <file> for a recording made earlier (the participant must still be recorded in the consent log).
"""

import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

AI_ENGINE_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = AI_ENGINE_DIR.parent
BACKEND_DIR = REPO_DIR / "backend"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(BACKEND_DIR))

from dynamic_catalog import CATALOG_PATH  # noqa: E402
from clip_format import LABEL_STATUS, SCHEMA_VERSION, validate_clip  # noqa: E402

DEFAULT_RAW_DIR = AI_ENGINE_DIR / "dataset" / "dynamic_phrases" / "raw"
CONDITION_FIELDS = ("lighting", "background", "distance", "camera_note")
MAX_CONDITION_LENGTH = 80


def load_catalog_phrases(path: Path = CATALOG_PATH) -> set[str]:
    if not path.is_file():
        raise FileNotFoundError(f"The phrase catalog is missing: {path}. Run dynamic_catalog.py first.")
    data = json.loads(path.read_text(encoding="utf-8"))
    return {entry["phrase"] for entry in data["phrases"]}


def clean_condition(values: dict[str, str | None]) -> dict[str, str]:
    out = {}
    for field in CONDITION_FIELDS:
        value = (values.get(field) or "").strip()
        if len(value) > MAX_CONDITION_LENGTH:
            raise ValueError(f"'{field}' must be at most {MAX_CONDITION_LENGTH} characters.")
        if value:
            out[field] = value
    return out


def build_clip(
    *,
    phrase: str,
    participant: str,
    consent_ref: str,
    session: str,
    frames: Iterable[dict[str, Any]],
    source: str,
    fps_nominal: float,
    condition: dict[str, str],
    recorded_at: str | None = None,
) -> dict[str, Any]:
    frames = list(frames)
    return {
        "schema_version": SCHEMA_VERSION,
        "clip_id": f"{participant}-s{session}-{uuid.uuid4().hex[:8]}",
        "phrase": phrase,
        "participant": participant,
        "consent_ref": consent_ref,
        "session": str(session),
        "recorded_at": recorded_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "fps_nominal": round(float(fps_nominal), 3),
        "label_status": LABEL_STATUS,
        "condition": condition,
        "frames": frames,
    }


def write_clip(clip: dict[str, Any], raw_dir: Path = DEFAULT_RAW_DIR, catalog: set[str] | None = None) -> Path:
    if catalog is None:
        catalog = load_catalog_phrases()
    problems = validate_clip(clip, catalog)
    if problems:
        raise ValueError("Clip rejected: " + " ".join(problems))
    folder = raw_dir / clip["phrase"].replace(" ", "_")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{clip['clip_id']}.json"
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path}.")
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(clip, handle, ensure_ascii=False)
    return path


def hands_to_record(hands: Iterable[Any]) -> list[dict[str, Any]]:
    """Convert backend DetectedHand objects (or plain dicts) to the stored hand record."""
    out = []
    for hand in hands:
        if isinstance(hand, dict):
            out.append(hand)
            continue
        out.append({
            "handedness": hand.handedness,
            "score": round(float(hand.score), 4),
            "landmarks": [[round(p.x, 6), round(p.y, 6), round(p.z, 6)] for p in hand.landmarks],
        })
    return out


FrameSource = Callable[[], Iterable[tuple[float, list[dict[str, Any]]]]]


def capture_frames(source: FrameSource, seconds: float) -> tuple[list[dict[str, Any]], float]:
    """Keep (time_ms, hands) pairs from `source` until `seconds` have passed. Returns frames and measured fps."""
    frames: list[dict[str, Any]] = []
    for t_ms, hands in source():
        frames.append({"t_ms": int(round(t_ms)), "hands": hands})
        if frames[-1]["t_ms"] - frames[0]["t_ms"] >= seconds * 1000:
            break
    if len(frames) < 2:
        return frames, 0.0
    span = (frames[-1]["t_ms"] - frames[0]["t_ms"]) / 1000.0
    return frames, (len(frames) - 1) / span if span > 0 else 0.0


def camera_source(index: int, detector: Any, seconds: float) -> FrameSource:
    import cv2

    def run():
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        capture = cv2.VideoCapture(index, backend)
        if not capture.isOpened():
            capture.release()
            raise RuntimeError("The webcam could not be opened. Close other camera apps and try again.")
        started = time.monotonic()
        try:
            while time.monotonic() - started <= seconds + 1.0:
                ok, frame = capture.read()
                if not ok:
                    continue
                result = detector.detect(frame)
                yield (time.monotonic() - started) * 1000.0, hands_to_record(result.hands)
        finally:
            capture.release()

    return run


def video_source(path: Path, detector: Any) -> FrameSource:
    import cv2

    def run():
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            capture.release()
            raise RuntimeError(f"The video file could not be opened: {path}")
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        index = 0
        try:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                result = detector.detect(frame)
                yield index * 1000.0 / fps, hands_to_record(result.hands)
                index += 1
        finally:
            capture.release()

    return run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phrase", required=True)
    parser.add_argument("--participant", required=True)
    parser.add_argument("--consent-ref", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--seconds", type=float, default=3.0)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--camera", type=int)
    source.add_argument("--video", type=Path)
    parser.add_argument("--lighting")
    parser.add_argument("--background")
    parser.add_argument("--distance")
    parser.add_argument("--camera-note")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    args = parser.parse_args(argv)

    from app.services.hand_detection_service import HandDetector
    from clip_format import validate_consent_ref, validate_participant

    validate_participant(args.participant)
    validate_consent_ref(args.consent_ref)
    catalog = load_catalog_phrases()
    if args.phrase not in catalog:
        print(f"'{args.phrase}' is not in the dynamic phrase catalog.", file=sys.stderr)
        return 2

    detector = HandDetector(BACKEND_DIR / "models" / "hand_landmarker.task", max_hands=2)
    try:
        if args.camera is not None:
            frames, measured_fps = capture_frames(camera_source(args.camera, detector, args.seconds), args.seconds)
            source_name = f"camera:{args.camera}"
        else:
            frames, measured_fps = capture_frames(video_source(args.video, detector), args.seconds)
            source_name = "video_file"
    finally:
        detector.close()

    condition = clean_condition({
        "lighting": args.lighting,
        "background": args.background,
        "distance": args.distance,
        "camera_note": args.camera_note,
    })
    clip = build_clip(
        phrase=args.phrase,
        participant=args.participant,
        consent_ref=args.consent_ref,
        session=args.session,
        frames=frames,
        source=source_name,
        fps_nominal=measured_fps,
        condition=condition,
    )
    try:
        path = write_clip(clip, args.raw_dir, catalog)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 3
    print(f"saved {path} ({len(frames)} frames, {measured_fps:.1f} fps)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
