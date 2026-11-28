import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import StaticPhraseValidationPage from './StaticPhraseValidationPage.jsx';
import { getPhraseModel, getPhraseRecognition } from '../services/recognitionService.js';
import { SUPPORTED_STATIC_PHRASES } from '../lib/phraseValidation.js';

const cameraState = { status: 'live', errorMessage: '', streamUrl: '/api/camera/stream', startCamera: vi.fn(), stopCamera: vi.fn(), handleStreamError: vi.fn() };
const MODEL = {
  available: true,
  error: null,
  labels: SUPPORTED_STATIC_PHRASES,
  excluded_phrases: { open: 'needs movement', again: 'needs movement' },
  threshold: 0.7,
  experimental: true,
  verification: 'unverified_dataset',
  citation: null,
  limitations: [],
};

vi.mock('../hooks/useCamera.js', () => ({
  default: () => cameraState,
  CAMERA_STATUS: { IDLE: 'idle', STARTING: 'starting', LIVE: 'live', ERROR: 'error' },
}));
vi.mock('../services/recognitionService.js', async (importOriginal) => ({
  ...(await importOriginal()),
  getPhraseRecognition: vi.fn(),
  getPhraseModel: vi.fn(),
}));

// Each poll is a new processed frame, with the response built from the phrase the hook asked about.
function scriptedResponses(respond) {
  let frame = 0;
  getPhraseRecognition.mockImplementation(async ({ phrase } = {}) => {
    frame += 1;
    return { frame_sequence: frame, threshold: 0.7, experimental: true, verification: 'unverified_dataset', ...respond(phrase) };
  });
}

function renderPage() {
  return render(
    <MemoryRouter>
      <StaticPhraseValidationPage />
    </MemoryRouter>,
  );
}

async function runAttempt(phrase) {
  fireEvent.click(screen.getByRole('button', { name: phrase }));
  fireEvent.click(screen.getByRole('button', { name: new RegExp(`Record 3-second attempt for "${phrase}"`) }));
  await advance(3200);
}

// Advance fake time in 100 ms steps, each in its own act, so React renders every poll as it would in the browser.
async function advance(ms) {
  for (let elapsed = 0; elapsed < ms; elapsed += 100) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
  }
}

function totalRow() {
  return within(screen.getByTestId('phrase-validation-table')).getAllByRole('row').at(-1);
}

function rowFor(phrase) {
  return within(screen.getByTestId('phrase-validation-table')).getAllByRole('row').find((candidate) => within(candidate).queryAllByRole('cell')[0]?.textContent === phrase);
}

