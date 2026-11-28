import { useEffect, useState } from 'react';
import { getNumberRecognition } from '../services/recognitionService.js';

// Polled at the same rate as the letter recogniser, so every processed frame is seen once.
const NUMBER_POLL_INTERVAL_MS = 100;

// Polls the number recogniser while enabled. A failed request clears the result and keeps the message.
export default function useNumberRecognition(enabled) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!enabled) {
      setResult(null);
      setError('');
      return undefined;
    }

    let cancelled = false;
    let inFlight = false;

    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const data = await getNumberRecognition();
        if (!cancelled) {
          setResult(data);
          setError('');
        }
      } catch (requestError) {
        if (!cancelled) {
          setResult(null);
          setError(requestError.status === 404
            ? 'This backend does not provide the number route. Restart the SignBridge backend so it loads the current code.'
            : requestError.message);
        }
      } finally {
        inFlight = false;
      }
    };

    poll();
    const intervalId = setInterval(poll, NUMBER_POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearInterval(intervalId);
    };
  }, [enabled]);

  return { result, error };
}
