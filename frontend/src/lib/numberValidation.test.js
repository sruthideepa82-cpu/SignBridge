import { describe, expect, it } from 'vitest';
import { attemptsToCsv, scoreAttempt, summarizeAttempts } from './numberValidation.js';

const rec = (label, confidence = 0.9) => ({ status: 'recognized', label, confidence });

describe('scoreAttempt', () => {
  it('scores correct when the most frequent recognized digit is the expected one', () => {
    const attempt = scoreAttempt([rec('4', 0.8), rec('4', 0.95), rec('9'), { status: 'no_hand' }], '4');

    expect(attempt.predicted).toBe('4');
    expect(attempt.outcome).toBe('correct');
    expect(attempt.confidence).toBe(0.95);
    expect(attempt.recognized_frames).toBe(3);
    expect(attempt.total_frames).toBe(4);
  });

  it('scores incorrect when another digit wins', () => {
    expect(scoreAttempt([rec('7'), rec('7'), rec('1')], '1').outcome).toBe('incorrect');
  });

  it('reports no prediction, with the commonest status, when no frame was recognized', () => {
    const attempt = scoreAttempt([{ status: 'uncertain', confidence: 0.3 }, { status: 'uncertain' }], '2');

    expect(attempt.outcome).toBe('no_prediction');
    expect(attempt.predicted).toBeNull();
    expect(attempt.reason).toBe('uncertain');
  });

  it('never counts a recognized label that is not a digit', () => {
    const attempt = scoreAttempt([{ status: 'recognized', label: 'A', confidence: 0.99 }], '3');

    expect(attempt.outcome).toBe('no_prediction');
  });

  it('handles an attempt with no frames at all', () => {
    expect(scoreAttempt([], '0')).toMatchObject({ outcome: 'no_prediction', reason: 'no_samples', total_frames: 0 });
  });
});

describe('summarizeAttempts', () => {
  it('reports accuracy per digit only over answered attempts', () => {
    const summary = summarizeAttempts([
      { expected: '5', outcome: 'correct' },
      { expected: '5', outcome: 'incorrect' },
      { expected: '5', outcome: 'no_prediction' },
      { expected: '8', outcome: 'no_prediction' },
    ]);
    const five = summary.rows.find((row) => row.digit === '5');
    const eight = summary.rows.find((row) => row.digit === '8');

    expect(five).toMatchObject({ attempts: 3, correct: 1, incorrect: 1, no_prediction: 1, accuracy: 0.5 });
    expect(eight.accuracy).toBeNull();
    expect(summary.total).toMatchObject({ attempts: 4, correct: 1, incorrect: 1, no_prediction: 2, accuracy: 0.5 });
  });

  it('lists all ten digits even when none were attempted', () => {
    expect(summarizeAttempts([]).rows).toHaveLength(10);
  });
});

describe('attemptsToCsv', () => {
  it('writes one row per attempt with a header and escapes text', () => {
    const csv = attemptsToCsv([
      { expected: '1', predicted: '1', outcome: 'correct', confidence: 0.812345, recognized_frames: 4, total_frames: 5, reason: '' },
      { expected: '2', predicted: null, outcome: 'no_prediction', confidence: null, recognized_frames: 0, total_frames: 3, reason: 'no_hand, "left"' },
    ]);
    const lines = csv.trim().split('\n');

    expect(lines[0]).toBe('attempt,expected,predicted,outcome,confidence,recognized_frames,total_frames,reason');
    expect(lines[1]).toBe('1,1,1,correct,0.8123,4,5,');
    expect(lines[2]).toBe('2,2,,no_prediction,,0,3,"no_hand, ""left"""');
  });
});
