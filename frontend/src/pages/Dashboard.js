import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BarChart3,
  Bookmark,
  Bot,
  CalendarDays,
  Check,
  Landmark,
  Laptop,
  MapPin,
  PieChart,
  Route,
  Star,
  UserRound,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { getEmptyScores } from '../data/quizData';
import { useUserCloudData } from '../data/bookmarkData';
import useQuizScores from '../hooks/useQuizScores';
import useUserProfile from '../hooks/useUserProfile';
import UniversityLogo from '../components/UniversityLogo';
import { scholarshipLogo } from './ScholarshipFinder';
import { formatUniversityLinks } from './UniversityRecommender';
import './Dashboard.css';

function universityLogo(u) {
  if (u.logo) return u.logo;
  try {
    const { websiteUrl } = formatUniversityLinks(u.link, u.University || u.university || u.name, u.Program || u.program);
    if (!websiteUrl || websiteUrl.includes('google.com/search')) return '';
    return `https://www.google.com/s2/favicons?sz=128&domain=${new URL(websiteUrl).hostname}`;
  } catch {
    return '';
  }
}

const API_URL = (process.env.REACT_APP_API_URL || '').trim().replace(/\/+$/, '')
  || 'https://career-counselling-fyp.onrender.com';

const FIELD_KEYWORDS = {
  technology: ['technology', 'computer', 'it'],
  engineering: ['engineering', 'technology'],
  medical: ['medical', 'health', 'biology'],
  business: ['business', 'commerce', 'management'],
  arts: ['arts', 'social', 'humanities'],
};

