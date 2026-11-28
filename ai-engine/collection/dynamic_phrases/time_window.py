"""Time-based 32-sample windows from timestamped landmark frames.

Rule (the one proposed in the Phase 0 timing report, to be used for both training and serving):
- A clip longer than `window_seconds` keeps its last `window_seconds` (the most recent part, as serving sees it).
- A shorter clip is used whole.
- The chosen span is resampled to `samples` evenly spaced times by linear interpolation over time.
- A hand that is absent at a sample time is zero, as in signbridge_training/01_extract_landmarks.py.

The production serving path does not use this yet. Training and serving must use the same rule before a model is
promoted, so this module is the single place the rule is written.
"""

import numpy as np

WINDOW_SECONDS = 3.6
WINDOW_SAMPLES = 32
MAX_GAP_SECONDS = 0.25


def time_window(
    times: np.ndarray,
    points: np.ndarray,
    present: np.ndarray,
    window_seconds: float = WINDOW_SECONDS,
    samples: int = WINDOW_SAMPLES,
) -> tuple[np.ndarray, dict]:
    """Return a (samples, 2, 21, 3) float32 window and a dict describing how it was built."""
    if len(times) < 2:
        raise ValueError("A window needs at least two timestamped frames.")
    end = float(times[-1])
    duration = end - float(times[0])
    start = max(float(times[0]), end - window_seconds) if duration > window_seconds else float(times[0])
    grid = np.linspace(start, end, samples)

    window = np.zeros((samples, 2, 21, 3), dtype=np.float32)
    frames_in_span = int(np.sum((times >= start) & (times <= end)))
    max_gap = 0.0
    for slot in range(2):
        seen = np.where(present[:, slot])[0]
        if seen.size < 2:
            continue
        t = times[seen]
        span_gaps = np.diff(t[(t >= start) & (t <= end)])
        if span_gaps.size:
            max_gap = max(max_gap, float(span_gaps.max()))
        values = points[seen, slot].reshape(seen.size, -1)
        inside = (grid >= t[0]) & (grid <= t[-1])
        columns = np.empty((samples, values.shape[1]), dtype=np.float64)
        for column in range(values.shape[1]):
            columns[:, column] = np.interp(grid, t, values[:, column])
        window[inside, slot] = columns[inside].reshape(-1, 21, 3)

    info = {
        "window_start_s": round(start, 4),
        "window_end_s": round(end, 4),
        "span_s": round(end - start, 4),
        "frames_in_span": frames_in_span,
        "max_gap_s": round(max_gap, 4),
        "gap_ok": max_gap <= MAX_GAP_SECONDS,
    }
    return window, info
