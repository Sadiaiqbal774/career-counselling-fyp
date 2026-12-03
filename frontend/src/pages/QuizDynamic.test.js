import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import {
  calculateQuizScores,
  computeMaxQuizScore,
  getHighestCategory,
  normalizeQuizCategory,
  storageKeys,
  userStorageKey,
} from '../data/quizData';
import GeneralQuiz from './GeneralQuiz';
import SpecificQuiz from './SpecificQuiz';
import Result from './Result';

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ currentUser: null }),
}));

jest.mock('../lib/supabase', () => ({
  __esModule: true,
  default: {
    from: () => ({
      upsert: jest.fn().mockResolvedValue({ error: null }),
      select: () => ({
        eq: () => ({
          order: () => ({
            limit: () => Promise.resolve({ data: [], error: null }),
          }),
        }),
      }),
    }),
  },
}));

describe('Dynamic Quiz MCQs & Category Scoring', () => {
  afterEach(() => {
    localStorage.clear();
    jest.restoreAllMocks();
  });

  test('normalizeQuizCategory maps Technical and Engineering aliases and rejects unknown categories', () => {
    expect(normalizeQuizCategory('Technical')).toBe('Technology');
    expect(normalizeQuizCategory('technology')).toBe('Technology');
    expect(normalizeQuizCategory('Engineering')).toBe('Engineering');
    expect(normalizeQuizCategory('eng')).toBe('Engineering');
    expect(normalizeQuizCategory('Medical')).toBe('Medical');
    expect(normalizeQuizCategory('Unknown')).toBeNull();
  });

  test('Result suggests Engineering careers when Engineering has the highest score', () => {
    localStorage.setItem(
      userStorageKey(storageKeys.scores, 'guest'),
      JSON.stringify({ Technology: 10, Engineering: 28, Medical: 8, Business: 6, Arts: 4 }),
    );
    localStorage.setItem(
      userStorageKey(storageKeys.topCategories, 'guest'),
      JSON.stringify(['Engineering']),
    );

    render(
      <MemoryRouter initialEntries={['/result']}>
        <Result />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { name: 'Engineering' })).toBeInTheDocument();
    expect(screen.getAllByText(/Engineering \(Electrical, Mechanical, Civil, Chemical or Computer\)/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Civil Engineering')).toBeInTheDocument();
    expect(screen.getByText('Mechanical Engineering')).toBeInTheDocument();
    expect(screen.getByText('Electrical Engineering')).toBeInTheDocument();
  });

  test('calculateQuizScores includes newly added MCQ points in Technology total and changes winner', () => {
    const questions = [
      {
        id: 'q_med',
        quizType: 'general',
        category: 'Medical',
        text: 'Medical interest',
        options: [
          { label: 'Agree', points: 4 },
          { label: 'Disagree', points: 1 },
        ],
      },
      {
        id: 'q_tech_admin',
        quizType: 'general',
        category: 'Technical',
        text: 'Admin-added technical MCQ',
        options: [
          { label: 'Always', points: 10 },
          { label: 'Never', points: 0 },
        ],
      },
    ];

    const scores = calculateQuizScores(questions, {
      q_med: 'Agree',
      q_tech_admin: 'Always',
    });

    expect(scores.Medical).toBe(4);
    expect(scores.Technology).toBe(10);
    expect(getHighestCategory(scores)).toBe('Technology');
  });

  test('computeMaxQuizScore adapts when questions are added or removed', () => {
    const general = [
      { id: '1', category: 'Technology', options: [{ label: 'A', points: 10 }, { label: 'B', points: 1 }] },
      { id: '2', category: 'Medical', options: [{ label: 'A', points: 5 }, { label: 'B', points: 1 }] },
    ];
    const specific = {
      Technology: [{ id: 's1', category: 'Technology', options: [{ label: 'A', points: 6 }, { label: 'B', points: 0 }] }],
    };
    expect(computeMaxQuizScore(general, specific, ['Technology'])).toBe(21);
  });

  test('GeneralQuiz and SpecificQuiz load admin-added Technology MCQ and update final score', async () => {
    const mockQuestions = [
      {
        id: 'gen_med_1',
        quizType: 'general',
        category: 'Medical',
        text: 'Do you like healthcare?',
        options: [
          { label: 'Strongly Agree', points: 5 },
          { label: 'Strongly Disagree', points: 1 },
        ],
      },
      {
        id: 'gen_tech_added',
        quizType: 'general',
        category: 'Technology',
        text: 'Admin Added: Do you like coding?',
        options: [
          { label: 'Yes Definitely', points: 8 },
          { label: 'Not At All', points: 0 },
        ],
      },
      {
        id: 'spec_tech_added',
        quizType: 'specific',
        category: 'Technology',
        text: 'Admin Specific: Build web apps?',
        options: [
          { label: 'Love Building', points: 7 },
          { label: 'Skip', points: 0 },
        ],
      },
    ];

    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ questions: mockQuestions }),
    });

    render(
      <MemoryRouter initialEntries={['/general-quiz']}>
        <Routes>
          <Route path="/general-quiz" element={<GeneralQuiz />} />
          <Route path="/specific-quiz" element={<SpecificQuiz />} />
          <Route path="/result" element={<div>Result Page</div>} />
        </Routes>
      </MemoryRouter>,
    );

    // Question 1 (Medical) -> pick 5 pts
    await screen.findByText('Do you like healthcare?');
    fireEvent.click(screen.getByRole('button', { name: 'Strongly Agree' }));
    fireEvent.click(screen.getByRole('button', { name: 'Next Question' }));

    // Question 2 (Admin-added Technology MCQ) -> pick 8 pts
    await screen.findByText('Admin Added: Do you like coding?');
    fireEvent.click(screen.getByRole('button', { name: 'Yes Definitely' }));
    fireEvent.click(screen.getByRole('button', { name: 'Finish Quiz' }));

    // Transitions to SpecificQuiz covering Technology (8 > 5)
    await screen.findByText('Admin Specific: Build web apps?');
    fireEvent.click(screen.getByRole('button', { name: 'Love Building' }));
    fireEvent.click(screen.getByRole('button', { name: 'See Result' }));

    await waitFor(() => {
      expect(screen.getByText('Result Page')).toBeInTheDocument();
    });

    const savedScores = JSON.parse(localStorage.getItem(userStorageKey(storageKeys.scores, 'guest')));
    // General (8) + Specific (7) = 15 points in Technology
    expect(savedScores.Technology).toBe(15);
    expect(savedScores.Medical).toBe(5);
    expect(localStorage.getItem(userStorageKey(storageKeys.stage, 'guest'))).toBe('complete');
  });
});

