"""Train the ISL number classifier (0-9) from the existing static-image landmark features.

Inputs (read-only):
  ai-engine/dataset/public/isl_static/features63.npz   63 values per detected hand image (normalize_hand)
  ai-engine/dataset/public/isl_static/inventory.csv    per-image category, label, age group and sleeve type

Validation: leave-one-age-group-out. The dataset folders are Kids, Teenagers and Adults. Each age group holds
different people, so holding one group out tests generalisation to people not seen in training. Sleeve variants
of the same person sit in the same age group, so they are never split across train and test. The number of
distinct people is not published, so this is a grouping by age, not a signer-independent split.

Outputs (experiments only; never the production model folder):
  ai-engine/experiments/numbers_v1/numbers_classifier.joblib
  ai-engine/experiments/numbers_v1/metrics.json
  ai-engine/experiments/numbers_v1/confusion_matrix.csv

Usage (from the repository root):
  backend\\.venv\\Scripts\\python.exe ai-engine\\training\\numbers\\train_numbers_classifier.py
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support

HERE = Path(__file__).resolve()
AI_ENGINE = HERE.parents[2]
REPO = AI_ENGINE.parent
sys.path.insert(0, str(AI_ENGINE / "training"))

from output_guard import check_output_path, experiment_dir  # noqa: E402

ISL_STATIC = AI_ENGINE / "dataset" / "public" / "isl_static"
FEATURES = ISL_STATIC / "features63.npz"
INVENTORY = ISL_STATIC / "inventory.csv"
OUT_DIR = experiment_dir("numbers_v1")
FEATURE_COUNT = 63
LABELS = [str(d) for d in range(10)]
RANDOM_STATE = 0
THRESHOLD = 0.7


def load_rows():
    data = np.load(FEATURES)
    X = data["X"].astype(np.float32)
    file_ids = data["file_id"].astype(np.int64)
    rows = {}
    with open(INVENTORY, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rows[int(row["file_id"])] = row
    keep_X, keep_y, keep_group, keep_sha = [], [], [], []
    for vector, file_id in zip(X, file_ids):
        row = rows.get(int(file_id))
        if row is None or row["category"] != "numeral" or row["label"] not in LABELS:
            continue
        if row["feature_ok"] != "True":
            continue
        keep_X.append(vector)
        keep_y.append(row["label"])
        keep_group.append(row["age_group"])
        keep_sha.append(row["sha256"])
    return np.stack(keep_X), np.array(keep_y), np.array(keep_group), keep_sha


def make_model():
    return RandomForestClassifier(n_estimators=400, n_jobs=-1, random_state=RANDOM_STATE)


def balanced_weights(y):
    counts = Counter(y.tolist())
    total = len(y)
    return np.array([total / (len(counts) * counts[label]) for label in y.tolist()])


def evaluate(X, y, groups, sha):
    fold_results = []
    all_true, all_pred, all_conf = [], [], []
    shas_train_all = {}
    for held in sorted(set(groups)):
        test = groups == held
        train = ~test
        train_shas = set(np.array(sha)[train].tolist())
        test_shas = set(np.array(sha)[test].tolist())
        leaked = len(train_shas & test_shas)
        model = make_model()
        model.fit(X[train], y[train], sample_weight=balanced_weights(y[train]))
        proba = model.predict_proba(X[test])
        best = np.argmax(proba, axis=1)
        pred = model.classes_[best]
        conf = proba[np.arange(len(best)), best]
        accepted = conf >= THRESHOLD
        accuracy = accuracy_score(y[test], pred)
        macro_f1 = f1_score(y[test], pred, average="macro", labels=LABELS, zero_division=0)
        fold_results.append({
            "held_out_age_group": held,
            "train_images": int(train.sum()),
            "test_images": int(test.sum()),
            "exact_duplicate_hashes_shared_with_train": int(leaked),
            "accuracy": round(float(accuracy), 4),
            "macro_f1": round(float(macro_f1), 4),
            "accepted_at_threshold": int(accepted.sum()),
            "accuracy_of_accepted": round(float(accuracy_score(y[test][accepted], pred[accepted])), 4) if accepted.any() else None,
        })
        all_true.extend(y[test].tolist())
        all_pred.extend(pred.tolist())
        all_conf.extend(conf.tolist())
    return fold_results, np.array(all_true), np.array(all_pred), np.array(all_conf)


def main():
    check_output_path(OUT_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    X, y, groups, sha = load_rows()
    print(f"numeral images with features: {len(y)}  per class: {dict(sorted(Counter(y.tolist()).items()))}")
    print(f"age groups: {dict(Counter(groups.tolist()))}")

    folds, true, pred, conf = evaluate(X, y, groups, sha)
    pooled_acc = accuracy_score(true, pred)
    pooled_f1 = f1_score(true, pred, average="macro", labels=LABELS, zero_division=0)
    p, r, f, support = precision_recall_fscore_support(true, pred, labels=LABELS, zero_division=0)
    per_class = {
        label: {
            "precision": round(float(p[i]), 4),
            "recall": round(float(r[i]), 4),
            "f1": round(float(f[i]), 4),
            "support": int(support[i]),
        }
        for i, label in enumerate(LABELS)
    }
    matrix = confusion_matrix(true, pred, labels=LABELS)
    np.savetxt(OUT_DIR / "confusion_matrix.csv", matrix, fmt="%d", delimiter=",")

    final = make_model()
    final.fit(X, y, sample_weight=balanced_weights(y))
    assert list(final.classes_) == LABELS, final.classes_
    bundle = {
        "model": final,
        "labels": LABELS,
        "classes": LABELS,
        "feature_count": FEATURE_COUNT,
        "version": 1,
        "verification": "unverified_dataset",
        "experimental": True,
        "research_only": True,
        "source": "isl_static features63.npz (Mendeley static ISL image set, research-use terms)",
        "validation": "leave-one-age-group-out",
        "signer_independent": False,
        "caveat": "Validated by age group only. Number of people is not published. Research use only.",
    }
    joblib.dump(bundle, OUT_DIR / "numbers_classifier.joblib")

    metrics = {
        "classes": LABELS,
        "images": int(len(y)),
        "folds": folds,
        "pooled_accuracy": round(float(pooled_acc), 4),
        "pooled_macro_f1": round(float(pooled_f1), 4),
        "per_class": per_class,
        "threshold": THRESHOLD,
        "confusion_matrix_rows_true_cols_pred": LABELS,
        "signer_independent": False,
        "caveat": bundle["caveat"],
        "license_note": "Mendeley static set: research use only. Not for product use.",
    }
    (OUT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps({k: metrics[k] for k in ("pooled_accuracy", "pooled_macro_f1")}, indent=2))
    for fold in folds:
        print(fold)
    print("per class:", json.dumps(per_class))
    print(f"saved to {OUT_DIR}")


if __name__ == "__main__":
    main()
