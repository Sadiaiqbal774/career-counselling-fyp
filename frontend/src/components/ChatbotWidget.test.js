import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ChatbotWidget from './ChatbotWidget';

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ currentUser: null, getAccessToken: async () => null }),
}));

jest.mock('../data/userData', () => ({
  readUserQuizData: () => null,
}));

describe('ChatbotWidget', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    global.fetch = jest.fn().mockResolvedValue({
      json: async () => ({ responses: [] }),
    });
  });

  afterEach(() => {
    if (originalFetch) global.fetch = originalFetch;
    else delete global.fetch;
  });

  test('minimizes and restores the chat without losing its contents', () => {
    render(
      <MemoryRouter>
        <ChatbotWidget />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole('button', { name: 'Open chat assistant' }));
    expect(screen.getByRole('textbox', { name: 'Chat message' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Minimize chat assistant' }));
    expect(screen.queryByRole('textbox', { name: 'Chat message' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Restore chat assistant' })).toBeInTheDocument();
    expect(screen.getByText('CareerGuide Assistant')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Restore chat assistant' }));
    expect(screen.getByRole('textbox', { name: 'Chat message' })).toBeInTheDocument();
  });
});
