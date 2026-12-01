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

  test('normalizeQuizCategory maps Technical alias to Technology and rejects unknown categories', () => {
    expect(normalizeQuizCategory('Technical')).toBe('Technology');
    expect(normalizeQuizCategory('technology')).toBe('Technology');
    expect(normalizeQuizCategory('Medical')).toBe('Medical');
    expect(normalizeQuizCategory('Unknown')).toBeNull();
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
  });
});
