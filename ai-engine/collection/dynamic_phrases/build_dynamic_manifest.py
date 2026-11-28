"""Build the dynamic-phrase dataset manifest, windows, class report and leakage report from raw clips.

Inputs (read-only): ai-engine/dataset/dynamic_phrases/raw/**/*.json and catalog.json.
Outputs (regenerated each run, git-ignored): ai-engine/dataset/dynamic_phrases/processed/
  manifest.csv         one row per clip, including rejected clips and the reason
  windows.npz          X (N, 32, 2, 21, 3), y (phrase), split, clip_id, participant
  split_table.csv      participant -> split
  class_report.csv     per phrase: clips, participants, sessions, per-split counts, limitations
  leakage_report.json  exact and near duplicates, and what was done about them

Splits are grouped by participant, so a person never appears in two splits. Clips from the same participant share
a split. Near-duplicate windows that cross splits are removed from the non-train split and reported.

Usage (repository root):  backend\\.venv\\Scripts\\python.exe ai-engine\\collection\\dynamic_phrases\\build_dynamic_manifest.py
"""

import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

AI_ENGINE_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dynamic_catalog import CATALOG_PATH  # noqa: E402
from clip_format import clip_arrays, clip_duration_seconds, validate_clip  # noqa: E402
from time_window import MAX_GAP_SECONDS, WINDOW_SAMPLES, WINDOW_SECONDS, time_window  # noqa: E402

DATASET_DIR = AI_ENGINE_DIR / "dataset" / "dynamic_phrases"
RAW_DIR = DATASET_DIR / "raw"
PROCESSED_DIR = DATASET_DIR / "processed"
NEAR_DUPLICATE_MAX_ABS = 0.01  # largest coordinate difference between two windows to call them near-duplicates
TEST_SHARE = 0.2
VAL_SHARE = 0.2
MIN_PARTICIPANTS_PER_SPLIT = 2


def assign_splits(participants: list[str]) -> dict[str, str]:
    """Deterministic participant-level split. Sorted order, so the result does not depend on file order.

    With fewer than three participants, everyone goes to train and the report says so.
    """
    ordered = sorted(set(participants))
    n = len(ordered)
    if n < 3:
        return {p: "train" for p in ordered}
    n_test = max(1, math.ceil(n * TEST_SHARE))
    n_val = max(1, math.ceil(n * VAL_SHARE))
    split = {}
    for index, participant in enumerate(ordered):
        if index < n_test:
            split[participant] = "test"
        elif index < n_test + n_val:
            split[participant] = "val"
        else:
            split[participant] = "train"
    return split


def window_digest(window: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(window, dtype=np.float32).tobytes()).hexdigest()


def near_duplicate_pairs(windows: np.ndarray, threshold: float = NEAR_DUPLICATE_MAX_ABS) -> list[tuple[int, int]]:
    """Index pairs (i < j) whose windows differ by at most `threshold` in every coordinate."""
    flat = windows.reshape(len(windows), -1)
    pairs = []
    for i in range(len(flat)):
        diff = np.max(np.abs(flat[i + 1:] - flat[i]), axis=1) if i + 1 < len(flat) else np.array([])
        for offset in np.where(diff <= threshold)[0]:
            pairs.append((i, i + 1 + int(offset)))
    return pairs


