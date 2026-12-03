// A person's name may contain letters (any script, e.g. English or Urdu), spaces,
// dots, apostrophes and hyphens. Digits and other symbols are not allowed.
const NAME_PATTERN = /^\p{L}[\p{L}\p{M}\s.'-]*$/u;

export function validateFullName(rawName) {
  const name = String(rawName || '').trim();
  if (!name) return 'Please enter your full name.';
  if (/\d/.test(name)) return 'Name cannot contain numbers.';
  if (!NAME_PATTERN.test(name)) return 'Name can only contain letters and spaces.';
  const letters = name.replace(/[^\p{L}]/gu, '');
  if (letters.length < 2) return 'Name must have at least 2 letters.';
  if (name.length > 60) return 'Name must be 60 characters or fewer.';
  return '';
}
