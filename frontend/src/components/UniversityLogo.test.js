jest.mock('../data/localLogos.json', () => ({ have: ['comsats.edu.pk', 'nust.edu.pk'], none: ['uob.edu.pk'] }));

const { localLogoFor, NO_LOGO_SOURCE } = require('./UniversityLogo');

describe('localLogoFor', () => {
  const s2 = (domain) => `https://www.google.com/s2/favicons?sz=128&domain=${domain}`;

  test('uses the shipped logo for a known domain', () => {
    expect(localLogoFor(s2('nust.edu.pk'))).toBe('/logos/nust.edu.pk.png');
  });

  test('a subdomain falls back to its parent site', () => {
    expect(localLogoFor(s2('ww2.comsats.edu.pk'))).toBe('/logos/comsats.edu.pk.png');
  });

  test('a site with no usable icon shows initials, not the service globe', () => {
    expect(localLogoFor(s2('uob.edu.pk'))).toBe(NO_LOGO_SOURCE);
  });

  test('unknown domains and other URLs keep their own source', () => {
    expect(localLogoFor(s2('example.org'))).toBe('');
    expect(localLogoFor('https://cdn.example.org/logo.png')).toBe('');
    expect(localLogoFor('')).toBe('');
  });
});
