import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BarChart3,
  Bookmark,
  Bot,
  CarFront,
  Check,
  Landmark,
  Laptop,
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
import './Dashboard.css';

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
  const savedCount = savedUniversities + savedScholarships;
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

  const hasUniversityResults = Array.isArray(recommender?.result?.universities);

  const journey = [
    { label: 'Career assessment', note: hasQuizResults ? `${topField} came out on top` : 'Answer a short set of questions', done: hasQuizResults, path: '/general-quiz', cta: 'Start assessment' },
    { label: 'Review your results', note: 'See which fields suit you', done: hasQuizResults, path: '/result', cta: 'View results' },
    { label: 'Shortlist universities', note: hasUniversityResults ? 'Review your university matches' : 'Enter your marks to see where you qualify', done: hasUniversityResults, path: '/university-recommender', cta: 'Find universities' },
    { label: 'Save scholarships', note: savedScholarships ? `${savedScholarships} saved` : 'Keep the ones you want', done: savedScholarships > 0, path: '/scholarships', cta: 'Browse scholarships' },
    { label: 'Complete your profile', note: 'Better marks data, better matches', done: profileCompletion === 100, path: '/profile', cta: 'Open profile' },
  ];
  const doneCount = journey.filter((s) => s.done).length;
  const nextIndex = journey.findIndex((s) => !s.done);
  const roadCarIndex = Math.max(0, journey.reduce(
    (furthestDone, step, index) => (step.done ? index : furthestDone),
    -1
  ));

  const profilePct = profileCompletion || 0;
  const today = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date());
  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';

  const shortcuts = [
    { key: 'career-quiz', image: '/card-career-quiz.png', icon: Laptop, title: 'Career quiz', text: hasQuizResults ? 'Retake it any time.' : 'Discover your ideal career path.', path: '/general-quiz' },
    { key: 'results', image: '/card-results.png', icon: PieChart, title: 'My results', text: 'See your full career report.', path: '/result' },
    { key: 'university', image: '/card-university.png', icon: Landmark, title: 'University recommender', text: 'Find universities that match your marks.', path: '/university-recommender' },
    { key: 'scholarships', image: '/card-scholarships.png', icon: Star, title: 'Scholarships', text: 'Explore scholarship opportunities.', path: '/scholarships' },
    { key: 'ai-counsellor', image: '/card-ai-counsellor.png', icon: Bot, title: 'AI counsellor', text: 'Ask anything about your career.', action: () => document.querySelector('.chatbot-toggle')?.click() },
  ];

  return (
    <div className="md">
      <div className="md-grid md-grid--top">
        <section className="md-card md-hero">
          <div className="md-hero__text">
            <span className="md-hero__date">{today}</span>
            <h1 className="md-serif">
              {greeting}, <span className="md-hero__name">{firstName}!</span>
              <span className="md-hero__wave" aria-hidden="true">👋</span>
            </h1>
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
                {i === roadCarIndex && (
                  <span className="md-road__car" aria-hidden="true"><CarFront size={20} strokeWidth={2.2} /></span>
                )}
                <span className="md-road__dot">{step.done ? <Check size={15} strokeWidth={3} /> : i + 1}</span>
                <b>{step.label}</b>
                <small>{step.note}</small>
              </li>
            );
          })}
        </ol>
      </section>

      <div className="md-grid md-grid--five">
        {shortcuts.map(({ key, image, icon: Icon, title, text, path, action }) => (
          <button key={title} type="button" className={`md-card md-nav md-nav--${key}`} onClick={action || (() => navigate(path))}>
            <img className="md-nav__background" src={image} alt="" aria-hidden="true" loading="lazy" />
            <span className="md-nav__shade" aria-hidden="true" />
            <Icon size={38} strokeWidth={1.6} />
            <span className="md-nav__copy"><h4>{title}</h4><p>{text}</p></span>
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
        <button
          type="button"
          className="md-card md-nav md-nav--saved"
          onClick={() => navigate('/saved')}
        >
          <img className="md-nav__background" src="/card-saved.png" alt="" aria-hidden="true" loading="lazy" />
          <span className="md-nav__shade" aria-hidden="true" />
          <Bookmark size={38} strokeWidth={1.6} />
          <span className="md-nav__copy">
            <h4>Saved</h4>
            <p>{savedCount ? `${savedCount} saved items.` : 'Your saved universities and scholarships.'}</p>
          </span>
          <Arrow />
        </button>
      </div>
    </div>
  );
}

export default Dashboard;
