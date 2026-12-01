export const answerScores = {
  'Strongly Agree': 5,
  Agree: 4,
  Neutral: 3,
  Disagree: 2,
  'Strongly Disagree': 1,
};

export const defaultQuestionOptions = Object.entries(answerScores).map(([label, points]) => ({
  label,
  points,
}));

export const categoryOrder = ['Technology', 'Medical', 'Business', 'Arts'];

const categoryAliasMap = {
  technology: 'Technology',
  technical: 'Technology',
  tech: 'Technology',
  medical: 'Medical',
  medicine: 'Medical',
  healthcare: 'Medical',
  business: 'Business',
  arts: 'Arts',
  'creative arts': 'Arts',
};

export function normalizeQuizCategory(category) {
  if (!category || typeof category !== 'string') return null;
  return categoryAliasMap[category.trim().toLowerCase()] || null;
}

export function getQuestionOptions(question) {
  if (Array.isArray(question?.options) && question.options.length > 0) {
    return question.options.map((opt) => ({
      label: String(opt.label ?? ''),
      points: Number(opt.points) || 0,
    }));
  }
  return defaultQuestionOptions;
}

export function resolveOptionPoints(question, selectedLabel) {
  if (!selectedLabel) return 0;
  const options = getQuestionOptions(question);
  const matched = options.find((opt) => opt.label === selectedLabel);
  if (matched) return Number(matched.points) || 0;
  return Number(answerScores[selectedLabel]) || 0;
}

export function getQuestionMaxPoints(question) {
  const options = getQuestionOptions(question);
  if (!options.length) return 5;
  return Math.max(...options.map((opt) => Number(opt.points) || 0), 0);
}

export function calculateQuizScores(questions, answers, baseScores = null) {
  const accumulator = { ...getEmptyScores(), ...(baseScores || {}) };
  (questions || []).forEach((question) => {
    const category = normalizeQuizCategory(question.category);
    if (!category || !categoryOrder.includes(category)) return;
    const answer = answers?.[question.id];
    if (answer) {
      accumulator[category] = (Number(accumulator[category]) || 0) + resolveOptionPoints(question, answer);
    }
  });
  return accumulator;
}

export function computeMaxQuizScore(genQuestions, specificByCat, topCategories = []) {
  const generalMax = (genQuestions || []).reduce((sum, q) => sum + getQuestionMaxPoints(q), 0);
  const targetCats = Array.isArray(topCategories) && topCategories.length > 0
    ? topCategories
    : ['Technology'];
  const specificMax = targetCats.reduce(
    (sum, cat) => sum + ((specificByCat?.[cat] || []).reduce((s, q) => s + getQuestionMaxPoints(q), 0)),
    0,
  );
  return Math.max(1, generalMax + specificMax);
}

export const storageKeys = {
  scores: 'careerQuizScores',
  topCategories: 'careerQuizTopCategories',
  profile: 'careerUserProfile',
};

export const userStorageKey = (key, userId) => `${key}:${userId || 'guest'}`;

export const generalQuestions = [
  {
    id: 1,
    category: 'Technology',
    text: 'I enjoy solving problems with computers, apps, or digital tools.',
  },
  {
    id: 2,
    category: 'Business',
    text: 'I like planning projects, organizing tasks, and leading teams.',
  },
  {
    id: 3,
    category: 'Medical',
    text: 'I am interested in helping people stay healthy and feel better.',
  },
  {
    id: 4,
    category: 'Arts',
    text: 'I enjoy drawing, music, writing, or other creative activities.',
  },
  {
    id: 5,
    category: 'Technology',
    text: 'I would like to learn how websites, apps, or games are built.',
  },
  {
    id: 6,
    category: 'Business',
    text: 'I like working with money, sales, marketing, or business ideas.',
  },
  {
    id: 7,
    category: 'Medical',
    text: 'I stay calm and focused when I need to support someone in need.',
  },
  {
    id: 8,
    category: 'Arts',
    text: 'I enjoy expressing ideas through design, performance, or storytelling.',
  },
];

