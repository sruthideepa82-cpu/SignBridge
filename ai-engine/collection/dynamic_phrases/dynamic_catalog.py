"""Build the catalog of dynamic phrases from the existing phrase inventory.

Reads ai-engine/dataset/public/isl_phrases/phrase_inventory.csv (read-only) and writes
ai-engine/dataset/dynamic_phrases/catalog.json (git-ignored, generated). Every phrase starts with the status
candidate_unverified. Nothing here marks a phrase as verified.

Usage (repository root):  python ai-engine\\collection\\dynamic_phrases\\dynamic_catalog.py
"""

import csv
import json
from pathlib import Path

AI_ENGINE_DIR = Path(__file__).resolve().parents[2]
INVENTORY = AI_ENGINE_DIR / "dataset" / "public" / "isl_phrases" / "phrase_inventory.csv"
OUT_DIR = AI_ENGINE_DIR / "dataset" / "dynamic_phrases"
CATALOG_PATH = OUT_DIR / "catalog.json"

NOTES = {
    "open": "Marked dynamic in the inventory, but the earlier 27-name approved list left it out. Confirm before any headline result.",
}


def build_catalog(inventory_path: Path = INVENTORY) -> dict:
    with open(inventory_path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    dynamic = sorted(row["phrase"] for row in rows if row["motion_class"] == "DYNAMIC")
    entries = [
        {
            "phrase": phrase,
            "folder_name": phrase.replace(" ", "_"),
            "status": "candidate_unverified",
            "source": "phrase_inventory.csv motion_class=DYNAMIC",
            "note": NOTES.get(phrase, ""),
        }
        for phrase in dynamic
    ]
    return {
        "schema_version": 1,
        "count": len(entries),
        "source": "ai-engine/dataset/public/isl_phrases/phrase_inventory.csv",
        "verification": "none. Every phrase is candidate_unverified until a qualified ISL signer records a review.",
        "phrases": entries,
    }


def write_catalog(path: Path = CATALOG_PATH) -> dict:
    catalog = build_catalog()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    return catalog


if __name__ == "__main__":
    result = write_catalog()
    print(f"wrote {result['count']} dynamic phrases to {CATALOG_PATH}")
