import { describe, expect, it } from 'vitest';
import { describeNumberRecognition, NUMBER_DIGITS } from './numberStatus.js';
import { EXPERIMENTAL_LABEL } from './recognitionStatus.js';

describe('describeNumberRecognition', () => {
  it('lists the ten digits and nothing else', () => {
    expect(NUMBER_DIGITS).toEqual(['0', '1', '2', '3', '4', '5', '6', '7', '8', '9']);
  });

  it('shows a digit only for a recognized result, labelled experimental', () => {
    const view = describeNumberRecognition(
      { status: 'recognized', label: '7', confidence: 0.91, threshold: 0.7, experimental: true },
      '',
      true,
    );

    expect(view.digit).toBe('7');
    expect(view.label).toBe(EXPERIMENTAL_LABEL);
    expect(view.text).toMatch(/Confidence 91%/);
    expect(view.text).toMatch(/Not signer-independent/);
  });

  it('keeps the experimental label even when the backend does not say so', () => {
    const view = describeNumberRecognition({ status: 'recognized', label: '3', confidence: 0.8, threshold: 0.7 }, '', true);

    expect(view.label).toBe(EXPERIMENTAL_LABEL);
  });

  it('never shows a digit for an uncertain result', () => {
    const view = describeNumberRecognition(
      { status: 'uncertain', confidence: 0.4, threshold: 0.7, experimental: true },
      '',
      true,
    );

    expect(view.digit).toBeNull();
    expect(view.label).toBe('UNKNOWN');
    expect(view.text).toMatch(/below the 70% threshold/);
  });

  it('never shows a label that is not a digit', () => {
    const view = describeNumberRecognition({ status: 'recognized', label: 'A', confidence: 0.99, threshold: 0.7 }, '', true);

    expect(view.digit).toBeNull();
    expect(view.label).toBe('UNKNOWN');
  });

  it('reports a missing model without guessing', () => {
    const view = describeNumberRecognition(
      { status: 'no_model', detail: 'No trained model found.', threshold: 0.7 },
      '',
      true,
    );

    expect(view.digit).toBeNull();
    expect(view.label).toBe('Number model not loaded');
    expect(view.text).toBe('No trained model found.');
  });

  it('asks for a hand when none is visible', () => {
    const view = describeNumberRecognition({ status: 'no_hand', threshold: 0.7 }, '', true);

    expect(view.digit).toBeNull();
    expect(view.text).toMatch(/Show one hand/);
  });

  it('shows the camera as off before the camera is running', () => {
    const view = describeNumberRecognition(null, '', false);

    expect(view.label).toBe('Camera off');
    expect(view.digit).toBeNull();
  });

  it('shows the request error when the backend cannot be reached', () => {
    const view = describeNumberRecognition(null, 'Backend unreachable', true);

    expect(view.label).toBe('Numbers unavailable');
    expect(view.text).toBe('Backend unreachable');
    expect(view.digit).toBeNull();
  });
});
