import { ArrowLeft, Download } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import CameraControls from '../components/camera/CameraControls.jsx';
import CameraPreview from '../components/camera/CameraPreview.jsx';
import { AppPageHeader, Panel } from '../components/app/ui.jsx';
import useCamera, { CAMERA_STATUS } from '../hooks/useCamera.js';
import usePhraseRecognition from '../hooks/usePhraseRecognition.js';
import { getPhraseModel } from '../services/recognitionService.js';
import { describePhraseModel, pct } from '../lib/recognitionStatus.js';
import {
  ATTEMPT_MS,
  isNewFrame,
  phraseAttemptsToCsv,
  scorePhraseAttempt,
  SUPPORTED_STATIC_PHRASES,
  summarizePhraseAttempts,
} from '../lib/phraseValidation.js';

function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

const pctText = (value) => (value === null ? '–' : `${Math.round(value * 100)}%`);

function latestText(result) {
  if (!result) return 'Waiting for the first result.';
  switch (result.status) {
    case 'recognized': return `Latest: ${result.label} (${pct(result.confidence)}).`;
    case 'uncertain': return 'Latest: uncertain. The hand is seen but no phrase cleared the threshold.';
    case 'unsupported': return 'Latest: this phrase is not supported by the model. It is not scored as wrong.';
    case 'no_hand': return 'Latest: no hand in view.';
    case 'camera_off': return 'Latest: camera off.';
    case 'no_model': return result.detail ?? 'Latest: the phrase model is not loaded.';
    default: return `Latest: ${result.status}.`;
  }
}