function useScholarships() {
  const [list, setList] = useState(null);
  useEffect(() => {
    let cancelled = false;
    fetch(`${API_URL}/scholarships`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((data) => { if (!cancelled) setList(Array.isArray(data) ? data : []); })
      .catch(() => { if (!cancelled) setList([]); });
    return () => { cancelled = true; };
  }, []);
  return list;
}

function matchingScholarships(list, category) {
  if (!Array.isArray(list)) return [];
  const words = FIELD_KEYWORDS[String(category || '').toLowerCase()] || [];
  if (!words.length) return [];
  return list.filter((s) => {
    const field = String(s.field || '').toLowerCase();
    return words.some((w) => field.includes(w));
  });
}

/* Banner art: an open book, a dotted path upward and a graduation cap,
   drawn in the dashboard's own colours. */
function CareerArt() {
  return (
    <svg className="md-hero__art" viewBox="310 4 330 212" preserveAspectRatio="xMaxYMid meet" aria-hidden="true">
      <circle cx="540" cy="110" r="100" fill="var(--md-soft)" opacity=".7" />
      <circle cx="540" cy="110" r="74" fill="var(--md-soft)" />
      <circle cx="540" cy="110" r="100" fill="none" stroke="var(--md-ring)" strokeOpacity=".25" />
      <path d="M392 150 C 420 110, 455 128, 478 104 S 505 80, 512 76" fill="none" stroke="var(--md-ring)" strokeWidth="2.5" strokeLinecap="round" strokeDasharray="1 9" />
      <circle cx="392" cy="150" r="5" fill="var(--md-card)" stroke="var(--md-ring)" strokeWidth="2" />
      <circle cx="460" cy="116" r="5" fill="var(--md-card)" stroke="var(--md-ring)" strokeWidth="2" />
      <g stroke="var(--md-icon)" strokeWidth="2" strokeLinejoin="round">
        <path d="M332 160q30-12 60 0v40q-30-12-60 0z" fill="var(--md-card)" />
        <path d="M392 160q30-12 60 0v40q-30-12-60 0z" fill="var(--md-card)" />
        <path d="M342 172q20-6 40 0M342 182q20-6 40 0M402 172q20-6 40 0M402 182q20-6 40 0" fill="none" strokeOpacity=".45" strokeWidth="1.5" />
      </g>
      <g transform="translate(548 72)">
        <path d="M-34 8v20q34 16 68 0V8" fill="var(--md-icon)" />
        <path d="M0-26 54 0 0 26-54 0z" fill="var(--md-p)" />
        <path d="M0 0 40 10v26" fill="none" stroke="var(--md-ring)" strokeWidth="2.5" strokeLinecap="round" />
        <circle cx="40" cy="40" r="4.5" fill="var(--md-ring)" />
      </g>
      <g fill="var(--md-ring)" opacity=".7">
        <path d="M470 34l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" />
        <path d="M618 150l2 6 6 2-6 2-2 6-2-6-6-2 6-2z" />
        <circle cx="430" cy="60" r="2.5" />
        <circle cx="600" cy="196" r="2.5" />
      </g>
    </svg>
  );
}

function Arrow() {
  return <span className="md-arr" aria-hidden="true"><ArrowRight size={16} /></span>;
}

function Dashboard() {
  const navigate = useNavigate();
  const { currentUser } = useAuth();
  const studentName = currentUser?.name || 'Student';
  const firstName = studentName.split(' ')[0];
  const { profileCompletion } = useUserProfile(currentUser);
  const { bookmarks, recommender } = useUserCloudData();
  const savedUniversities = bookmarks.universities?.length || 0;
  const savedScholarships = bookmarks.scholarships?.length || 0;
  const scholarships = useScholarships();
  const { scores: storedScores, topCategories } = useQuizScores(currentUser);

  // Career fit: same share-of-points numbers the results page shows.
  const hasQuizResults = Boolean(storedScores);
  const scoreMap = storedScores || getEmptyScores();
  const categories = Object.keys(getEmptyScores());
  const totalPoints = categories.reduce((sum, c) => sum + (Number(scoreMap[c]) || 0), 0) || 1;
  const fields = categories
    .map((c) => ({ name: c, points: Number(scoreMap[c]) || 0 }))
    .map((f) => ({ ...f, percent: Math.round((f.points / totalPoints) * 100) }))
    .sort((a, b) => b.points - a.points);
  const topField = (topCategories && topCategories[0]) || (hasQuizResults ? fields[0].name : null);
  const topPercent = hasQuizResults ? (fields.find((f) => f.name === topField) || fields[0]).percent : 0;

  // Universities from the last recommender search, one row per university.
  const rawUniversities = Array.isArray(recommender?.result?.universities) ? recommender.result.universities : null;
  const universities = [];
  if (rawUniversities) {
    const seen = new Set();
    rawUniversities.forEach((u) => {
      const name = u.University || u.university || u.name;
      if (!name || seen.has(name)) return;
      seen.add(name);
      const merit = Number(u.Merit) || null;
      const marks = Number(u.your_marks) || null;
      const eligible = u.eligibility === 'Eligible' || Boolean(merit && marks && marks >= merit);
      const gap = merit && marks ? Math.round((marks - merit) * 10) / 10 : null;
      let chance = eligible ? 80 : 30;
      if (gap != null) chance = Math.max(8, Math.min(98, Math.round(60 + gap * 6)));
      universities.push({
        name,
        logo: universityLogo(u),
        city: u.City || u.city || '',
        program: u.Program || u.program || u.degree_name || '',
        merit,
        marks,
        eligible,
        short: gap != null && gap < 0 ? Math.ceil(-gap) : null,
        chance,
      });
    });
  }
  const eligibleCount = universities.filter((u) => u.eligible).length;

  const fieldScholarships = matchingScholarships(scholarships, topField);
  const scholarshipPicks = (fieldScholarships.length ? fieldScholarships : (scholarships || [])).slice(0, 3);

  const journey = [
    { label: 'Career assessment', note: hasQuizResults ? `${topField} came out on top` : 'Answer a short set of questions', done: hasQuizResults, path: '/general-quiz', cta: 'Start assessment' },
    { label: 'Review your results', note: 'See which fields suit you', done: hasQuizResults, path: '/result', cta: 'View results' },
    { label: 'Shortlist universities', note: rawUniversities ? `${universities.length} match your marks` : 'Enter your marks to see where you qualify', done: rawUniversities != null, path: '/university-recommender', cta: 'Find universities' },
    { label: 'Save scholarships', note: fieldScholarships.length ? `${fieldScholarships.length} match your field` : 'Keep the ones you want', done: savedScholarships > 0, path: '/scholarships', cta: 'Browse scholarships' },
    { label: 'Complete your profile', note: 'Better marks data, better matches', done: profileCompletion === 100, path: '/profile', cta: 'Open profile' },
  ];
  const doneCount = journey.filter((s) => s.done).length;
  const nextIndex = journey.findIndex((s) => !s.done);

  const profilePct = profileCompletion || 0;
  const today = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date());
  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';

  const shortcuts = [
    { icon: Laptop, title: 'Career quiz', text: hasQuizResults ? 'Retake it any time.' : 'Discover your ideal career path.', path: '/general-quiz' },
    { icon: PieChart, title: 'My results', text: 'See your full career report.', path: '/result' },
    { icon: Landmark, title: 'University recommender', text: 'Find universities that match your marks.', path: '/university-recommender' },
    { icon: Star, title: 'Scholarships', text: 'Explore scholarship opportunities.', path: '/scholarships' },
    { icon: Bookmark, title: 'Saved', text: savedUniversities + savedScholarships ? `${savedUniversities + savedScholarships} saved items.` : 'Your saved universities and scholarships.', path: '/saved' },
    { icon: Bot, title: 'AI counsellor', text: 'Ask anything about your career.', action: () => document.querySelector('.chatbot-toggle')?.click() },
  ];

  return (
    <div className="md">
      <div className="md-grid md-grid--top">
        <section className="md-card md-hero">
          <CareerArt />
          <div className="md-hero__text">
            <span className="md-hero__date">{today}</span>
            <h1 className="md-serif">{greeting}, {firstName}!</h1>
            <p>Continue your journey towards the right career.</p>
          </div>
        </section>

        <section className="md-card md-prof">
          <h3><UserRound size={22} /> Profile completion</h3>
          <div className="md-prof__in">
            <span className="md-ring" style={{ '--p': `${profilePct}%` }}><span>{profilePct}%</span></span>
            <div>
              <p>{profilePct < 100 ? 'Complete your profile for better recommendations.' : 'Your profile is complete. Nice work!'}</p>
              <button type="button" className="md-btn md-btn--soft md-btn--sm" onClick={() => navigate('/profile')}>Edit profile</button>
            </div>
          </div>
        </section>
      </div>

      <section className="md-card md-sec md-grid">
        <div className="md-sec__hd" style={{ marginBottom: 0 }}>
          <h3><Route size={20} /> Your roadmap</h3>
          <span>{doneCount} of {journey.length} steps done</span>
        </div>
        <ol className="md-road">
          {journey.map((step, i) => {
            const state = step.done ? 'done' : i === nextIndex ? 'next' : 'todo';
            return (
              <li key={step.label} className={`is-${state}`}>
                <span className="md-road__dot">{step.done ? <Check size={15} strokeWidth={3} /> : i + 1}</span>
                <b>{step.label}</b>
                <small>{step.note}</small>
              </li>
            );
          })}
        </ol>
      </section>

      <div className="md-grid md-grid--six">
        {shortcuts.map(({ icon: Icon, title, text, path, action }) => (
          <button key={title} type="button" className="md-card md-nav" onClick={action || (() => navigate(path))}>
            <Icon size={38} strokeWidth={1.6} />
            <span><h4>{title}</h4><p>{text}</p></span>
            <Arrow />
          </button>
        ))}
      </div>

      <div className="md-grid md-grid--two">
        <section className="md-card md-sec">
          <div className="md-sec__hd">
            <h3><BarChart3 size={20} /> Your career assessment</h3>
            {hasQuizResults && <span className="md-ok">✓ Completed</span>}
          </div>
          {hasQuizResults ? (
            <>
              <div className="md-ass">
                <span className="md-ring md-ring--sm" style={{ '--p': `${topPercent}%` }}><span>{topPercent}%</span></span>
                <div>
                  <h2 className="md-serif">{topField}</h2>
                  <small>Your best match based on your answers</small>
                </div>
              </div>
              <div className="md-fields" role="img" aria-label={fields.map((f) => `${f.name} ${f.percent}%`).join(', ')}>
                {fields.map((f) => (
                  <div key={f.name} className={`md-field${f.name === topField ? ' is-top' : ''}`}>
                    <span>{f.name}</span>
                    <span className="md-bar"><i style={{ width: `${f.percent}%` }} /></span>
                    <b>{f.percent}%</b>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="md-empty">
              <p>Take the career quiz to see how you score across Technology, Engineering, Medical, Business and Arts.</p>
            </div>
          )}
        </section>

        <section className="md-card md-sec">
          <div className="md-sec__hd">
            <h3><Star size={20} /> Scholarships available</h3>
          </div>
          {scholarships === null ? (
            <p className="md-empty">Loading scholarships…</p>
          ) : scholarshipPicks.length ? (
            <ul className="md-list">
              {scholarshipPicks.map((s) => (
                <li key={s.name}>
                  <UniversityLogo name={s.provider || s.name} src={scholarshipLogo(s)} size={42} />
                  <span className="md-list__txt"><b>{s.name}</b><small>{s.provider || s.field || 'Scholarship'}</small></span>
                  {s.min_percentage != null && s.min_percentage !== '' && (
                    <span className="md-chip"><CalendarDays size={13} /> Min {s.min_percentage}%</span>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="md-empty">HEC, PEEF, Ehsaas and university merit scholarships.</p>
          )}
          <div className="md-empty" style={{ marginTop: 14 }}>
            <button type="button" className="md-btn md-btn--sm" onClick={() => navigate('/scholarships')}>Browse more scholarships</button>
          </div>
          <div className="md-foot">
            <span>{topField && fieldScholarships.length ? `Matched to ${topField}` : 'Popular right now'}</span>
            <span>{savedScholarships} saved</span>
          </div>
        </section>
      </div>

      <section className="md-card md-sec">
        <div className="md-sec__hd">
          <h3><Landmark size={20} /> University recommender</h3>
          {universities.length > 0 && <span>{eligibleCount} of {universities.length} eligible</span>}
        </div>
        {universities.length ? (
          <div className="md-unis">
            {universities.slice(0, 4).map((u) => {
              let label = 'Low';
              if (u.chance >= 85) label = 'Very high';
              else if (u.chance >= 65) label = 'High';
              else if (u.chance >= 45) label = 'Medium';
              return (
                <article key={u.name} className="md-uni">
                  <div className="md-uni__top">
                    <UniversityLogo name={u.name} src={u.logo} size={42} />
                    <span className="md-uni__name">
                      <b title={u.name}>{u.name}</b>
                      {u.city && <small><MapPin size={12} /> {u.city}</small>}
                    </span>
                  </div>
                  {u.eligible
                    ? <span className="md-bd md-bd--ok">Eligible</span>
                    : <span className="md-bd md-bd--warn">{u.short ? `${u.short} marks short` : 'Check merit'}</span>}
                  {u.program && <p className="md-uni__prog" title={u.program}>{u.program}</p>}
                  <div className="md-uni__stats">
                    <span><small>Merit</small><b>{u.merit ? `${u.merit}%` : '–'}</b></span>
                    <span><small>Your marks</small><b>{u.marks ? `${u.marks}%` : '–'}</b></span>
                  </div>
                  <div className="md-uni__chance">Chance · {label}<span className="md-bar"><i style={{ width: `${u.chance}%` }} /></span></div>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="md-empty">
            <p>Open the University recommender and enter your Matric and FSc marks. It will show which universities match you, such as NUST, FAST and COMSATS, with their merit and your chance of admission.</p>
            <button type="button" className="md-btn md-btn--sm" onClick={() => navigate('/university-recommender')}>Open University recommender</button>
          </div>
        )}
      </section>
    </div>
  );
}

export default Dashboard;
