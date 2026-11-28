import { Panel } from '../app/ui.jsx';
import StatusBadge from '../common/StatusBadge.jsx';

// Shows the number result. The digit is shown only when the view has one. The model is always labelled experimental.
export default function NumberRecognitionPanel({ view, confidence = null }) {
  const digit = view.digit;
  return (
    <Panel title="Recognized digit" description="Digits 0 to 9 from the number model, one hand at a time." labelledBy="number-panel-title">
      <div className="flex flex-col items-center gap-4 py-2 sm:flex-row sm:items-center sm:gap-8">
        <div
          className="flex h-28 w-28 shrink-0 items-center justify-center rounded-2xl border border-app-border bg-app-bg"
          aria-live="polite"
          data-testid="number-digit"
        >
          {digit ? (
            <span className="text-6xl font-semibold text-app-text" aria-label={`Digit ${digit}`}>{digit}</span>
          ) : (
            <span className="text-4xl font-semibold text-app-muted" aria-label="No digit shown">–</span>
          )}
        </div>

        <div className="flex min-w-0 flex-1 flex-col gap-3">
          <StatusBadge label={view.label} tone={view.tone} dark />
          <p className="text-sm leading-relaxed text-app-muted" data-testid="number-detail">{view.text}</p>
          {confidence != null && (
            <div>
              <div className="mb-1 flex justify-between text-xs text-app-muted">
                <span>Confidence</span>
                <span data-testid="number-confidence">{Math.round(confidence * 100)}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-app-bg" role="progressbar" aria-label="Number confidence" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(confidence * 100)}>
                <div className="h-full rounded-full bg-accent transition-[width] duration-200" style={{ width: `${Math.round(confidence * 100)}%` }} />
              </div>
            </div>
          )}
        </div>
      </div>
    </Panel>
  );
}
