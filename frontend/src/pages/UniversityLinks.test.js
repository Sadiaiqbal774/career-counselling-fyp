import { formatUniversityLinks } from './UniversityRecommender';

jest.mock('../context/AuthContext', () => ({ useAuth: () => ({ currentUser: null }) }));
jest.mock('../lib/supabase', () => ({ __esModule: true, default: {} }));

describe('formatUniversityLinks', () => {
  test('a name is not matched by a short piece inside another word', () => {
    // "Institute" contains "itu" and used to open ITU's website.
    const { websiteUrl } = formatUniversityLinks('', 'Pakistan Institute of Engineering and Applied Sciences');
    expect(websiteUrl).not.toContain('itu.edu.pk');
  });

  test('ITU is not sent to Punjab University', () => {
    expect(formatUniversityLinks('', 'Information Technology University of the Punjab').websiteUrl)
      .toBe('https://itu.edu.pk');
  });

  test('the official link from the backend is used for website and apply', () => {
    const links = formatUniversityLinks('https://lahore.comsats.edu.pk', 'COMSATS University Islamabad (Lahore Campus)');
    // The campus's own site from the backend wins over the general COMSATS homepage.
    expect(links.websiteUrl).toBe('https://lahore.comsats.edu.pk');
    expect(links.applyUrl).toBe(links.websiteUrl);
  });

  test('third-party pages are never used as the university website', () => {
    const { websiteUrl } = formatUniversityLinks('https://blog.maqsad.io/blog/some-uni', 'Some New University');
    expect(websiteUrl.startsWith('https://www.google.com/search')).toBe(true);
  });
});
