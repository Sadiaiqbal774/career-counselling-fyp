import { useMemo, useState, useEffect, useRef } from 'react';
import supabase from '../lib/supabase';
import QuizStage from '../components/QuizStage';
import { AUTO_NEXT_DELAY_MS } from './GeneralQuiz';
import { useAuth } from '../context/AuthContext';
import useQuizQuestions from '../hooks/useQuizQuestions';
import { useNavigate } from 'react-router-dom';
import {
  breakTieByStrongAnswers,
  calculateQuizScores,
  careerRecommendations,
  getEmptyScores,
  getQuestionOptions,
  getTopTiedCategories,
  storageKeys,
  userStorageKey,
} from '../data/quizData';

function SpecificQuiz() {
  const navigate = useNavigate();
  const { currentUser } = useAuth();
  const { specificQuestionsByCategory, loading: loadingQuestions } = useQuizQuestions();

  // ── Persist / load from localStorage + Supabase ───────────────────────────
  const [storedScores, setStoredScores] = useState(() =>
    JSON.parse(localStorage.getItem(userStorageKey(storageKeys.scores, currentUser?.id)) || 'null')
  );
  const [storedTopCategories, setStoredTopCategories] = useState(() =>
    JSON.parse(localStorage.getItem(userStorageKey(storageKeys.topCategories, currentUser?.id)) || 'null')
  );
  const [loadingFromSupabase, setLoadingFromSupabase] = useState(false);
  // The Specific Quiz adds its points on top of the General Quiz points, so it may only
  // run right after the General Quiz. Running it again would add the same points twice.
  const [quizStage] = useState(() =>
    localStorage.getItem(userStorageKey(storageKeys.stage, currentUser?.id))
  );
  const alreadyCompleted = quizStage !== 'general';
  // Fields still tied after the Specific Quiz and the strong-answer check: the student picks.
  const [tieChoices, setTieChoices] = useState(null);
  const [pendingScores, setPendingScores] = useState(null);
  const [saving, setSaving] = useState(false);
  const autoNextTimer = useRef(null);

  useEffect(() => () => clearTimeout(autoNextTimer.current), []);

  useEffect(() => {
    if (alreadyCompleted) navigate('/result', { replace: true });
  }, [alreadyCompleted, navigate]);

  useEffect(() => {
    if (!currentUser?.id) return;
    if (alreadyCompleted) return;
    if (storedScores && storedTopCategories) return;

    setLoadingFromSupabase(true);
    supabase
      .from('quiz_scores')
      .select('scores, top_categories')
      .eq('user_id', currentUser.id)
      .order('updated_at', { ascending: false })
      .limit(1)
      .then(({ data, error }) => {
        if (!error && data && data.length) {
          const row = data[0];
          if (row.scores) {
            localStorage.setItem(userStorageKey(storageKeys.scores, currentUser.id), JSON.stringify(row.scores));
            setStoredScores(row.scores);
          }
          if (row.top_categories) {
            localStorage.setItem(userStorageKey(storageKeys.topCategories, currentUser.id), JSON.stringify(row.top_categories));
            setStoredTopCategories(row.top_categories);
          }
        }
        setLoadingFromSupabase(false);
      })
      .catch(() => setLoadingFromSupabase(false));
  }, [currentUser?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Derive the ordered list of tied-top categories ────────────────────────
  // storedTopCategories now contains ALL categories that share the highest
  // general-quiz score (saved by GeneralQuiz using getTopTiedCategories).
  const focusCategories = useMemo(() => {
    if (!storedTopCategories || !storedTopCategories.length) return ['Technology'];
    return storedTopCategories;
  }, [storedTopCategories]);

  // Build a flat question list: all questions for every tied category, in order.
  // Each question gets a unique compound id so answers don't collide across categories.
  const allQuestions = useMemo(() => {
    return focusCategories.flatMap((cat) =>
      (specificQuestionsByCategory[cat] || []).map((q) => ({
        ...q,
        id: `${cat}__${q.id}`,   // e.g. "Technology__spec_tech_1"
        category: cat,
      }))
    );
  }, [focusCategories, specificQuestionsByCategory]);

  // ── Quiz state ─────────────────────────────────────────────────────────────
  const [currentQuestionIndex, setCurrentQuestionIndex] = useState(0);
  const [answers, setAnswers] = useState({});
  const [errorMessage, setErrorMessage] = useState('');

  useEffect(() => {
    if (!alreadyCompleted && !loadingQuestions && !loadingFromSupabase && storedScores && storedTopCategories && allQuestions.length === 0) {
      // No specific questions for these fields: the General Quiz result is final.
      localStorage.setItem(userStorageKey(storageKeys.stage, currentUser?.id), 'complete');
      navigate('/result', { replace: true });
    }
  }, [alreadyCompleted, loadingQuestions, loadingFromSupabase, storedScores, storedTopCategories, allQuestions.length, navigate, currentUser?.id]);

  const baseScores = useMemo(
    () => ({ ...getEmptyScores(), ...(storedScores || {}) }),
    [storedScores]
  );

  const currentQuestion = allQuestions[currentQuestionIndex];
  const isLastQuestion = currentQuestionIndex === allQuestions.length - 1;
  const currentAnswer = currentQuestion ? (answers[currentQuestion.id] ?? '') : '';
  const answerOptions = useMemo(
    () => getQuestionOptions(currentQuestion),
    [currentQuestion]
  );

  const progressText = useMemo(
    () => `Question ${currentQuestionIndex + 1} of ${allQuestions.length}`,
    [currentQuestionIndex, allQuestions.length]
  );

  // ── Loading / gate states ──────────────────────────────────────────────────
  if (alreadyCompleted) return null;

  if (loadingFromSupabase || loadingQuestions) {
    return (
      <main className="page-shell">
        <section className="card quiz-card" style={{ textAlign: 'center', padding: '48px 24px' }}>
          <p style={{ color: 'var(--muted)', fontSize: '1rem' }}>Loading your quiz data…</p>
        </section>
      </main>
    );
  }

  if (!storedScores || !storedTopCategories) {
    return (
      <main className="page-shell">
        <section className="card quiz-card" style={{ textAlign: 'center', padding: '48px 24px' }}>
          <p style={{ marginBottom: '16px' }}>Please complete the General Quiz first.</p>
          <button type="button" className="primary-button" onClick={() => navigate('/general-quiz')}>
            Take General Quiz
          </button>
        </section>
      </main>
    );
  }

  // ── Finish: save final scores and the decided top field(s) ──────────────────
  const finishQuiz = async (finalScores, finalTopCategories) => {
    setSaving(true);
    localStorage.setItem(userStorageKey(storageKeys.scores, currentUser?.id), JSON.stringify(finalScores));
    localStorage.setItem(userStorageKey(storageKeys.topCategories, currentUser?.id), JSON.stringify(finalTopCategories));
    localStorage.setItem(userStorageKey(storageKeys.stage, currentUser?.id), 'complete');

    if (currentUser?.id) {
      try {
        await supabase.from('quiz_scores').upsert({
          user_id: currentUser.id,
          scores: finalScores,
          top_categories: finalTopCategories,
          updated_at: new Date().toISOString(),
        }, { onConflict: 'user_id' });
      } catch (_) {}
    }
    navigate('/result');
  };

  // ── Tie-breaker screen: the student picks one of the still-tied fields ───────
  if (tieChoices && pendingScores) {
    return (
      <main className="page-shell">
        <section className="card quiz-card">
          <div className="quiz-header">
            <p className="eyebrow">Tie-breaker</p>
            <span className="progress-pill">Last question</span>
          </div>
          <p style={{ fontSize: '0.9rem', color: 'var(--muted)', margin: '0 0 6px 0' }}>
            Your answers scored {tieChoices.join(' and ')} exactly the same.
          </p>
          <h2>If you could study only one of these, which would you choose?</h2>
          <div className="option-grid">
            {tieChoices.map((cat) => (
              <button
                key={cat}
                type="button"
                className="option-button"
                disabled={saving}
                onClick={() => finishQuiz(pendingScores, [cat])}
              >
                <strong>{cat}</strong>
                <span style={{ display: 'block', fontSize: '0.82rem', fontWeight: 400, marginTop: '4px' }}>
                  {careerRecommendations[cat]}
                </span>
              </button>
            ))}
          </div>
        </section>
      </main>
    );
  }

  if (!currentQuestion) return null;

  // ── Handlers ───────────────────────────────────────────────────────────────
  const handleAnswerSelect = (answer) => {
    setAnswers((prev) => ({ ...prev, [currentQuestion.id]: answer }));
    setErrorMessage('');
    clearTimeout(autoNextTimer.current);
    // Picking an answer moves on by itself; the last question waits for the See Result arrow.
    if (!isLastQuestion) {
      const fromIndex = currentQuestionIndex;
      autoNextTimer.current = setTimeout(() => {
        setCurrentQuestionIndex((v) => (v === fromIndex ? v + 1 : v));
      }, AUTO_NEXT_DELAY_MS);
    }
  };

  const handleNext = async () => {
    clearTimeout(autoNextTimer.current);
    if (!currentAnswer) {
      setErrorMessage('Please choose an answer before continuing.');
      return;
    }
    if (saving) return;

    const nextAnswers = { ...answers, [currentQuestion.id]: currentAnswer };

    if (isLastQuestion) {
      // Final scores = General Quiz points + Specific Quiz points
      const finalScores = calculateQuizScores(allQuestions, nextAnswers, baseScores);
      const tied = getTopTiedCategories(finalScores);
      if (tied.length === 1) {
        await finishQuiz(finalScores, tied);
        return;
      }
      // Still tied: step 1, more "Strongly Agree" answers in that field's questions wins.
      const leaders = breakTieByStrongAnswers(tied, allQuestions, nextAnswers);
      if (leaders.length === 1) {
        await finishQuiz(finalScores, leaders);
        return;
      }
      // Step 2: ask the student directly.
      setAnswers(nextAnswers);
      setPendingScores(finalScores);
      setTieChoices(leaders);
      return;
    }

    setAnswers(nextAnswers);
    setCurrentQuestionIndex((v) => v + 1);
    setErrorMessage('');
  };

  // The General Quiz is already scored and saved, so Back stops at the first Specific question.
  const handleBack = () => {
    clearTimeout(autoNextTimer.current);
    if (currentQuestionIndex > 0) {
      setCurrentQuestionIndex((v) => v - 1);
      setErrorMessage('');
    }
  };

  return (
    <main className="page-shell">
      <QuizStage
        onBack={handleBack}
        onNext={handleNext}
        backDisabled={currentQuestionIndex === 0}
        nextDisabled={!currentAnswer || saving}
        nextLabel={isLastQuestion ? 'See Result' : 'Next Question'}
        highlightNext={isLastQuestion}
      >
      <section className="card quiz-card">
        <div className="quiz-header">
          <p className="eyebrow">Specific Quiz</p>
          <span className="progress-pill">{progressText}</span>
        </div>

        {/* Show all categories this quiz covers */}
        {focusCategories.length > 1 && (
          <p style={{ fontSize: '0.82rem', color: 'var(--muted)', marginBottom: '4px', marginTop: '0' }}>
            Covering: {focusCategories.join(' · ')}
          </p>
        )}

        <h2>{currentQuestion.text}</h2>

        <div className="option-grid">
          {answerOptions.map((option) => (
            <button
              key={option.label}
              type="button"
              className={`option-button ${currentAnswer === option.label ? 'selected' : ''}`}
              aria-pressed={currentAnswer === option.label}
              onClick={() => handleAnswerSelect(option.label)}
            >
              {option.label}
            </button>
          ))}
        </div>

        {errorMessage ? <p className="error-text">{errorMessage}</p> : null}
        {isLastQuestion && currentAnswer ? (
          <p className="quiz-finish-hint">Last question: press the arrow on the right to see your result.</p>
        ) : null}
      </section>
      </QuizStage>
    </main>
  );
}

export default SpecificQuiz;
