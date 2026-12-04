import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { clearAdminSession, getAdminAccessToken, refreshAdminAccessToken } from '../lib/supabase';
import UniversityLogo from '../components/UniversityLogo';
import './UniversityEdit.css';

const API_URL = (() => {
  if (typeof window !== 'undefined' && ['localhost', '127.0.0.1'].includes(window.location.hostname)) {
    return 'http://localhost:5000';
  }
  const envUrl = (process.env.REACT_APP_API_URL || '').trim().replace(/\/+$/, '');
  return envUrl || 'https://career-counselling-fyp.onrender.com';
})();

const hostOf = (url) => {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return '';
  }
};

/** Admin view of one university: logo, details, official website and its degree programs. */
export default function UniversityEdit() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [university, setUniversity] = useState(null);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setError('');
      try {
        let token = await getAdminAccessToken();
        if (!token) {
          navigate('/admin/login', { replace: true });
          return;
        }
        const request = (t) => fetch(`${API_URL}/api/admin/universities?_t=${Date.now()}`, {
          cache: 'no-store',
          headers: { Authorization: `Bearer ${t}` },
        });
        let response = await request(token);
        if (response.status === 401) {
          token = await refreshAdminAccessToken();
          response = token ? await request(token) : response;
          if (response.status === 401) {
            await clearAdminSession();
            navigate('/admin/login', { replace: true });
            return;
          }
        }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || `Could not load universities (${response.status}).`);
        const found = (body.records || []).find((u) => String(u.id) === String(id));
        if (cancelled) return;
        if (!found) setError('This university was not found. It may have been deleted.');
        setUniversity(found || null);
      } catch (err) {
        if (!cancelled) setError(err.message || 'Could not load this university.');
      }
    }
    load();
    return () => { cancelled = true; };
  }, [id, navigate]);

  const programs = useMemo(() => {
    const list = university?.programs || [];
    const q = query.trim().toLowerCase();
    return q ? list.filter((p) => String(p.degree_name || '').toLowerCase().includes(q)) : list;
  }, [university, query]);

  if (!university && !error) {
    return (
      <div className="uni-profile-page">
        <div className="uni-profile-skeleton" aria-busy="true">Loading university…</div>
      </div>
    );
  }

  if (error && !university) {
    return (
      <div className="uni-profile-page">
        <Link to="/admin" className="uni-profile-back">← Back to Admin Dashboard</Link>
        <div className="uni-profile-error" role="alert">{error}</div>
      </div>
    );
  }

  const website = university.official_website || '';
  const isSearchLink = website.includes('google.com/search');
  const meritValues = (university.programs || [])
    .map((p) => Number(p.eligibility_pct))
    .filter((n) => Number.isFinite(n) && n > 0);
  const lowestMerit = meritValues.length ? Math.min(...meritValues) : null;

  return (
    <div className="uni-profile-page">
      <Link to="/admin" className="uni-profile-back">← Back to Admin Dashboard</Link>

      <header className="uni-profile-hero">
        <UniversityLogo name={university.name} src={university.logo_url} size={88} className="uni-profile-logo" />
        <div className="uni-profile-heading">
          <p className="uni-profile-eyebrow">University profile</p>
          <h1>{university.name}</h1>
          <div className="uni-profile-chips">
            <span className="uni-chip">📍 {university.city || 'City not set'}</span>
            {university.province && <span className="uni-chip">{university.province}</span>}
            {university.sector && (
              <span className={`uni-chip uni-chip--${String(university.sector).toLowerCase()}`}>{university.sector}</span>
            )}
          </div>
        </div>
        {website && (
          <a className="uni-profile-website" href={website} target="_blank" rel="noopener noreferrer">
            {isSearchLink ? 'Find official website ↗' : 'Visit official website ↗'}
            {!isSearchLink && <small>{hostOf(website)}</small>}
          </a>
        )}
      </header>

      <section className="uni-profile-stats" aria-label="Summary">
        <div className="uni-stat">
          <span className="uni-stat-label">Degree programs</span>
          <strong>{university.programs?.length || 0}</strong>
        </div>
        <div className="uni-stat">
          <span className="uni-stat-label">Lowest eligibility</span>
          <strong>{lowestMerit != null ? `${lowestMerit}%` : '—'}</strong>
        </div>
        <div className="uni-stat">
          <span className="uni-stat-label">Sector</span>
          <strong>{university.sector || '—'}</strong>
        </div>
      </section>

      <section className="uni-profile-programs">
        <div className="uni-programs-head">
          <h2>Degree programs</h2>
          {(university.programs?.length || 0) > 6 && (
            <input
              type="search"
              className="uni-programs-search"
              placeholder="Search programs"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search programs"
            />
          )}
        </div>

        {programs.length === 0 ? (
          <p className="uni-programs-empty">
            {query ? 'No program matches your search.' : 'No degree programs recorded for this university yet.'}
          </p>
        ) : (
          <div className="uni-programs-grid">
            {programs.map((program) => (
              <article className="uni-program-card" key={program.id || program.degree_name}>
                <h3>{program.degree_name || 'Unnamed program'}</h3>
                <dl>
                  <div>
                    <dt>Eligibility</dt>
                    <dd>{program.eligibility_pct ? `${program.eligibility_pct}%` : 'Not set'}</dd>
                  </div>
                  <div>
                    <dt>Merit formula</dt>
                    <dd title={program.merit_formula || ''}>{program.merit_formula || 'Not set'}</dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>
        )}
        <p className="uni-programs-note">To edit this university or its programs, use the Edit button on its card in the Universities tab.</p>
      </section>
    </div>
  );
}
