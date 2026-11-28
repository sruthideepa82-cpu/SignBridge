import { EXPERIMENTAL_LABEL, pct } from './recognitionStatus.js';

export const NUMBER_DIGITS = Object.freeze(['0', '1', '2', '3', '4', '5', '6', '7', '8', '9']);

// Maps a /recognition/numbers/latest response to what the number panel may say. Only a 'recognized' status with a
// digit from 0 to 9 shows a digit. The number model is always labelled experimental, whatever the backend reports.
export function describeNumberRecognition(result, error, cameraLive) {
  if (error) {
    return { tone: 'danger', label: 'Numbers unavailable', digit: null, text: error };
  }
  if (!cameraLive) {
    return { tone: 'neutral', label: 'Camera off', digit: null, text: 'Start the camera to read numbers.' };
  }
  if (!result) {
    return { tone: 'neutral', label: 'Waiting', digit: null, text: 'Waiting for the first result.' };
  }
  switch (result.status) {
    case 'camera_off':
      return { tone: 'neutral', label: 'Camera off', digit: null, text: 'Start the camera to read numbers.' };
    case 'no_model':
      return {
        tone: 'warning',
        label: 'Number model not loaded',
        digit: null,
        text: result.detail ?? 'No number model is loaded, so no digit is shown.',
      };
    case 'no_hand':
      return { tone: 'warning', label: 'Waiting for hand', digit: null, text: 'Show one hand to the camera.' };
    case 'two_hands':
      return { tone: 'warning', label: 'Two hands', digit: null, text: result.detail ?? 'Show one hand to the camera.' };
    case 'uncertain':
      return {
        tone: 'warning',
        label: 'UNKNOWN',
        digit: null,
        text: result.confidence == null
          ? result.detail ?? 'This hand could not be classified. No digit is shown.'
          : `Confidence ${pct(result.confidence)} is below the ${pct(result.threshold)} threshold. No digit is shown.`,
      };
    case 'recognized':
      if (!NUMBER_DIGITS.includes(result.label)) {
        return { tone: 'warning', label: 'UNKNOWN', digit: null, text: 'The prediction was not a digit from 0 to 9. No digit is shown.' };
      }
      return {
        tone: 'warning',
        label: EXPERIMENTAL_LABEL,
        digit: result.label,
        text: `Confidence ${pct(result.confidence)}. Experimental prediction from a model trained on research-use images. Not signer-independent.`,
      };
    default:
      return { tone: 'neutral', label: 'Unknown status', digit: null, text: '' };
  }
}
