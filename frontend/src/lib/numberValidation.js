import { NUMBER_DIGITS } from './numberStatus.js';

// One validation attempt: the user signs a chosen digit for ATTEMPT_MS while the number endpoint is polled. The
// attempt is scored from the frames the model returned. Only real live results should be recorded with this tool.
export const ATTEMPT_MS = 3000;

// Scores one attempt. The predicted digit is the one the model returned most often in 'recognized' frames. When no frame
// was recognised, the attempt is 'no_prediction' and the most common status is given as the reason.
export function scoreAttempt(samples, expected) {
  const counts = new Map();
  const bestConfidence = new Map();
  const statuses = new Map();
  for (const sample of samples) {
    statuses.set(sample.status, (statuses.get(sample.status) ?? 0) + 1);
    if (sample.status === 'recognized' && NUMBER_DIGITS.includes(sample.label)) {
      counts.set(sample.label, (counts.get(sample.label) ?? 0) + 1);
      bestConfidence.set(sample.label, Math.max(bestConfidence.get(sample.label) ?? 0, sample.confidence ?? 0));
    }
  }
  const recognizedFrames = [...counts.values()].reduce((sum, value) => sum + value, 0);
  const base = { expected, recognized_frames: recognizedFrames, total_frames: samples.length };

  if (counts.size === 0) {
    const reason = [...statuses.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'no_samples';
    return { ...base, predicted: null, outcome: 'no_prediction', confidence: null, reason };
  }
  const predicted = [...counts.entries()].sort((a, b) => b[1] - a[1] || bestConfidence.get(b[0]) - bestConfidence.get(a[0]))[0][0];
  return {
    ...base,
    predicted,
    outcome: predicted === expected ? 'correct' : 'incorrect',
    confidence: bestConfidence.get(predicted),
    reason: '',
  };
}

// Per-digit summary. Accuracy counts only attempts that produced a digit, and is null when there are none.
export function summarizeAttempts(attempts) {
  const rows = NUMBER_DIGITS.map((digit) => {
    const mine = attempts.filter((attempt) => attempt.expected === digit);
    const correct = mine.filter((attempt) => attempt.outcome === 'correct').length;
    const incorrect = mine.filter((attempt) => attempt.outcome === 'incorrect').length;
    const noPrediction = mine.filter((attempt) => attempt.outcome === 'no_prediction').length;
    const answered = correct + incorrect;
    return {
      digit,
      attempts: mine.length,
      correct,
      incorrect,
      no_prediction: noPrediction,
      accuracy: answered > 0 ? correct / answered : null,
    };
  });
  const answered = rows.reduce((sum, row) => sum + row.correct + row.incorrect, 0);
  const correct = rows.reduce((sum, row) => sum + row.correct, 0);
  return {
    rows,
    total: {
      attempts: attempts.length,
      correct,
      incorrect: rows.reduce((sum, row) => sum + row.incorrect, 0),
      no_prediction: rows.reduce((sum, row) => sum + row.no_prediction, 0),
      accuracy: answered > 0 ? correct / answered : null,
    },
  };
}

const CSV_COLUMNS = ['attempt', 'expected', 'predicted', 'outcome', 'confidence', 'recognized_frames', 'total_frames', 'reason'];

export function attemptsToCsv(attempts) {
  const escape = (value) => {
    const text = value === null || value === undefined ? '' : String(value);
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const lines = [CSV_COLUMNS.join(',')];
  attempts.forEach((attempt, index) => {
    const row = { attempt: index + 1, ...attempt };
    lines.push(CSV_COLUMNS.map((column) => escape(column === 'confidence' && typeof row.confidence === 'number' ? row.confidence.toFixed(4) : row[column])).join(','));
  });
  return `${lines.join('\n')}\n`;
}
