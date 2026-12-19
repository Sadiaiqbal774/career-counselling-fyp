jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ currentUser: null }),
}));

jest.mock('../lib/supabase', () => ({
  __esModule: true,
  default: {
    auth: {
      getSession: jest.fn(),
    },
  },
}));

import supabase from '../lib/supabase';
import { __resetUserCloudData, getBookmarks, toggleItemBookmark } from './bookmarkData';

describe('saved item authentication', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    jest.clearAllMocks();
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({}),
    });
    supabase.auth.getSession.mockResolvedValue({
      data: { session: { access_token: 'active-session-token' } },
      error: null,
    });
    __resetUserCloudData();
  });

  afterEach(() => {
    if (originalFetch) global.fetch = originalFetch;
    else delete global.fetch;
  });

  test('syncs a saved item with the active Supabase session token', async () => {
    await toggleItemBookmark('student-1', 'scholarships', { id: 'scholarship-1', name: 'Test scholarship' });

    expect(supabase.auth.getSession).toHaveBeenCalledTimes(1);
    expect(global.fetch).toHaveBeenCalledWith(
      `${(process.env.REACT_APP_API_URL || '').trim().replace(/\/+$/, '') || 'https://career-counselling-fyp.onrender.com'}/api/me/bookmarks`,
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: 'Bearer active-session-token' }),
      })
    );
    expect(getBookmarks().scholarships).toHaveLength(1);
  });

  test('keeps the session-expired prompt when there is no active session', async () => {
    supabase.auth.getSession.mockResolvedValue({
      data: { session: null },
      error: null,
    });

    await expect(
      toggleItemBookmark('student-1', 'scholarships', { id: 'scholarship-1', name: 'Test scholarship' })
    ).rejects.toThrow('Your session has expired. Please sign in again to sync your saved items.');

    expect(global.fetch).not.toHaveBeenCalled();
    expect(getBookmarks().scholarships).toHaveLength(0);
  });
});