describe('Tie-breaker and Specific Quiz button', () => {
  const tiedQuestions = [
    { id: 'g_tech', quizType: 'general', category: 'Technology', text: 'General tech?' },
    { id: 'g_med', quizType: 'general', category: 'Medical', text: 'General medical?' },
    { id: 's_tech_1', quizType: 'specific', category: 'Technology', text: 'Specific tech 1?' },
    { id: 's_tech_2', quizType: 'specific', category: 'Technology', text: 'Specific tech 2?' },
    { id: 's_med_1', quizType: 'specific', category: 'Medical', text: 'Specific medical 1?' },
    { id: 's_med_2', quizType: 'specific', category: 'Medical', text: 'Specific medical 2?' },
  ];

  const renderQuizFlow = () => render(
    <MemoryRouter initialEntries={['/general-quiz']}>
      <Routes>
        <Route path="/general-quiz" element={<GeneralQuiz />} />
        <Route path="/specific-quiz" element={<SpecificQuiz />} />
        <Route path="/result" element={<div>Result Page</div>} />
      </Routes>
    </MemoryRouter>,
  );

  const answer = async (questionText, option, nextLabel = 'Next Question') => {
    await screen.findByText(questionText);
    fireEvent.click(screen.getByRole('button', { name: option }));
    fireEvent.click(screen.getByRole('button', { name: nextLabel }));
  };

  beforeEach(() => {
    global.fetch = jest.fn().mockResolvedValue({ ok: true, json: async () => ({ questions: tiedQuestions }) });
  });

  afterEach(() => {
    localStorage.clear();
  });

  test('a tie is broken by more Strongly Agree answers', async () => {
    renderQuizFlow();
    await answer('General tech?', 'Agree');
    await answer('General medical?', 'Agree', 'Finish Quiz');
    // Technology 5 + 3 = 8 (one Strongly Agree); Medical 4 + 4 = 8 (none)
    await answer('Specific tech 1?', 'Strongly Agree');
    await answer('Specific tech 2?', 'Neutral');
    await answer('Specific medical 1?', 'Agree');
    await answer('Specific medical 2?', 'Agree', 'See Result');

    await screen.findByText('Result Page');
    const scores = JSON.parse(localStorage.getItem(userStorageKey(storageKeys.scores, 'guest')));
    expect(scores.Technology).toBe(scores.Medical);
    expect(JSON.parse(localStorage.getItem(userStorageKey(storageKeys.topCategories, 'guest')))).toEqual(['Technology']);
  });

  test('a complete tie asks the student to choose', async () => {
    renderQuizFlow();
    await answer('General tech?', 'Agree');
    await answer('General medical?', 'Agree', 'Finish Quiz');
    await answer('Specific tech 1?', 'Agree');
    await answer('Specific tech 2?', 'Agree');
    await answer('Specific medical 1?', 'Agree');
    await answer('Specific medical 2?', 'Agree', 'See Result');

    await screen.findByText('If you could study only one of these, which would you choose?');
    fireEvent.click(screen.getByRole('button', { name: /Medical/ }));

    await screen.findByText('Result Page');
    expect(JSON.parse(localStorage.getItem(userStorageKey(storageKeys.topCategories, 'guest')))).toEqual(['Medical']);
  });

  test('Result shows the tie-breaker winner and hides Take Specific Quiz once done', () => {
    localStorage.setItem(userStorageKey(storageKeys.scores, 'guest'), JSON.stringify({ Technology: 12, Engineering: 4, Medical: 12, Business: 4, Arts: 4 }));
    localStorage.setItem(userStorageKey(storageKeys.topCategories, 'guest'), JSON.stringify(['Medical']));
    localStorage.setItem(userStorageKey(storageKeys.stage, 'guest'), 'complete');

    render(
      <MemoryRouter initialEntries={['/result']}>
        <Result />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { name: 'Healthcare' })).toBeInTheDocument();
    expect(screen.queryByText('Take Specific Quiz')).not.toBeInTheDocument();
    expect(screen.getByText('Retake Quiz')).toBeInTheDocument();
  });

  test('Take Specific Quiz shows only when just the General Quiz is done', () => {
    localStorage.setItem(userStorageKey(storageKeys.scores, 'guest'), JSON.stringify({ Technology: 8, Engineering: 4, Medical: 6, Business: 4, Arts: 4 }));
    localStorage.setItem(userStorageKey(storageKeys.topCategories, 'guest'), JSON.stringify(['Technology']));
    localStorage.setItem(userStorageKey(storageKeys.stage, 'guest'), 'general');

    render(
      <MemoryRouter initialEntries={['/result']}>
        <Result />
      </MemoryRouter>,
    );

    expect(screen.getByText('Take Specific Quiz')).toBeInTheDocument();
  });
});
