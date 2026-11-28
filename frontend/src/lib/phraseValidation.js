// Live validation of the 11 static phrases. Experimental tester validation, not official signer verification.
// Scores come only from the existing /recognition/phrase/latest responses.

export const ATTEMPT_MS = 3000;

// The phrases the static phrase model can recognise. Must match the model's labels (checked by a backend test).
export const SUPPORTED_STATIC_PHRASES = Object.freeze([
  'change',
  'happy birthday',
  'keepsmile',
  'mistake',
  'opinion',
  'problem',
  'questions',
  'remember',
  'shift',
  'sick',
  'understand',
]);

// A poll result is a new sample only when the backend processed a new frame. Repeated polls of the same frame are not
// independent samples. Results with no frame sequence (errors) are never new frames.
export function isNewFrame(result, lastSequence) {
  if (!result || typeof result.frame_sequence !== 'number') return false;
  return result.frame_sequence !== lastSequence;
}

// Scores one attempt against the phrase the tester said they would sign.
//   correct       the majority of recognized frames is the expected phrase
//   incorrect     the majority of recognized frames is another phrase
//   uncertain     the hand was seen, but no frame cleared the threshold
//   unsupported   the phrase is not one the model recognises. Never counted as wrong.
//   no_prediction nothing usable: no hand, camera off, no model, or an error
export function scorePhraseAttempt(samples, expected) {
  const counts = new Map();
  const confidence = new Map();
  const statuses = new Map();
  for (const sample of samples) {
    statuses.set(sample.status, (statuses.get(sample.status) ?? 0) + 1);
    if (sample.status === 'recognized' && typeof sample.label === 'string') {
      counts.set(sample.label, (counts.get(sample.label) ?? 0) + 1);
      confidence.set(sample.label, Math.max(confidence.get(sample.label) ?? 0, sample.confidence ?? 0));
    }
  }
  const recognizedFrames = [...counts.values()].reduce((sum, value) => sum + value, 0);
  const base = {
    expected,
    recognized_frames: recognizedFrames,
    uncertain_frames: statuses.get('uncertain') ?? 0,
    total_samples: samples.length,
  };

  if (counts.size > 0) {
    const predicted = [...counts.entries()].sort((a, b) => b[1] - a[1] || confidence.get(b[0]) - confidence.get(a[0]))[0][0];
    return {
      ...base,
      predicted,
      outcome: predicted === expected ? 'correct' : 'incorrect',
      confidence: confidence.get(predicted),
      reason: '',
    };
  }
  if (statuses.get('unsupported')) {
    return { ...base, predicted: null, outcome: 'unsupported', confidence: null, reason: 'unsupported_phrase' };
  }
  if (statuses.get('uncertain')) {
    return { ...base, predicted: null, outcome: 'uncertain', confidence: null, reason: 'below_threshold' };
  }
  const reason = [...statuses.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'no_samples';
  return { ...base, predicted: null, outcome: 'no_prediction', confidence: null, reason };
}

// Per-phrase summary. Accuracy uses only correct and incorrect attempts. Unsupported attempts are reported separately.
export function summarizePhraseAttempts(attempts, phrases = SUPPORTED_STATIC_PHRASES) {
  const rowFor = (phrase, mine) => {
    const count = (outcome) => mine.filter((attempt) => attempt.outcome === outcome).length;
    const correct = count('correct');
    const incorrect = count('incorrect');
    const answered = correct + incorrect;
    return {
      phrase,
      attempts: mine.length,
      correct,
      incorrect,
      uncertain: count('uncertain'),
      unsupported: count('unsupported'),
      no_prediction: count('no_prediction'),
      accuracy: answered > 0 ? correct / answered : null,
    };
  };
  const rows = phrases.map((phrase) => rowFor(phrase, attempts.filter((attempt) => attempt.expected === phrase)));
  const extra = [...new Set(attempts.map((attempt) => attempt.expected))].filter((phrase) => !phrases.includes(phrase));
  const allRows = [...rows, ...extra.map((phrase) => rowFor(phrase, attempts.filter((attempt) => attempt.expected === phrase)))];
  const total = rowFor('all phrases', attempts);
  return { rows: allRows, total };
}

const CSV_COLUMNS = [
  'attempt', 'expected', 'predicted', 'outcome', 'confidence', 'recognized_frames', 'uncertain_frames', 'total_samples', 'reason',
];

export function phraseAttemptsToCsv(attempts) {
  const escape = (value) => {
    const text = value === null || value === undefined ? '' : String(value);
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const lines = [CSV_COLUMNS.join(',')];
  attempts.forEach((attempt, index) => {
    const row = { attempt: index + 1, ...attempt };
    lines.push(CSV_COLUMNS.map((column) => escape(
      column === 'confidence' && typeof row.confidence === 'number' ? row.confidence.toFixed(4) : row[column],
    )).join(','));
  });
  return `${lines.join('\n')}\n`;
}
