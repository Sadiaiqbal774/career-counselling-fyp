import { useEffect, useState } from 'react';
import {
  categoryOrder,
  defaultQuestionOptions,
  generalQuestions as fallbackGeneralQuestions,
  normalizeQuizCategory,
  specificQuestionsByCategory as fallbackSpecificByCategory,
} from '../data/quizData';

const API_URL = (() => {
  if (typeof window !== 'undefined' && window.location && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')) {
    return 'http://localhost:5000';
  }
  const envUrl = (process.env.REACT_APP_API_URL || '').trim().replace(/\/+$/, '');
  return envUrl || 'https://career-counselling-fyp.onrender.com';
})();

function normalizeQuestionList(rawQuestions) {
  const general = [];
  const specific = Object.fromEntries(categoryOrder.map((cat) => [cat, []]));

  (rawQuestions || []).forEach((q, idx) => {
    const category = normalizeQuizCategory(q?.category);
    const text = String(q?.text || '').trim();
    if (!category || !text) return;

    const options = Array.isArray(q?.options) && q.options.length >= 2
      ? q.options.map((opt) => ({
          label: String(opt?.label || '').trim(),
          points: Number(opt?.points) || 0,
        })).filter((opt) => opt.label)
      : defaultQuestionOptions;

    if (options.length < 2) return;

    const normalized = {
      id: q?.id ?? `q_${idx + 1}`,
      quizType: q?.quizType === 'specific' ? 'specific' : 'general',
      category,
      text,
      options,
    };

    if (normalized.quizType === 'specific') {
      specific[category].push(normalized);
    } else {
      general.push(normalized);
    }
  });

  return { general, specific };
}

export default function useQuizQuestions() {
  const [generalQuestions, setGeneralQuestions] = useState(fallbackGeneralQuestions);
  const [specificQuestionsByCategory, setSpecificQuestionsByCategory] = useState(fallbackSpecificByCategory);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timeoutId = controller ? setTimeout(() => controller.abort(), 4000) : null;

    (async () => {
      try {
        const response = await fetch(`${API_URL}/api/quiz/questions?_t=${Date.now()}`, {
          cache: 'no-store',
          signal: controller ? controller.signal : undefined,
        });
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const payload = await response.json();
        if (cancelled) return;
        const { general, specific } = normalizeQuestionList(payload?.questions);
        if (general.length > 0) {
          setGeneralQuestions(general);
        }
        const totalSpecific = Object.values(specific).reduce((sum, list) => sum + list.length, 0);
        if (Array.isArray(payload?.questions) && (general.length > 0 || totalSpecific > 0)) {
          setSpecificQuestionsByCategory(specific);
        }
      } catch {
        // Fallback to static quizData defaults if offline or backend unavailable
      } finally {
        if (timeoutId) clearTimeout(timeoutId);
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      if (timeoutId) clearTimeout(timeoutId);
      if (controller) controller.abort();
    };
  }, []);

  return { generalQuestions, specificQuestionsByCategory, loading };
}
