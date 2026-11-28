import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import NumberRecognitionPanel from './NumberRecognitionPanel.jsx';

describe('NumberRecognitionPanel', () => {
  it('shows the digit, status and confidence', () => {
    render(
      <NumberRecognitionPanel
        view={{ tone: 'warning', label: 'Experimental – Unverified Dataset', digit: '4', text: 'Confidence 88%.' }}
        confidence={0.88}
      />,
    );

    expect(screen.getByLabelText('Digit 4')).toBeInTheDocument();
    expect(screen.getByText('Experimental – Unverified Dataset')).toBeInTheDocument();
    expect(screen.getByTestId('number-confidence')).toHaveTextContent('88%');
    expect(screen.getByRole('progressbar', { name: 'Number confidence' })).toHaveAttribute('aria-valuenow', '88');
  });

  it('shows a dash and no confidence bar when no digit is shown', () => {
    render(<NumberRecognitionPanel view={{ tone: 'neutral', label: 'Waiting', digit: null, text: 'Waiting.' }} />);

    expect(screen.getByLabelText('No digit shown')).toBeInTheDocument();
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
  });
});
