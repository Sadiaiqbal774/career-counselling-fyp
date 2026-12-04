import { assessmentDomainOf } from './AdminDashboard';

jest.mock('../lib/supabase', () => ({ __esModule: true, default: {} }));

describe('assessmentDomainOf', () => {
  test('every assessment lands in exactly one of the five domains', () => {
    expect(assessmentDomainOf('Technology', 'Software Engineer')).toBe('Technology');
    expect(assessmentDomainOf('', 'Civil Engineer')).toBe('Engineering');
    expect(assessmentDomainOf('Business', '')).toBe('Business');
    expect(assessmentDomainOf('Medical', 'Doctor')).toBe('Medical');
    expect(assessmentDomainOf('Arts', 'Graphic Designer')).toBe('Arts');
    expect(assessmentDomainOf(undefined, undefined)).toBe('Arts');
  });

  test('"ai" only counts as a whole word', () => {
    expect(assessmentDomainOf('', 'AI Researcher')).toBe('Technology');
    expect(assessmentDomainOf('', 'Fitness Trainer')).toBe('Arts');
  });
});