def load_raw_clips(raw_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    clips = []
    for path in sorted(raw_dir.rglob("*.json")):
        with open(path, encoding="utf-8") as handle:
            clips.append((path, json.load(handle)))
    return clips


def build(raw_dir: Path = RAW_DIR, out_dir: Path = PROCESSED_DIR, catalog_path: Path = CATALOG_PATH) -> dict[str, Any]:
    catalog = {entry["phrase"] for entry in json.loads(catalog_path.read_text(encoding="utf-8"))["phrases"]}
    rows: list[dict[str, Any]] = []
    accepted: list[dict[str, Any]] = []

    for path, clip in load_raw_clips(raw_dir):
        row = {
            "clip_id": clip.get("clip_id", path.stem),
            "phrase": clip.get("phrase", ""),
            "participant": clip.get("participant", ""),
            "session": clip.get("session", ""),
            "source_file": str(path.relative_to(raw_dir)).replace("\\", "/"),
            "status": "rejected",
            "reason": "",
            "split": "",
            "duration_s": "",
            "frames": len(clip.get("frames", [])),
            "fps_measured": "",
            "window_span_s": "",
            "window_max_gap_s": "",
            "window_sha256": "",
        }
        problems = validate_clip(clip, catalog)
        if problems:
            row["reason"] = " ".join(problems)
            rows.append(row)
            continue
        times, points, present = clip_arrays(clip)
        window, info = time_window(times, points, present, WINDOW_SECONDS, WINDOW_SAMPLES)
        row.update({
            "duration_s": round(clip_duration_seconds(clip), 3),
            "fps_measured": round((len(times) - 1) / times[-1], 2) if times[-1] > 0 else "",
            "window_span_s": info["span_s"],
            "window_max_gap_s": info["max_gap_s"],
            "window_sha256": window_digest(window),
        })
        if not info["gap_ok"]:
            row["reason"] = f"A gap of {info['max_gap_s']} s exceeds {MAX_GAP_SECONDS} s inside the window."
            rows.append(row)
            continue
        row["status"] = "accepted"
        rows.append(row)
        accepted.append({"row": row, "window": window})

    # Participant-level split from the accepted clips only.
    split_of = assign_splits([item["row"]["participant"] for item in accepted])
    for item in accepted:
        item["row"]["split"] = split_of[item["row"]["participant"]]

    # Exact duplicates: same window content.
    digest_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in accepted:
        digest_groups[item["row"]["window_sha256"]].append(item)
    exact = [
        {"window_sha256": digest, "clip_ids": [i["row"]["clip_id"] for i in group],
         "participants": sorted({i["row"]["participant"] for i in group}),
         "splits": sorted({i["row"]["split"] for i in group})}
        for digest, group in digest_groups.items() if len(group) > 1
    ]
    exact_cross_split = [e for e in exact if len(e["splits"]) > 1]

    # Near duplicates across splits: keep the copy in train, remove the others and report them.
    removed = []
    if accepted:
        windows = np.stack([item["window"] for item in accepted])
        for i, j in near_duplicate_pairs(windows):
            a, b = accepted[i], accepted[j]
            if a["row"]["split"] == b["row"]["split"] or a["row"]["status"] != "accepted" or b["row"]["status"] != "accepted":
                continue
            drop = b if b["row"]["split"] != "train" else a
            if drop["row"]["split"] == "train":
                continue
            drop["row"]["status"] = "rejected"
            drop["row"]["reason"] = f"Near-duplicate of {(a if drop is b else b)['row']['clip_id']} in another split."
            removed.append({"removed": drop["row"]["clip_id"], "kept": (a if drop is b else b)["row"]["clip_id"],
                            "removed_split": drop["row"]["split"]})

    kept = [item for item in accepted if item["row"]["status"] == "accepted"]
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_manifest(rows, out_dir / "manifest.csv")
    np.savez_compressed(
        out_dir / "windows.npz",
        X=np.stack([item["window"] for item in kept]) if kept else np.zeros((0, WINDOW_SAMPLES, 2, 21, 3), np.float32),
        y=np.array([item["row"]["phrase"] for item in kept]),
        split=np.array([item["row"]["split"] for item in kept]),
        clip_id=np.array([item["row"]["clip_id"] for item in kept]),
        participant=np.array([item["row"]["participant"] for item in kept]),
    )
    _write_split_table(split_of, out_dir / "split_table.csv")
    class_report = _class_report(rows, catalog, out_dir / "class_report.csv")
    leakage = {
        "exact_duplicate_windows": exact,
        "exact_duplicate_windows_across_splits": exact_cross_split,
        "near_duplicates_removed": removed,
        "policy": "Split is grouped by participant. Near-duplicate windows across splits are removed from the non-train split.",
        "near_duplicate_threshold": NEAR_DUPLICATE_MAX_ABS,
    }
    (out_dir / "leakage_report.json").write_text(json.dumps(leakage, indent=2), encoding="utf-8")

    summary = {
        "raw_clips": len(rows),
        "accepted": len(kept),
        "rejected": len(rows) - len(kept),
        "participants": len(split_of),
        "splits": dict(Counter(item["row"]["split"] for item in kept)),
        "exact_duplicates_across_splits": len(exact_cross_split),
        "near_duplicates_removed": len(removed),
        "classes_with_clips": sum(1 for c in class_report if c["clips_kept"] > 0),
        "classes_limited": sum(1 for c in class_report if c["limited"]),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _write_manifest(rows: list[dict[str, Any]], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else ["clip_id"])
        writer.writeheader()
        writer.writerows(rows)


def _write_split_table(split_of: dict[str, str], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["participant", "split"])
        for participant in sorted(split_of):
            writer.writerow([participant, split_of[participant]])


def _class_report(rows: list[dict[str, Any]], catalog: set[str], path: Path) -> list[dict[str, Any]]:
    report = []
    for phrase in sorted(catalog):
        mine = [r for r in rows if r["phrase"] == phrase]
        kept = [r for r in mine if r["status"] == "accepted"]
        per_split = {s: sum(1 for r in kept if r["split"] == s) for s in ("train", "val", "test")}
        participants_per_split = {
            s: len({r["participant"] for r in kept if r["split"] == s}) for s in ("train", "val", "test")
        }
        limited = any(participants_per_split[s] < MIN_PARTICIPANTS_PER_SPLIT for s in ("train", "val", "test"))
        durations = [r["duration_s"] for r in kept if r["duration_s"] != ""]
        report.append({
            "phrase": phrase,
            "clips_total": len(mine),
            "clips_kept": len(kept),
            "clips_rejected": len(mine) - len(kept),
            "participants": len({r["participant"] for r in kept}),
            "sessions": len({(r["participant"], r["session"]) for r in kept}),
            "train_clips": per_split["train"],
            "val_clips": per_split["val"],
            "test_clips": per_split["test"],
            "train_participants": participants_per_split["train"],
            "val_participants": participants_per_split["val"],
            "test_participants": participants_per_split["test"],
            "mean_duration_s": round(float(np.mean(durations)), 3) if durations else "",
            "limited": limited,
        })
    if report:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(report[0].keys()))
            writer.writeheader()
            writer.writerows(report)
    return report


if __name__ == "__main__":
    result = build()
    print(json.dumps(result, indent=2))
