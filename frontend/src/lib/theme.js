export function themeKeyFor(userId) {
  return `career-guide-settings:${userId || 'guest'}`;
}

export function readThemeSettings(userId) {
  const defaults = { darkMode: false };
  if (typeof window === 'undefined' || !window.localStorage) {
    return defaults;
  }
  try {
    const raw = window.localStorage.getItem(themeKeyFor(userId));
    if (!raw) return defaults;
    const parsed = JSON.parse(raw);
    return { ...defaults, ...parsed };
  } catch (_) {
    return defaults;
  }
}

// The last light/dark choice made on this browser. The admin portal has no
// student account, so it follows this value.
export const LAST_THEME_KEY = 'career-guide-theme:last';

export function saveThemeSettings(userId, settings) {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    window.localStorage.setItem(themeKeyFor(userId), JSON.stringify(settings));
    if (settings && typeof settings.darkMode !== 'undefined') {
      window.localStorage.setItem(LAST_THEME_KEY, settings.darkMode ? 'dark' : 'light');
    }
  } catch (_) {}
}

export function rememberLastDarkMode(isDark) {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    window.localStorage.setItem(LAST_THEME_KEY, isDark ? 'dark' : 'light');
  } catch (_) {}
}

export function readLastDarkMode() {
  if (typeof window === 'undefined' || !window.localStorage) {
    return false;
  }
  try {
    return window.localStorage.getItem(LAST_THEME_KEY) === 'dark';
  } catch (_) {
    return false;
  }
}

export function applyTheme(isDark) {
  if (typeof document === 'undefined' || !document.documentElement) {
    return;
  }
  const root = document.documentElement;
  const dark = Boolean(isDark);
  root.classList.toggle('dark', dark);
  root.classList.toggle('dark-mode', dark);
  root.setAttribute('data-theme', dark ? 'dark' : 'light');
}

