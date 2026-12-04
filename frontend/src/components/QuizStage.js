import React from 'react';
import './QuizStage.css';

const Chevron = ({ direction }) => (
  <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
    <path
      d={direction === 'back' ? 'M14.5 5.5 8 12l6.5 6.5' : 'M9.5 5.5 16 12l-6.5 6.5'}
      fill="none"
      stroke="currentColor"
      strokeWidth="2.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

function ArrowButton({ direction, label, onClick, disabled, highlight }) {
  return (
    <div className={`quiz-arrow-slot quiz-arrow-slot--${direction}`}>
      <button
        type="button"
        className={`quiz-arrow${highlight ? ' quiz-arrow--highlight' : ''}`}
        onClick={onClick}
        disabled={disabled}
        aria-label={label}
        title={label}
      >
        <Chevron direction={direction} />
      </button>
      {highlight && <span className="quiz-arrow-caption">{label}</span>}
    </div>
  );
}

/**
 * Quiz layout: the MCQ card in the middle, a round Back arrow on its left and a round Next
 * arrow on its right (below the card on small screens).
 */
export default function QuizStage({
  children,
  onBack,
  onNext,
  backDisabled = false,
  nextDisabled = false,
  nextLabel = 'Next Question',
  highlightNext = false,
}) {
  return (
    <div className="quiz-stage">
      <ArrowButton direction="back" label="Previous Question" onClick={onBack} disabled={backDisabled} />
      <div className="quiz-stage-card">{children}</div>
      <ArrowButton
        direction="next"
        label={nextLabel}
        onClick={onNext}
        disabled={nextDisabled}
        highlight={highlightNext}
      />
    </div>
  );
}
