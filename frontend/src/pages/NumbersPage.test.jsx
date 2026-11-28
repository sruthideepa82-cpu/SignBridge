import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NumbersPage from './NumbersPage.jsx';

const cameraState = { status: 'live', errorMessage: '', streamUrl: '/api/camera/stream', startCamera: vi.fn(), stopCamera: vi.fn(), handleStreamError: vi.fn() };
const getNumberRecognition = vi.fn();

vi.mock('../hooks/useCamera.js', () => ({
  default: () => cameraState,
  CAMERA_STATUS: { IDLE: 'idle', STARTING: 'starting', LIVE: 'live', ERROR: 'error' },
}));
vi.mock('../services/recognitionService.js', () => ({
  getNumberRecognition: (...args) => getNumberRecognition(...args),
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <NumbersPage />
    </MemoryRouter>,
  );
}

describe('NumbersPage', () => {
  beforeEach(() => {
    cameraState.status = 'live';
    getNumberRecognition.mockReset();
  });
  afterEach(() => vi.clearAllMocks());

  it('labels the page experimental and separate from alphabet recognition', () => {
    getNumberRecognition.mockResolvedValue({ status: 'no_hand', threshold: 0.7, frame_sequence: 1 });
    renderPage();

    expect(screen.getByRole('note')).toHaveTextContent(/Experimental/);
    expect(screen.getByRole('note')).toHaveTextContent(/Not a verified ISL translation/);
    expect(screen.getByText(/Letters are on the Fingerspelling page/)).toBeInTheDocument();
  });

  it('shows a recognized digit from the number endpoint', async () => {
    getNumberRecognition.mockResolvedValue({
      status: 'recognized', label: '5', confidence: 0.93, threshold: 0.7, frame_sequence: 2, experimental: true,
    });
    renderPage();

    await waitFor(() => expect(screen.getByLabelText('Digit 5')).toBeInTheDocument());
    expect(screen.getByTestId('number-confidence')).toHaveTextContent('93%');
  });

  it('never shows a digit when the model is uncertain', async () => {
    getNumberRecognition.mockResolvedValue({
      status: 'uncertain', confidence: 0.3, threshold: 0.7, frame_sequence: 3, experimental: true,
    });
    renderPage();

    await waitFor(() => expect(screen.getByTestId('number-detail')).toHaveTextContent(/below the 70% threshold/));
    expect(screen.getByLabelText('No digit shown')).toBeInTheDocument();
  });

  it('reports an API failure without showing a digit', async () => {
    getNumberRecognition.mockRejectedValue(Object.assign(new Error('Backend unreachable'), { code: 'backend_unreachable' }));
    renderPage();

    await waitFor(() => expect(screen.getByText('Numbers unavailable')).toBeInTheDocument());
    expect(screen.getByTestId('number-detail')).toHaveTextContent('Backend unreachable');
    expect(screen.getByLabelText('No digit shown')).toBeInTheDocument();
  });

  it('does not poll while the camera is off', async () => {
    cameraState.status = 'idle';
    renderPage();

    expect(getNumberRecognition).not.toHaveBeenCalled();
    expect(screen.getByText('Camera off')).toBeInTheDocument();
  });

  it('keeps recording disabled while the camera is off', () => {
    cameraState.status = 'idle';
    renderPage();

    expect(screen.getByRole('button', { name: 'Record 3-second attempt for 0' })).toBeDisabled();
    expect(screen.getByText('Start the camera to record attempts.')).toBeInTheDocument();
  });

  it('scores one live attempt after three seconds and lists it in the per-digit table', async () => {
    vi.useFakeTimers();
    try {
      let sequence = 0;
      getNumberRecognition.mockImplementation(async () => {
        sequence += 1;
        return { status: 'recognized', label: '0', confidence: 0.9, threshold: 0.7, frame_sequence: sequence, experimental: true };
      });
      renderPage();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });
      fireEvent.click(screen.getByRole('button', { name: 'Record 3-second attempt for 0' }));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(3200);
      });

      expect(screen.getByText('1 attempt recorded. Experimental model, live results only.')).toBeInTheDocument();
      const row = within(screen.getByTestId('number-validation-table'))
        .getAllByRole('row')
        .find((candidate) => within(candidate).queryAllByRole('cell')[0]?.textContent === '0');
      expect(within(row).getAllByRole('cell')[1]).toHaveTextContent('1');
      expect(within(row).getAllByRole('cell')[2]).toHaveTextContent('1');
      expect(within(row).getAllByRole('cell')[5]).toHaveTextContent('100%');
    } finally {
      vi.useRealTimers();
    }
  });
});