describe('StaticPhraseValidationPage', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    cameraState.status = 'live';
    getPhraseModel.mockResolvedValue(MODEL);
    getPhraseRecognition.mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it('is labelled as experimental tester validation, not signer verification', async () => {
    scriptedResponses(() => ({ status: 'no_hand' }));
    renderPage();

    expect(screen.getByRole('note')).toHaveTextContent('Experimental tester validation');
    expect(screen.getByRole('note')).toHaveTextContent('not official signer verification');
  });

  it('lists exactly the eleven supported phrases', () => {
    scriptedResponses(() => ({ status: 'no_hand' }));
    renderPage();

    const group = screen.getByRole('group', { name: 'Supported phrase' });
    expect(within(group).getAllByRole('button').map((button) => button.textContent)).toEqual(SUPPORTED_STATIC_PHRASES);
  });

  it('records a correct prediction for each of the 11 supported phrases', async () => {
    scriptedResponses((phrase) => ({ status: 'recognized', label: phrase, confidence: 0.9 }));
    renderPage();
    await advance(300);

    for (const phrase of SUPPORTED_STATIC_PHRASES) {
      await runAttempt(phrase);
    }

    for (const phrase of SUPPORTED_STATIC_PHRASES) {
      expect(rowFor(phrase)).toBeTruthy();
      expect(within(rowFor(phrase)).getAllByRole('cell')[2]).toHaveTextContent('1');
    }
    expect(totalRow()).toHaveTextContent('Overall');
    expect(within(totalRow()).getAllByRole('cell')[1]).toHaveTextContent('11');
    expect(within(totalRow()).getAllByRole('cell')[2]).toHaveTextContent('11');
    expect(within(totalRow()).getAllByRole('cell')[7]).toHaveTextContent('100%');
  }, 60000); // Eleven full three-second attempts, advanced in 100 ms steps, take longer than the default 5 s.

  it('records an incorrect prediction when another phrase is returned', async () => {
    scriptedResponses(() => ({ status: 'recognized', label: 'sick', confidence: 0.8 }));
    renderPage();
    await advance(300);

    await runAttempt('change');

    expect(within(rowFor('change')).getAllByRole('cell')[3]).toHaveTextContent('1');
    expect(within(rowFor('change')).getAllByRole('cell')[7]).toHaveTextContent('0%');
  });

  it('records uncertain predictions separately', async () => {
    scriptedResponses(() => ({ status: 'uncertain', confidence: 0.4 }));
    renderPage();
    await advance(300);

    await runAttempt('shift');

    expect(within(rowFor('shift')).getAllByRole('cell')[4]).toHaveTextContent('1');
    expect(within(rowFor('shift')).getAllByRole('cell')[2]).toHaveTextContent('0');
    expect(within(rowFor('shift')).getAllByRole('cell')[7]).toHaveTextContent('–');
  });

  it('records an unsupported phrase as unsupported, never as incorrect', async () => {
    scriptedResponses((phrase) => (phrase === 'open' ? { status: 'unsupported', detail: 'needs movement' } : { status: 'no_hand' }));
    renderPage();
    await advance(300);

    fireEvent.change(screen.getByLabelText(/Unsupported test/), { target: { value: 'open' } });
    fireEvent.click(screen.getByRole('button', { name: /Record 3-second attempt for "open"/ }));
    await advance(3200);

    expect(totalRow()).toHaveTextContent('Overall');
    expect(within(totalRow()).getAllByRole('cell')[3]).toHaveTextContent('0');
    expect(within(totalRow()).getAllByRole('cell')[5]).toHaveTextContent('1');
  });

  it('records no_prediction when no hand is seen', async () => {
    scriptedResponses(() => ({ status: 'no_hand' }));
    renderPage();
    await advance(300);

    await runAttempt('mistake');

    expect(within(rowFor('mistake')).getAllByRole('cell')[6]).toHaveTextContent('1');
  });

  it('counts repeated polls of the same frame only once', async () => {
    // The backend returns the same frame (7) on every poll, so the window holds one genuine sample.
    const createObjectURL = vi.fn(() => 'blob:test');
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }));
    // Frame 7 is the last frame before recording starts. From the start, every poll repeats frame 8, which is new once.
    let started = false;
    getPhraseRecognition.mockImplementation(async () => ({
      status: 'recognized', label: 'change', confidence: 0.9, frame_sequence: started ? 8 : 7, threshold: 0.7,
    }));
    renderPage();
    await advance(300);

    fireEvent.click(screen.getByRole('button', { name: /Record 3-second attempt for "change"/ }));
    started = true;
    await advance(3200);
    expect(getPhraseRecognition.mock.calls.length).toBeGreaterThan(5);

    fireEvent.click(screen.getByRole('button', { name: /Export CSV/ }));
    const text = await createObjectURL.mock.calls[0][0].text();
    const row = text.trim().split('\n')[1].split(',');
    expect(row[5]).toBe('1');
    expect(row[7]).toBe('1');
    vi.unstubAllGlobals();
  });

  it('turns API failures into no_prediction and keeps the page usable', async () => {
    getPhraseRecognition.mockRejectedValue(Object.assign(new Error('Backend unreachable'), { code: 'backend_unreachable' }));
    renderPage();
    await advance(300);

    await runAttempt('problem');

    expect(within(rowFor('problem')).getAllByRole('cell')[6]).toHaveTextContent('1');
  });

  it('shows the phrase model status even while the camera is off', async () => {
    cameraState.status = 'idle';
    scriptedResponses(() => ({ status: 'camera_off' }));
    renderPage();
    await advance(300);

    expect(screen.getByTestId('phrase-model-status')).toHaveTextContent('Experimental – Unverified Dataset');
    expect(screen.getByTestId('phrase-model-status')).not.toHaveTextContent('Checking');
  });

  it('keeps recording disabled while the camera is off', () => {
    cameraState.status = 'idle';
    scriptedResponses(() => ({ status: 'camera_off' }));
    renderPage();

    expect(screen.getByRole('button', { name: /Record 3-second attempt/ })).toBeDisabled();
    expect(screen.getByText('Start the camera to record attempts.')).toBeInTheDocument();
  });

  it('keeps recording disabled and explains it when the phrase model is missing', async () => {
    getPhraseModel.mockResolvedValue({ available: false, error: 'No phrase model found.', labels: [], excluded_phrases: {} });
    scriptedResponses(() => ({ status: 'no_model', detail: 'No phrase model found.' }));
    renderPage();
    await advance(300);

    expect(screen.getByRole('button', { name: /Record 3-second attempt/ })).toBeDisabled();
    expect(screen.getByTestId('phrase-model-status')).toHaveTextContent('Phrase model unavailable');
  });

  it('does not allow a second recording while one is running', async () => {
    scriptedResponses(() => ({ status: 'recognized', label: 'keepsmile', confidence: 0.9 }));
    renderPage();
    await advance(300);

    fireEvent.click(screen.getByRole('button', { name: 'keepsmile' }));
    fireEvent.click(screen.getByRole('button', { name: /Record 3-second attempt for "keepsmile"/ }));

    expect(screen.getByRole('button', { name: /Recording "keepsmile"/ })).toBeDisabled();
    await advance(3200);
  });

  it('exports the attempts as CSV', async () => {
    const createObjectURL = vi.fn(() => 'blob:test');
    const revokeObjectURL = vi.fn();
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL }));
    scriptedResponses(() => ({ status: 'recognized', label: 'questions', confidence: 0.9 }));
    renderPage();
    await advance(300);
    await runAttempt('questions');

    fireEvent.click(screen.getByRole('button', { name: /Export CSV/ }));

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    const blob = createObjectURL.mock.calls[0][0];
    const text = await blob.text();
    expect(text.split('\n')[0]).toBe('attempt,expected,predicted,outcome,confidence,recognized_frames,uncertain_frames,total_samples,reason');
    expect(text).toContain('1,questions,questions,correct');
    vi.unstubAllGlobals();
  });
});
