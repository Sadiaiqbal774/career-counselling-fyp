import React from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Dashboard from './Dashboard';

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ currentUser: { name: 'Test Student' } }),
}));

jest.mock('../data/bookmarkData', () => ({
  useUserCloudData: () => ({
    bookmarks: { universities: [], scholarships: [] },
    recommender: {
      result: {
        universities: [
          { University: 'Low chance', Merit: 90, your_marks: 70 },
          { University: 'Top match', Merit: 70, your_marks: 90 },
          { University: 'Second match', Merit: 80, your_marks: 85 },
          { University: 'Third match', Merit: 85, your_marks: 90 },
          { University: 'Fourth match', Merit: 80, your_marks: 82 },
          { University: 'Fifth match', Merit: 70, your_marks: 72 },
        ],
      },
    },
  }),
}));

jest.mock('../hooks/useQuizScores', () => ({
  __esModule: true,
  default: () => ({ scores: null, topCategories: [] }),
}));

jest.mock('../hooks/useUserProfile', () => ({
  __esModule: true,
  default: () => ({ profileCompletion: 0 }),
}));

describe('Dashboard layout', () => {
  test('keeps hero simple and places the clickable saved card beside career assessment', () => {
    const { container } = render(
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Dashboard />
      </MemoryRouter>
    );
    const hero = container.querySelector('.md-hero');

    expect(hero.querySelectorAll('img')).toHaveLength(0);
    expect(hero.querySelector('.md-cap-scene')).not.toBeInTheDocument();
    expect(hero.querySelector('.md-hero__wave')).toHaveTextContent('👋');
    expect(hero.querySelector('.md-hero__name')).toHaveTextContent('Test!');
    expect(container.querySelectorAll('.md-nav__shade')).toHaveLength(6);

    const savedGrid = container.querySelector('.md-grid--two');
    expect(savedGrid.children).toHaveLength(2);
    expect(savedGrid.children[0]).toHaveClass('md-sec');
    expect(savedGrid.children[0]).toHaveTextContent('Your career assessment');
    expect(savedGrid.children[1]).toHaveClass('md-nav--saved');
    expect(savedGrid.children[1].tagName).toBe('BUTTON');
    expect(savedGrid.children[1]).toHaveTextContent('Saved');
    expect(savedGrid).not.toHaveTextContent('Scholarships available');
    expect(savedGrid).not.toHaveTextContent('University recommender');
    expect(container.querySelector('.md-road li:nth-child(3) .md-road__car')).toBeInTheDocument();
  });
});
