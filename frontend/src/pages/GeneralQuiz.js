import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import useQuizQuestions from '../hooks/useQuizQuestions';
import supabase from '../lib/supabase';
import {
  calculateQuizScores,
  getQuestionOptions,
  getTopTiedCategories,
  storageKeys,
  userStorageKey,
} from '../data/quizData';

function GeneralQuiz() {
  const navigate = useNavigate();
  const { currentUser } = useAuth();
  const { generalQuestions, loading: loadingQuestions } = useQuizQuestions();
  const [currentQuestionIndex, setCurrentQuestionIndex] = useState(0);
  const [answers, setAnswers] = useState({});
  const [errorMessage, setErrorMessage] = useState('');

  useEffect(() => {
    if (generalQuestions.length > 0 && currentQuestionIndex >= generalQuestions.length) {
      setCurrentQuestionIndex(generalQuestions.length - 1);
    }
  }, [generalQuestions.length, currentQuestionIndex]);

  const currentQuestion = generalQuestions[currentQuestionIndex];
  const isLastQuestion = currentQuestionIndex === generalQuestions.length - 1;
  const currentAnswer = currentQuestion ? (answers[currentQuestion.id] ?? '') : '';
  const answerOptions = useMemo(
    () => getQuestionOptions(currentQuestion),
    [currentQuestion],
  );

  const progressText = useMemo(
    () => `Question ${currentQuestionIndex + 1} of ${generalQuestions.length}`,
    [currentQuestionIndex, generalQuestions.length],
  );

  if (loadingQuestions) {
    return (
      <main className="page-shell">
        <section className="card quiz-card" style={{ textAlign: 'center', padding: '48px 24px' }}>
          <p style={{ color: 'var(--muted)', fontSize: '1rem' }}>Loading quiz questions…</p>
        </section>
      </main>
    );
  }

  if (!currentQuestion) {
    return (
      <main className="page-shell">
        <section className="card quiz-card" style={{ textAlign: 'center', padding: '48px 24px' }}>
          <p style={{ marginBottom: '16px' }}>No quiz questions are available right now.</p>
          <button type="button" className="primary-button" onClick={() => navigate('/dashboard')}>
            Back to Dashboard
          </button>
        </section>
      </main>
    );
  }

  const handleAnswerSelect = (answer) => {
    setAnswers((prevAnswers) => ({
      ...prevAnswers,
      [currentQuestion.id]: answer,
    }));
    setErrorMessage('');
  };

  const handleNext = async () => {
    if (!currentAnswer) {
      setErrorMessage('Please choose an answer before continuing.');
      return;
    }

    const nextAnswers = {
      ...answers,
      [currentQuestion.id]: currentAnswer,
    };
    const updatedScores = calculateQuizScores(generalQuestions, nextAnswers);

    if (isLastQuestion) {
      const topCategories = getTopTiedCategories(updatedScores);
      localStorage.setItem(userStorageKey(storageKeys.scores, currentUser?.id), JSON.stringify(updatedScores));
      localStorage.setItem(userStorageKey(storageKeys.topCategories, currentUser?.id), JSON.stringify(topCategories));
      localStorage.setItem(userStorageKey(storageKeys.stage, currentUser?.id), 'general');
      // Save to Supabase first (await so data is committed before navigation)
      // Only save columns that exist in the quiz_scores table
      if (currentUser?.id) {
        try {
          await supabase.from('quiz_scores').upsert({
            user_id: currentUser.id,
            scores: updatedScores,
            top_categories: topCategories,
            updated_at: new Date().toISOString(),
          }, { onConflict: 'user_id' });
        } catch (_) {}
      }
      navigate('/specific-quiz');
      return;
    }

    setAnswers(nextAnswers);
    setCurrentQuestionIndex((value) => value + 1);
    setErrorMessage('');
  };

  const handleBack = () => {
    if (currentQuestionIndex > 0) {
      setCurrentQuestionIndex((value) => value - 1);
      setErrorMessage('');
      return;
    }

    navigate('/dashboard');
  };

  return (
    <main className="page-shell">
      <section className="card quiz-card">
        <div className="quiz-header">
          <p className="eyebrow">General Interest Quiz</p>
          <span className="progress-pill">{progressText}</span>
        </div>

        <h2>{currentQuestion.text}</h2>

        <div className="option-grid">
          {answerOptions.map((option) => (
            <button
              key={option.label}
              type="button"
              className={`option-button ${currentAnswer === option.label ? 'selected' : ''}`}
              onClick={() => handleAnswerSelect(option.label)}
            >
              {option.label}
            </button>
          ))}
        </div>

        {errorMessage ? <p className="error-text">{errorMessage}</p> : null}

        <div className="button-row">
          <button type="button" className="secondary-button" onClick={handleBack}>
            Back
          </button>
          <button type="button" className="primary-button" onClick={handleNext}>
            {isLastQuestion ? 'Finish Quiz' : 'Next Question'}
          </button>
        </div>
      </section>
    </main>
  );
}

export default GeneralQuiz;
