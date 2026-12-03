// Remembers (for this browser tab, up to 1 hour) that the user arrived through a real
// password-reset link. The reset page only offers the "Set new password" form when this is
// set, so an ordinary signed-in session cannot be used to change the password there.

const RECOVERY_FLAG = 'cg-password-recovery';
const MAX_AGE_MS = 60 * 60 * 1000;

export function markPasswordRecovery() {
  try {
    sessionStorage.setItem(RECOVERY_FLAG, String(Date.now()));
  } catch (_) {}
}

export function hasPasswordRecovery() {
  try {
    const raw = sessionStorage.getItem(RECOVERY_FLAG);
    if (!raw) return false;
    return Date.now() - Number(raw) < MAX_AGE_MS;
  } catch (_) {
    return false;
  }
}

export function clearPasswordRecovery() {
  try {
    sessionStorage.removeItem(RECOVERY_FLAG);
  } catch (_) {}
}

export function urlLooksLikeRecovery(hash = '', search = '') {
  return hash.includes('type=recovery') || search.includes('type=recovery');
}
