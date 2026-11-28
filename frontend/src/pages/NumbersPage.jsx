import { ArrowLeft, Download } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import CameraControls from '../components/camera/CameraControls.jsx';
import CameraPreview from '../components/camera/CameraPreview.jsx';
import NumberRecognitionPanel from '../components/numbers/NumberRecognitionPanel.jsx';
import { AppPageHeader, Panel } from '../components/app/ui.jsx';
import useCamera, { CAMERA_STATUS } from '../hooks/useCamera.js';
import useNumberRecognition from '../hooks/useNumberRecognition.js';
import { describeNumberRecognition, NUMBER_DIGITS } from '../lib/numberStatus.js';
import { ATTEMPT_MS, attemptsToCsv, scoreAttempt, summarizeAttempts } from '../lib/numberValidation.js';

function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

// A validation attempt: sign the chosen digit for ATTEMPT_MS, then score what the model returned in that time.
function ValidationPanel({ live, result }) {
  const [expected, setExpected] = useState('0');
  const [attempts, setAttempts] = useState([]);
  const [collecting, setCollecting] = useState(null);
  const samplesRef = useRef([]);
  const lastSequence = useRef(-1);

  useEffect(() => {
    if (!collecting || !result || result.frame_sequence === lastSequence.current) return;
    lastSequence.current = result.frame_sequence;
    samplesRef.current.push(result);
  }, [result, collecting]);

  useEffect(() => {
    if (!collecting) return undefined;
    const timer = setTimeout(() => {
      const scored = scoreAttempt(samplesRef.current, collecting.expected);
      setAttempts((current) => [...current, scored]);
      setCollecting(null);
    }, ATTEMPT_MS);
    return () => clearTimeout(timer);
  }, [collecting]);

  const startAttempt = () => {
    samplesRef.current = [];
    lastSequence.current = -1;
    setCollecting({ expected });
  };

  const summary = summarizeAttempts(attempts);

  return (
    <Panel
      title="Live validation"
      description="Pick a digit, press record, then sign it for three seconds. Each attempt is scored from the live results. Nothing is saved except what you export."
      labelledBy="number-validation-title"
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Digit to sign">
          {NUMBER_DIGITS.map((digit) => (
            <button
              key={digit}
              type="button"
              aria-pressed={expected === digit}
              onClick={() => setExpected(digit)}
              disabled={collecting !== null}
              className={`h-9 w-9 rounded-lg border text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-40 ${
                expected === digit ? 'border-accent bg-accent/20 text-app-text' : 'border-app-border bg-app-bg text-app-muted hover:text-app-text'
              }`}
            >
              {digit}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={startAttempt}
            disabled={!live || collecting !== null}
            className="h-9 rounded-lg border border-app-border bg-app-surface px-3.5 text-sm font-medium text-app-text transition-colors hover:bg-app-raised disabled:cursor-not-allowed disabled:opacity-40"
          >
            {collecting ? `Recording digit ${collecting.expected}…` : `Record ${ATTEMPT_MS / 1000}-second attempt for ${expected}`}
          </button>
          <button
            type="button"
            onClick={() => downloadText('number-validation.csv', attemptsToCsv(attempts))}
            disabled={attempts.length === 0}
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-app-border bg-app-surface px-3.5 text-sm text-app-text transition-colors hover:bg-app-raised disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download size={15} aria-hidden="true" />
            Export CSV
          </button>
          <button
            type="button"
            onClick={() => setAttempts([])}
            disabled={attempts.length === 0 || collecting !== null}
            className="h-9 rounded-lg px-3.5 text-sm text-app-muted transition-colors hover:text-app-text disabled:opacity-40"
          >
            Clear attempts
          </button>
        </div>
        {!live && <p className="text-xs text-app-muted">Start the camera to record attempts.</p>}

        <div className="overflow-x-auto">
          <table className="w-full min-w-[30rem] text-left text-xs" data-testid="number-validation-table">
            <caption className="mb-2 text-left text-xs text-app-muted">
              Live results per digit. Accuracy counts only attempts that produced a digit.
            </caption>
            <thead className="text-app-muted">
              <tr>
                <th className="py-1.5 pr-3 font-medium">Digit</th>
                <th className="py-1.5 pr-3 font-medium">Attempts</th>
                <th className="py-1.5 pr-3 font-medium">Correct</th>
                <th className="py-1.5 pr-3 font-medium">Incorrect</th>
                <th className="py-1.5 pr-3 font-medium">No digit</th>
                <th className="py-1.5 font-medium">Accuracy</th>
              </tr>
            </thead>
            <tbody>
              {summary.rows.map((row) => (
                <tr key={row.digit} className="border-t border-app-border text-app-text">
                  <td className="py-1.5 pr-3 font-semibold">{row.digit}</td>
                  <td className="py-1.5 pr-3">{row.attempts}</td>
                  <td className="py-1.5 pr-3">{row.correct}</td>
                  <td className="py-1.5 pr-3">{row.incorrect}</td>
                  <td className="py-1.5 pr-3">{row.no_prediction}</td>
                  <td className="py-1.5">{row.accuracy === null ? '–' : `${Math.round(row.accuracy * 100)}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-app-muted">
          {summary.total.attempts} attempt{summary.total.attempts === 1 ? '' : 's'} recorded. Experimental model, live results only.
        </p>
      </div>
    </Panel>
  );
}

// Number recognition (0 to 9). It is separate from the alphabet recognition on the Fingerspelling page.
export default function NumbersPage() {
  const camera = useCamera();
  const live = camera.status === CAMERA_STATUS.LIVE;
  const { result, error } = useNumberRecognition(live);
  const view = describeNumberRecognition(result, error, live);
  const confidence = result && (result.status === 'recognized' || result.status === 'uncertain') ? result.confidence : null;

  return (
    <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-4 py-6 sm:px-6 lg:px-8">
      <Link to="/help" className="inline-flex w-fit items-center gap-1.5 text-sm text-app-muted transition-colors hover:text-app-text">
        <ArrowLeft size={15} aria-hidden="true" />
        Help and tools
      </Link>
      <AppPageHeader
        eyebrow="Tools"
        title="Numbers 0–9"
        description="Show one hand with a number sign to the camera. The result appears here when the model is confident enough."
      />

      <div role="note" className="rounded-xl border border-amber-400/20 bg-amber-400/5 px-4 py-3 text-xs leading-relaxed text-amber-200">
        Experimental. The number model was trained on images with research-use terms and has not been checked by a qualified ISL
        signer or interpreter. Its accuracy on new people is not known. Not a verified ISL translation.
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <NumberRecognitionPanel view={view} confidence={confidence} />
          <ValidationPanel live={live} result={live ? result : null} />
        </div>

        <Panel title="Camera" description="The backend opens the webcam. Start it, then show one hand." labelledBy="number-camera-title">
          <div className="flex flex-col gap-4">
            <CameraPreview status={camera.status} streamUrl={camera.streamUrl} errorMessage={camera.errorMessage} onStreamError={camera.handleStreamError} />
            <CameraControls status={camera.status} onStart={camera.startCamera} onStop={camera.stopCamera} />
          </div>
        </Panel>
      </div>

      <p className="text-xs leading-relaxed text-app-muted">
        Digits are read from one frame at a time. Letters are on the Fingerspelling page and use their own model.
      </p>
    </div>
  );
}