export default function StaticPhraseValidationPage() {
  const camera = useCamera();
  const live = camera.status === CAMERA_STATUS.LIVE;
  const [mode, setMode] = useState('supported');
  const [selected, setSelected] = useState(SUPPORTED_STATIC_PHRASES[0]);
  const [unsupportedPick, setUnsupportedPick] = useState('');
  const expected = mode === 'supported' ? selected : unsupportedPick;
  const { result, error } = usePhraseRecognition(live, { phrase: expected });
  // The model status is loaded here, not by the recognition hook, so it shows even while the camera is off.
  const [model, setModel] = useState(null);
  const [modelError, setModelError] = useState('');
  const [attempts, setAttempts] = useState([]);
  const [collecting, setCollecting] = useState(null);
  const samplesRef = useRef([]);
  const lastSequence = useRef(-1);

  const modelStatus = describePhraseModel({ model, modelError });
  const modelReady = model?.available === true && !modelError;
  const excluded = model?.excluded_phrases ? Object.keys(model.excluded_phrases).sort() : [];

  // Retried while the model is missing, so the page recovers when the backend starts later.
  useEffect(() => {
    if (model) return undefined;
    let cancelled = false;
    const load = () => {
      getPhraseModel()
        .then((data) => {
          if (!cancelled) { setModel(data); setModelError(''); }
        })
        .catch((requestError) => {
          if (!cancelled) setModelError(requestError.message);
        });
    };
    load();
    const intervalId = setInterval(load, 3000);
    return () => {
      cancelled = true;
      clearInterval(intervalId);
    };
  }, [model]);

  // Each genuinely new frame is one sample. Repeated polls of the same frame are not counted again.
  useEffect(() => {
    if (!collecting || !result) return;
    if (isNewFrame(result, lastSequence.current)) {
      lastSequence.current = result.frame_sequence;
      samplesRef.current.push(result);
    }
  }, [result, collecting]);

  useEffect(() => {
    if (collecting && error) samplesRef.current.push({ status: 'error' });
  }, [error, collecting]);

  useEffect(() => {
    if (collecting && !live) samplesRef.current.push({ status: 'camera_off' });
  }, [live, collecting]);

  useEffect(() => {
    if (!collecting) return undefined;
    const timer = setTimeout(() => {
      const scored = scorePhraseAttempt(samplesRef.current, collecting.expected);
      setAttempts((current) => [...current, { ...scored, mode: collecting.mode }]);
      setCollecting(null);
    }, ATTEMPT_MS);
    return () => clearTimeout(timer);
  }, [collecting]);

  const startAttempt = () => {
    samplesRef.current = [];
    // Only frames processed after the attempt starts count, so a result polled before the attempt cannot leak in.
    lastSequence.current = result && typeof result.frame_sequence === 'number' ? result.frame_sequence : -1;
    setCollecting({ expected, mode });
  };

  const canRecord = live && collecting === null && modelReady && Boolean(expected);
  const summary = summarizePhraseAttempts(attempts, SUPPORTED_STATIC_PHRASES);

  return (
    <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-4 py-6 sm:px-6 lg:px-8">
      <Link to="/help" className="inline-flex w-fit items-center gap-1.5 text-sm text-app-muted transition-colors hover:text-app-text">
        <ArrowLeft size={15} aria-hidden="true" />
        Help and tools
      </Link>
      <AppPageHeader
        eyebrow="Tools"
        title="Static phrases (11)"
        description="Choose the phrase you are about to sign, press record, then sign it once. Each attempt is compared with the model's live result."
      />

      <div role="note" className="rounded-xl border border-amber-400/20 bg-amber-400/5 px-4 py-3 text-xs leading-relaxed text-amber-200">
        Experimental tester validation. This is not official signer verification and not a verified ISL translation. The phrase model
        was trained on an unverified dataset. Results shown here are from the people who ran the test and are not a claim of accuracy
        until participants have completed testing.
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <Panel title="Phrase model" description="Status from the backend phrase model." labelledBy="phrase-model-title">
            <p className="text-sm text-app-text" data-testid="phrase-model-status">
              <span className="font-semibold">{modelStatus.label}.</span>{' '}
              {modelStatus.detail ?? (modelReady ? 'Ready to record.' : 'Recording is disabled until the model loads.')}
            </p>
          </Panel>

          <Panel title="Phrase you will sign" description="Pick one of the eleven supported phrases, or test an unsupported one." labelledBy="phrase-select-title">
            <div className="flex flex-col gap-4">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3" role="group" aria-label="Supported phrase">
                {SUPPORTED_STATIC_PHRASES.map((phrase) => (
                  <button
                    key={phrase}
                    type="button"
                    aria-pressed={mode === 'supported' && selected === phrase}
                    disabled={collecting !== null}
                    onClick={() => { setMode('supported'); setSelected(phrase); }}
                    className={`rounded-lg border px-2.5 py-2 text-left text-sm transition-colors focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-40 ${
                      mode === 'supported' && selected === phrase ? 'border-accent bg-accent/20 text-app-text' : 'border-app-border bg-app-bg text-app-muted hover:text-app-text'
                    }`}
                  >
                    {phrase}
                  </button>
                ))}
              </div>

              <div className="flex flex-col gap-2">
                <label htmlFor="unsupported-phrase" className="text-xs text-app-muted">
                  Unsupported test (recorded as unsupported, never as wrong)
                </label>
                <select
                  id="unsupported-phrase"
                  value={mode === 'unsupported' ? unsupportedPick : ''}
                  disabled={collecting !== null || excluded.length === 0}
                  onChange={(event) => { setMode('unsupported'); setUnsupportedPick(event.target.value); }}
                  className="h-9 rounded-lg border border-app-border bg-app-bg px-2 text-sm text-app-text disabled:opacity-40"
                >
                  <option value="">Choose an unsupported phrase</option>
                  {excluded.map((phrase) => (
                    <option key={phrase} value={phrase}>{phrase}</option>
                  ))}
                </select>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={startAttempt}
                  disabled={!canRecord}
                  className="h-9 rounded-lg border border-app-border bg-app-surface px-3.5 text-sm font-medium text-app-text transition-colors hover:bg-app-raised disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {collecting ? `Recording "${collecting.expected}"…` : `Record ${ATTEMPT_MS / 1000}-second attempt for "${expected || '…'}"`}
                </button>
                <button
                  type="button"
                  onClick={() => downloadText('static-phrase-validation.csv', phraseAttemptsToCsv(attempts))}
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
              {live && <p className="text-xs text-app-muted" data-testid="phrase-latest">{latestText(result)}</p>}
            </div>
          </Panel>

          <Panel title="Results" description="Accuracy counts only correct and incorrect attempts. Uncertain and unsupported attempts are shown separately." labelledBy="phrase-results-title">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[40rem] text-left text-xs" data-testid="phrase-validation-table">
                <thead className="text-app-muted">
                  <tr>
                    <th className="py-1.5 pr-3 font-medium">Phrase</th>
                    <th className="py-1.5 pr-3 font-medium">Attempts</th>
                    <th className="py-1.5 pr-3 font-medium">Correct</th>
                    <th className="py-1.5 pr-3 font-medium">Incorrect</th>
                    <th className="py-1.5 pr-3 font-medium">Uncertain</th>
                    <th className="py-1.5 pr-3 font-medium">Unsupported</th>
                    <th className="py-1.5 pr-3 font-medium">No prediction</th>
                    <th className="py-1.5 font-medium">Accuracy</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.rows.map((row) => (
                    <tr key={row.phrase} className="border-t border-app-border text-app-text">
                      <td className="py-1.5 pr-3 font-semibold">{row.phrase}</td>
                      <td className="py-1.5 pr-3">{row.attempts}</td>
                      <td className="py-1.5 pr-3">{row.correct}</td>
                      <td className="py-1.5 pr-3">{row.incorrect}</td>
                      <td className="py-1.5 pr-3">{row.uncertain}</td>
                      <td className="py-1.5 pr-3">{row.unsupported}</td>
                      <td className="py-1.5 pr-3">{row.no_prediction}</td>
                      <td className="py-1.5">{pctText(row.accuracy)}</td>
                    </tr>
                  ))}
                  <tr className="border-t-2 border-app-border font-semibold text-app-text" data-testid="phrase-total-row">
                    <td className="py-1.5 pr-3">Overall</td>
                    <td className="py-1.5 pr-3">{summary.total.attempts}</td>
                    <td className="py-1.5 pr-3">{summary.total.correct}</td>
                    <td className="py-1.5 pr-3">{summary.total.incorrect}</td>
                    <td className="py-1.5 pr-3">{summary.total.uncertain}</td>
                    <td className="py-1.5 pr-3">{summary.total.unsupported}</td>
                    <td className="py-1.5 pr-3">{summary.total.no_prediction}</td>
                    <td className="py-1.5">{pctText(summary.total.accuracy)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </Panel>
        </div>

        <Panel title="Camera" description="The backend opens the webcam. Start it once, then sign the phrase." labelledBy="phrase-camera-title">
          <div className="flex flex-col gap-4">
            <CameraPreview status={camera.status} streamUrl={camera.streamUrl} errorMessage={camera.errorMessage} onStreamError={camera.handleStreamError} />
            <CameraControls status={camera.status} onStart={camera.startCamera} onStop={camera.stopCamera} />
          </div>
        </Panel>
      </div>
    </div>
  );
}
