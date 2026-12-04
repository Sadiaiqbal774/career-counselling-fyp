// Saved universities/scholarships and the last University Recommender result.
//
// This data lives in Supabase (through the backend's /api/me/* endpoints), never in
// localStorage. The module keeps one in-memory copy for the signed-in student so every
// page shows the same saved items, and pages re-render through useUserCloudData().
import { useEffect, useSyncExternalStore } from 'react';
import { useAuth } from '../context/AuthContext';

const resolveApiUrl = () => {
  const envUrl = (process.env.REACT_APP_API_URL || '').trim().replace(/\/+$/, '');
  if (envUrl) return envUrl;
  if (typeof window !== 'undefined' && !['localhost', '127.0.0.1'].includes(window.location.hostname)) {
    return 'https://career-counselling-fyp.onrender.com';
  }
  return 'http://127.0.0.1:5000';
};

const API_URL = resolveApiUrl();

// Keys the old version kept in localStorage; removed once their data is in Supabase.
const LEGACY_KEYS = (uid) => [
  `career-guide-bookmarks-${uid || 'guest'}`,
  `universityRecommenderForm:${uid || 'guest'}`,
  `universityRecommenderResult:${uid || 'guest'}`,
];

const emptyState = () => ({
  userId: null,
  loaded: false,
  error: '',
  bookmarks: { universities: [], scholarships: [] },
  recommender: null,
});

let state = emptyState();
let tokenGetter = null;
let loadingFor = null;
const listeners = new Set();

function setState(patch) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener());
}

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const getSnapshot = () => state;

async function apiRequest(path, options = {}) {
  const token = tokenGetter ? await tokenGetter() : null;
  if (!token) throw new Error('Please sign in again to sync your saved items.');
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
      ...(options.headers || {}),
    },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.message || `Request failed (${response.status})`);
  return body;
}

function readLegacy(uid) {
  try {
    const [bookmarkKey, formKey, resultKey] = LEGACY_KEYS(uid);
    const bookmarks = JSON.parse(localStorage.getItem(bookmarkKey) || 'null');
    const form = JSON.parse(localStorage.getItem(formKey) || 'null');
    const result = JSON.parse(localStorage.getItem(resultKey) || 'null');
    return { bookmarks, form, result };
  } catch {
    return {};
  }
}

function clearLegacy(uid) {
  try {
    LEGACY_KEYS(uid).forEach((key) => localStorage.removeItem(key));
  } catch {
    // storage unavailable
  }
}

async function loadFor(userId) {
  if (!userId || loadingFor === userId) return;
  loadingFor = userId;
  setState({ ...emptyState(), userId });
  try {
    const data = await apiRequest('/api/me/data');
    if (state.userId !== userId) return;
    let { bookmarks, recommender } = data;
    bookmarks = {
      universities: Array.isArray(bookmarks?.universities) ? bookmarks.universities : [],
      scholarships: Array.isArray(bookmarks?.scholarships) ? bookmarks.scholarships : [],
    };

    // One-time move of anything the old version left in this browser.
    const legacy = readLegacy(userId);
    const hasCloudBookmarks = bookmarks.universities.length + bookmarks.scholarships.length > 0;
    const legacyBookmarks = legacy.bookmarks || {};
    const legacyCount = (legacyBookmarks.universities?.length || 0) + (legacyBookmarks.scholarships?.length || 0);
    if (!hasCloudBookmarks && legacyCount > 0) {
      bookmarks = {
        universities: Array.isArray(legacyBookmarks.universities) ? legacyBookmarks.universities : [],
        scholarships: Array.isArray(legacyBookmarks.scholarships) ? legacyBookmarks.scholarships : [],
      };
      await apiRequest('/api/me/bookmarks', { method: 'PUT', body: JSON.stringify(bookmarks) });
    }
    if (!recommender && legacy.form && legacy.result) {
      const moved = await apiRequest('/api/me/recommender', {
        method: 'PUT',
        body: JSON.stringify({ form: legacy.form, result: legacy.result }),
      });
      recommender = moved.recommender;
    }
    clearLegacy(userId);
    setState({ loaded: true, bookmarks, recommender: recommender || null, error: '' });
  } catch (err) {
    if (state.userId === userId) setState({ loaded: true, error: err.message });
  } finally {
    if (loadingFor === userId) loadingFor = null;
  }
}

const itemKey = (item) => item?.id || item?.name || item?.University || item?.degree_name;

export function getBookmarks() {
  return state.bookmarks;
}

export function isItemBookmarked(_userId, type, item) {
  const id = itemKey(item);
  return (state.bookmarks[type] || []).some((saved) => itemKey(saved) === id);
}

export async function toggleItemBookmark(_userId, type, item) {
  const previous = state.bookmarks;
  const list = previous[type] || [];
  const id = itemKey(item);
  const exists = list.some((saved) => itemKey(saved) === id);
  const nextList = exists
    ? list.filter((saved) => itemKey(saved) !== id)
    : [...list, { ...item, savedAt: new Date().toISOString() }];
  const next = { ...previous, [type]: nextList };
  setState({ bookmarks: next });
  try {
    await apiRequest('/api/me/bookmarks', { method: 'PUT', body: JSON.stringify(next) });
  } catch (err) {
    setState({ bookmarks: previous, error: err.message });
    throw err;
  }
  return !exists;
}

export async function saveRecommenderResult(form, result) {
  setState({ recommender: { form, result, savedAt: new Date().toISOString() } });
  const saved = await apiRequest('/api/me/recommender', { method: 'PUT', body: JSON.stringify({ form, result }) });
  if (saved.recommender) setState({ recommender: saved.recommender });
}

export async function clearRecommenderResult() {
  setState({ recommender: null });
  await apiRequest('/api/me/recommender', { method: 'DELETE' });
}

/** The signed-in student's saved items and last recommender result, loaded from Supabase. */
export function useUserCloudData() {
  const { currentUser, getAccessToken } = useAuth();
  const snapshot = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  const userId = currentUser?.id || null;

  useEffect(() => {
    tokenGetter = getAccessToken || null;
    if (!userId) {
      if (state.userId) setState(emptyState());
      return;
    }
    if (state.userId !== userId) loadFor(userId);
  }, [userId, getAccessToken]);

  return snapshot.userId === userId ? snapshot : { ...emptyState(), userId };
}

// Test helper: reset the in-memory copy.
export function __resetUserCloudData() {
  state = emptyState();
  loadingFor = null;
  listeners.forEach((listener) => listener());
}
