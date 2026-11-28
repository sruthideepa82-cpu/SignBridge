import { describe, expect, it } from 'vitest';
import {
  isNewFrame,
  phraseAttemptsToCsv,
  scorePhraseAttempt,
  SUPPORTED_STATIC_PHRASES,
  summarizePhraseAttempts,
} from './phraseValidation.js';

const rec = (label, confidence = 0.9) => ({ status: 'recognized', label, confidence });

describe('supported phrases', () => {
  it('lists the eleven static phrases the model recognises', () => {
    expect(SUPPORTED_STATIC_PHRASES).toEqual([
      'change', 'happy birthday', 'keepsmile', 'mistake', 'opinion', 'problem',
      'questions', 'remember', 'shift', 'sick', 'understand',
    ]);
  });

  it.each(SUPPORTED_STATIC_PHRASES)('scores "%s" correct when the model returns it', (phrase) => {
    const attempt = scorePhraseAttempt([rec(phrase, 0.8), rec(phrase, 0.9)], phrase);

    expect(attempt.outcome).toBe('correct');
    expect(attempt.predicted).toBe(phrase);
    expect(attempt.confidence).toBe(0.9);
  });

  it.each(SUPPORTED_STATIC_PHRASES)('scores "%s" incorrect when another phrase wins', (phrase) => {
    const other = SUPPORTED_STATIC_PHRASES.find((candidate) => candidate !== phrase);
    expect(scorePhraseAttempt([rec(other), rec(other)], phrase).outcome).toBe('incorrect');
  });
});

describe('scorePhraseAttempt outcomes', () => {
  it('records uncertain when the hand was seen but no frame cleared the threshold', () => {
    const attempt = scorePhraseAttempt([{ status: 'uncertain' }, { status: 'uncertain' }, { status: 'no_hand' }], 'change');

    expect(attempt.outcome).toBe('uncertain');
    expect(attempt.uncertain_frames).toBe(2);
    expect(attempt.reason).toBe('below_threshold');
  });

  it('records unsupported and never as incorrect', () => {
    const attempt = scorePhraseAttempt([{ status: 'unsupported' }], 'open');

    expect(attempt.outcome).toBe('unsupported');
    expect(attempt.outcome).not.toBe('incorrect');
  });

  it('keeps unsupported separate even when a recognised frame is also present', () => {
    // A recognized label in the same attempt still decides the outcome; unsupported only applies when nothing was recognized.
    expect(scorePhraseAttempt([{ status: 'unsupported' }, rec('change')], 'change').outcome).toBe('correct');
  });

  it.each([
    ['no_hand', 'no_hand'],
    ['camera_off', 'camera_off'],
    ['no_model', 'no_model'],
    ['error', 'error'],
  ])('records no_prediction for %s with the reason', (status, reason) => {
    const attempt = scorePhraseAttempt([{ status }, { status }], 'sick');

    expect(attempt.outcome).toBe('no_prediction');
    expect(attempt.reason).toBe(reason);
  });

  it('handles an attempt with no samples', () => {
    expect(scorePhraseAttempt([], 'shift')).toMatchObject({ outcome: 'no_prediction', reason: 'no_samples', total_samples: 0 });
  });

  it('ignores a recognized result without a label', () => {
    expect(scorePhraseAttempt([{ status: 'recognized' }], 'shift').outcome).toBe('no_prediction');
  });
});

describe('isNewFrame', () => {
  it('counts a result only when the backend processed a new frame', () => {
    expect(isNewFrame({ frame_sequence: 5 }, 4)).toBe(true);
    expect(isNewFrame({ frame_sequence: 5 }, 5)).toBe(false);
  });

  it('never treats a missing result or an error as a frame', () => {
    expect(isNewFrame(null, -1)).toBe(false);
    expect(isNewFrame({ status: 'error' }, -1)).toBe(false);
  });
});

describe('summarizePhraseAttempts', () => {
  it('gives per-phrase counts and accuracy over answered attempts only', () => {
    const summary = summarizePhraseAttempts([
      { expected: 'change', outcome: 'correct' },
      { expected: 'change', outcome: 'incorrect' },
      { expected: 'change', outcome: 'uncertain' },
      { expected: 'change', outcome: 'unsupported' },
      { expected: 'sick', outcome: 'no_prediction' },
    ]);
    const change = summary.rows.find((row) => row.phrase === 'change');
    const sick = summary.rows.find((row) => row.phrase === 'sick');

    expect(change).toMatchObject({ attempts: 4, correct: 1, incorrect: 1, uncertain: 1, unsupported: 1, accuracy: 0.5 });
    expect(sick.accuracy).toBeNull();
    expect(summary.total).toMatchObject({ attempts: 5, correct: 1, incorrect: 1, uncertain: 1, unsupported: 1, no_prediction: 1 });
  });

  it('lists all eleven supported phrases even with no attempts', () => {
    expect(summarizePhraseAttempts([]).rows).toHaveLength(11);
  });
});

describe('phraseAttemptsToCsv', () => {
  it('writes a header and one row per attempt, escaping commas and quotes', () => {
    const csv = phraseAttemptsToCsv([
      { expected: 'happy birthday', predicted: 'happy birthday', outcome: 'correct', confidence: 0.91234, recognized_frames: 6, uncertain_frames: 0, total_samples: 6, reason: '' },
      { expected: 'open', predicted: null, outcome: 'unsupported', confidence: null, recognized_frames: 0, uncertain_frames: 0, total_samples: 1, reason: 'a, "b"' },
    ]);
    const lines = csv.trim().split('\n');

    expect(lines[0]).toBe('attempt,expected,predicted,outcome,confidence,recognized_frames,uncertain_frames,total_samples,reason');
    expect(lines[1]).toBe('1,happy birthday,happy birthday,correct,0.9123,6,0,6,');
    expect(lines[2]).toBe('2,open,,unsupported,,0,0,1,"a, ""b"""');
  });
});
