# Dynamic phrase recording: instructions

This workflow records landmark sequences for the 28 dynamic phrases in `ai-engine/dataset/dynamic_phrases/catalog.json`.
It stores hand landmarks and frame times only. It never stores images, audio or names.

## Before any recording

1. **Consent.** Each participant signs a consent record outside this repository. Use a consent reference such as
   `C-2026-001`. Do not record anyone who has not consented. The consent form in `ai-engine/dataset/templates/` is a
   draft and needs ethics approval before use.
2. **Pseudonym.** Give each participant an ID such as `P001`. Keep the mapping from pseudonym to person offline and
   separate from the data. Do not put names in any file.
3. **Catalog.** Run `dynamic_catalog.py` once. It writes `ai-engine/dataset/dynamic_phrases/catalog.json`. Every phrase is
   `candidate_unverified`. Recording does not verify a phrase.
4. **Environment.** Use the backend's Python environment: `backend\.venv\Scripts\python.exe`.

## Recording one clip

Run from the repository root. Use one command per clip:

```
backend\.venv\Scripts\python.exe ai-engine\collection\dynamic_phrases\record_clip.py ^
    --phrase "good morning" --participant P001 --consent-ref C-2026-001 --session 1 ^
    --seconds 3 --camera 0 --lighting "daylight" --background "plain wall" --distance "arm length"
```

- `--seconds`: how long to record. Use 2 to 4 seconds. A clip must last between 1.5 and 8 seconds.
- `--camera N` records from a webcam. `--video FILE` reads a video the participant has already recorded with consent.
- `--lighting`, `--background`, `--distance`, `--camera-note`: free text (80 characters at most) describing the conditions.
- The recorder refuses a clip that fails validation and prints the reason. It never overwrites a clip.

## What the participant does

- Starts from a rest position, performs the phrase once, then returns to rest.
- Stays in frame with the signing hand visible in at least 30% of frames. Clips with less are rejected.
- Repeats the phrase in separate clips rather than in one long clip.

## Sessions and coverage (planning targets, not requirements)

| Item | Target |
| --- | --- |
| Participants | At least 6, each with an offline consent record |
| Sessions per participant | 3, on different days |
| Clips per phrase per session | 5 |
| Conditions | Vary lighting, background and distance between sessions. Log them in `--lighting`, `--background`, `--distance`. |

These targets are planning numbers. The manifest report states what was actually collected.

## Building the manifest

```
backend\.venv\Scripts\python.exe ai-engine\collection\dynamic_phrases\build_dynamic_manifest.py
```

This writes into `ai-engine/dataset/dynamic_phrases/processed/`:

- `manifest.csv`: every clip, with status, split, duration, frame count and the reason for any rejection.
- `windows.npz`: the 32-sample time-based windows and their labels, splits and participants.
- `split_table.csv`: participant to split. Splits are grouped by participant, so one person never appears in two splits.
- `class_report.csv`: per phrase, the clips, participants and sessions, and the split counts. `limited` is true when
  any split has fewer than two participants.
- `leakage_report.json`: exact and near-duplicate windows, and what was removed from which split.
- `summary.json`: totals.

## Rules the pipeline enforces

- Only pseudonyms and consent references are accepted.
- Phrases must be in the catalog.
- Frame times must strictly increase. Clips must last 1.5 to 8 seconds.
- Hands must be visible in at least 30% of frames.
- Every clip is marked `candidate_unverified`. A clip marked otherwise is rejected.
- Near-duplicate windows across splits are removed from the non-train split and listed in `leakage_report.json`.
- Raw recordings are never rewritten by the manifest build.

## What not to do

- Do not record without consent, or record people who have withdrawn consent.
- Do not add names, photos, audio or video to the dataset folder.
- Do not edit `raw/` by hand. To remove a participant, delete their clips and rebuild the manifest; record the removal.
- Do not describe any phrase as verified or recognised on the strength of these recordings.
- Do not train a dynamic model until the class report shows enough participants per split for an honest evaluation.