export const specificQuestionsByCategory = {
  Technology: [
    {
      id: 1,
      category: 'Technology',
      text: 'I enjoy learning about coding, software, and new digital tools.',
    },
    {
      id: 2,
      category: 'Technology',
      text: 'I like finding efficient ways to automate repetitive work.',
    },
    {
      id: 3,
      category: 'Technology',
      text: 'I would enjoy building apps, websites, or smart systems.',
    },
    {
      id: 4,
      category: 'Technology',
      text: 'I am curious about data, cybersecurity, or artificial intelligence.',
    },
  ],
  Medical: [
    {
      id: 1,
      category: 'Medical',
      text: 'I enjoy learning about the human body and health science.',
    },
    {
      id: 2,
      category: 'Medical',
      text: 'I would like to care for patients or support their recovery.',
    },
    {
      id: 3,
      category: 'Medical',
      text: 'I can handle careful, detail-oriented work in health-related settings.',
    },
    {
      id: 4,
      category: 'Medical',
      text: 'I am interested in medicine, nursing, or allied health careers.',
    },
  ],
  Business: [
    {
      id: 1,
      category: 'Business',
      text: 'I enjoy making plans, setting goals, and managing resources.',
    },
    {
      id: 2,
      category: 'Business',
      text: 'I like persuading people and sharing ideas clearly.',
    },
    {
      id: 3,
      category: 'Business',
      text: 'I am interested in entrepreneurship, marketing, or finance.',
    },
    {
      id: 4,
      category: 'Business',
      text: 'I enjoy making decisions that help a team or company grow.',
    },
  ],
  Arts: [
    {
      id: 1,
      category: 'Arts',
      text: 'I enjoy creating artwork, music, or visual designs.',
    },
    {
      id: 2,
      category: 'Arts',
      text: 'I like expressing feelings or stories through creative work.',
    },
    {
      id: 3,
      category: 'Arts',
      text: 'I am interested in media, animation, theatre, or content creation.',
    },
    {
      id: 4,
      category: 'Arts',
      text: 'I enjoy thinking creatively and trying original ideas.',
    },
  ],
};

export const careerRecommendations = {
  Technology: 'Software Developer or IT Specialist',
  Medical: 'Doctor, Nurse, or Healthcare Professional',
  Business: 'Business Analyst, Marketer, or Entrepreneur',
  Arts: 'Graphic Designer, Artist, or Creative Professional',
};

export function getEmptyScores() {
  return {
    Technology: 0,
    Medical: 0,
    Business: 0,
    Arts: 0,
  };
}

export function getTopCategories(scores, amount = 2) {
  return Object.entries(scores)
    .sort((first, second) => second[1] - first[1])
    .slice(0, amount)
    .map(([category]) => category);
}

/**
 * Returns ALL categories that share the single highest score.
 * - 1 clear winner  → [winner]
 * - 2 tied for top  → [cat1, cat2]
 * - 3 tied for top  → [cat1, cat2, cat3]
 * - all 4 tied      → [cat1, cat2, cat3, cat4]
 * Order is preserved by categoryOrder.
 */
export function getTopTiedCategories(scores) {
  const entries = Object.entries(scores);
  if (!entries.length) return ['Technology'];
  const maxScore = Math.max(...entries.map(([, v]) => v));
  // Keep stable ordering consistent with categoryOrder
  return categoryOrder.filter((cat) => (scores[cat] ?? 0) === maxScore);
}

export function getHighestCategory(scores) {
  if (!scores || !Object.keys(scores).length) return 'Technology';
  const maxScore = Math.max(...Object.values(scores));
  // When tied, pick the first category by categoryOrder (Technology → Medical → Business → Arts)
  // This prevents an unstable sort from randomly picking Arts or any other trailing category
  return categoryOrder.find((cat) => (scores[cat] ?? 0) === maxScore) ?? 'Technology';
}

