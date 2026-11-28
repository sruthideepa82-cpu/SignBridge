import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import FingerspellingPage from './FingerspellingPage.jsx';
import { getRecognition } from '../services/recognitionService.js';

const cameraState = { status: 'live', errorMessage: '', streamUrl: '/api/camera/stream', startCamera: vi.fn(), stopCamera: vi.fn(), handleStreamError: vi.fn() };

vi.mock('../hooks/useCamera.js', () => ({
  default: () => cameraState,
  CAMERA_STATUS: { IDLE: 'idle', STARTING: 'starting', LIVE: 'live', ERROR: 'error' },
}));
vi.mock('../services/recognitionService.js', async (importOriginal) => ({
  ...(await importOriginal()),
  getRecognition: vi.fn(),
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <FingerspellingPage />
    </MemoryRouter>,
  );
}

describe('Fingerspelling page camera letters', () => {
  let frame;

  beforeEach(() => {
    frame = 0;
    cameraState.status = 'live';
    getRecognition.mockReset();
  });

  it('adds a letter as a recognised letter once it is held over six frames', async () => {
    getRecognition.mockImplementation(async () => {
      frame += 1;
      return { status: 'recognized', label: 'A', confidence: 0.92, threshold: 0.7, frame_sequence: frame, experimental: true };
    });
    renderPage();

    await waitFor(() => expect(screen.getByTestId('builder-text')).toHaveTextContent('A'), { timeout: 4000 });
    expect(screen.getByRole('button', { name: 'Letter A, Recognised. Select to correct.' })).toBeInTheDocument();
  });

  it('never adds a letter for uncertain frames', async () => {
    getRecognition.mockImplementation(async () => {
      frame += 1;
      return { status: 'uncertain', confidence: 0.3, threshold: 0.7, frame_sequence: frame, experimental: true };
    });
    renderPage();

    await waitFor(() => expect(getRecognition.mock.calls.length).toBeGreaterThanOrEqual(8), { timeout: 4000 });
    expect(screen.getByTestId('builder-text')).toHaveTextContent('Start typing a letter');
    expect(screen.getByTestId('camera-letter-status')).toHaveTextContent('UNKNOWN');
  });

  it('does not poll the alphabet model while the camera is off', () => {
    cameraState.status = 'idle';
    renderPage();

    expect(getRecognition).not.toHaveBeenCalled();
    expect(screen.getByTestId('camera-letter-status')).toHaveTextContent('Camera off');
  });
});
