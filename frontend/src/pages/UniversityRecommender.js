import React, { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import supabase from "../lib/supabase";
import { readUserProfile, readUserQuizData } from "../data/userData";
import { isItemBookmarked, toggleItemBookmark } from "../data/bookmarkData";
import { formatApplyUrl } from "./ScholarshipFinder";

// Known official homepages for Pakistani universities to prevent 404 / Document not found errors
const KNOWN_UNIVERSITY_DOMAINS = {
  "aga khan university": "https://www.aku.edu",
  "air university": "https://www.au.edu.pk",
  "fast": "https://nu.edu.pk",
  "nuces": "https://nu.edu.pk",
  "national university of computer": "https://nu.edu.pk",
  "nust": "https://nust.edu.pk",
  "national university of sciences and technology": "https://nust.edu.pk",
  "lums": "https://lums.edu.pk",
  "lahore university of management sciences": "https://lums.edu.pk",
  "comsats": "https://www.comsats.edu.pk",
  "quaid-i-azam": "https://qau.edu.pk",
  "quaid-e-azam": "https://qau.edu.pk",
  "punjab university": "https://pu.edu.pk",
  "university of the punjab": "https://pu.edu.pk",
  "uet lahore": "https://uet.edu.pk",
  "university of engineering and technology, lahore": "https://uet.edu.pk",
  "giki": "https://giki.edu.pk",
  "ghulam ishaq khan": "https://giki.edu.pk",
  "pieas": "https://www.pieas.edu.pk",
  "bahria university": "https://bahria.edu.pk",
  "iba karachi": "https://www.iba.edu.pk",
  "institute of business administration": "https://www.iba.edu.pk",
  "abbottabad university": "https://aust.edu.pk",
  "abdul wali khan": "https://awkum.edu.pk",
  "bahauddin zakariya": "https://www.bzu.edu.pk",
  "buitems": "https://www.buitms.edu.pk",
  "beaconhouse national": "https://www.bnu.edu.pk",
  "allama iqbal open": "https://www.aiou.edu.pk",
  "government college university": "https://www.gcu.edu.pk",
  "gcu": "https://www.gcu.edu.pk",
  "university of karachi": "https://uok.edu.pk",
  "ned university": "https://www.neduet.edu.pk",
  "dow university": "https://duhs.edu.pk",
  "king edward": "https://kemu.edu.pk",
  "riphah": "https://riphah.edu.pk",
  "university of management and technology": "https://www.umt.edu.pk",
  "umt": "https://www.umt.edu.pk",
  "university of central punjab": "https://ucp.edu.pk",
  "ucp": "https://ucp.edu.pk",
  "university of lahore": "https://uol.edu.pk",
  "uol": "https://uol.edu.pk",
  "superior university": "https://superior.edu.pk",
  "fatima jinnah women": "https://fjwu.edu.pk",
  "lahore college for women": "https://www.lcwu.edu.pk",
  "national university of modern languages": "https://numl.edu.pk",
  "numl": "https://numl.edu.pk",
  "institute of space technology": "https://www.ist.edu.pk",
  "sukkur iba": "https://www.iba-suk.edu.pk",
  "mehran university": "https://www.muet.edu.pk",
  "university of peshawar": "https://uop.edu.pk",
  "islamia college peshawar": "https://icp.edu.pk",
  "hazara university": "https://hu.edu.pk",
  "kohat university": "https://kust.edu.pk",
  "university of malakand": "https://uom.edu.pk",
  "university of swat": "https://uswat.edu.pk",
  "karakoram international": "https://kiu.edu.pk",
  "mirpur university": "https://must.edu.pk",
  "university of azad jammu and kashmir": "https://ajku.edu.pk",
  "information technology university": "https://itu.edu.pk",
  "itu": "https://itu.edu.pk",
  "habib university": "https://habib.edu.pk",
  "national textile university": "https://ntu.edu.pk",
  "ziauddin university": "https://zu.edu.pk",
  "liaquat university": "https://lumhs.edu.pk",
  "khyber medical": "https://kmu.edu.pk",
  "al-hamd islamic university": "https://aiu.edu.pk",
  "ali institute of education": "https://aie.edu.pk",
  "bacha khan university": "https://bkuc.edu.pk",
  "balochistan university": "https://uob.edu.pk",
};

export function formatUniversityLinks(rawUrl, uniName = "", programName = "") {
  const cleanUni = String(uniName || "").trim();
  const cleanProg = String(programName || "").trim();
  const lowerUni = cleanUni.toLowerCase();

  // 1. Check verified university official website dictionary
  let knownOfficialSite = null;
  for (const [key, domain] of Object.entries(KNOWN_UNIVERSITY_DOMAINS)) {
    if (lowerUni.includes(key)) {
      knownOfficialSite = domain;
      break;
    }
  }

  const isAggregatorOrBroken = (u) => {
    if (!u || typeof u !== "string") return true;
    const l = u.toLowerCase();
    return (
      l.includes(".pdf") ||
      l.includes("result.pk") ||
      l.includes("jobz.pk") ||
      l.includes("ilmkidunya.com") ||
      l.includes("eduvision.edu.pk") ||
      l.includes("moawin.pk") ||
      l.includes("pmdc.org.pk") ||
      l.includes("facebook.com") ||
      l.includes("merit-lists") ||
      l.includes("merit-list") ||
      l.includes("admission-guide") ||
      l.includes("admission_details")
    );
  };

  const getDomainRoot = (u) => {
    try {
      const parsed = new URL(u.startsWith("http") ? u : `https://${u}`);
      if (isAggregatorOrBroken(parsed.hostname)) return null;
      // Strip obsolete/broken subpaths to prevent 404 Apache 'document not found' errors
      return `${parsed.protocol}//${parsed.hostname}`;
    } catch {
      return null;
    }
  };

  let websiteUrl = "";
  if (knownOfficialSite) {
    websiteUrl = knownOfficialSite;
  } else if (rawUrl && !isAggregatorOrBroken(rawUrl)) {
    const root = getDomainRoot(rawUrl);
    if (root) {
      websiteUrl = root;
    }
  }

  // Fallback to Google Search for Official Website if unknown or aggregator
  if (!websiteUrl) {
    websiteUrl = `https://www.google.com/search?q=${encodeURIComponent(
      (cleanUni || "University") + " Pakistan official website"
    )}`;
  }

  // Direct admission application portal search query
  const applyQuery = cleanProg
    ? `${cleanUni} ${cleanProg} admissions apply online Pakistan`
    : `${cleanUni} admissions apply online Pakistan`;
  const applyUrl = `https://www.google.com/search?q=${encodeURIComponent(applyQuery)}`;

  return { websiteUrl, applyUrl };
}

const API_URL = (() => {
  const envUrl = (process.env.REACT_APP_API_URL || '').trim().replace(/\/+$/, '');
  if (!envUrl || envUrl.includes('example.com') || envUrl.includes('localhost') || envUrl.includes('127.0.0.1')) {
    if (typeof window !== 'undefined' && window.location && window.location.hostname && !window.location.hostname.includes('localhost') && !window.location.hostname.includes('127.0.0.1')) {
      return 'https://career-counselling-fyp.onrender.com';
    }
  }
  return envUrl || (typeof window !== 'undefined' && window.location && !window.location.hostname.includes('localhost') ? 'https://career-counselling-fyp.onrender.com' : 'http://127.0.0.1:5000');
})();

// ─── Google Font ───────────────────────────────────────────────────
const fontLink = document.createElement("link");
fontLink.href =
  "https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600;700&family=DM+Sans:wght@400;500;600&display=swap";
fontLink.rel = "stylesheet";
document.head.appendChild(fontLink);

// ─── CSS Variables & Global Styles ────────────────────────────────
const globalStyle = document.createElement("style");
globalStyle.textContent = `
  :root {
    --bg:         #F7EFE7;
    --bg-card:    #FDF9F5;
    --bg-right:   #FFFFFF;
    --accent:     #C17B3F;
    --accent-dk:  #9E5F28;
    --accent-lt:  #F2E0CC;
    --text:       #2C2016;
    --text-muted: #7A6555;
    --border:     #E0D0BF;
    --success:    #2D7A4F;
    --danger:     #C0392B;
    --shadow:     0 4px 20px rgba(100,60,20,0.10);
    --radius:     14px;
    --font-head:  'Playfair Display', Georgia, serif;
    --font-body:  'DM Sans', sans-serif;
  }

  html.dark-mode {
    --bg:         #171412;
    --bg-card:    #231b17;
    --bg-right:   #1d1612;
    --accent:     #d48b4e;
    --accent-dk:  #e09f67;
    --accent-lt:  #38291f;
    --text:       #f7efe7;
    --text-muted: #cbb9a8;
    --border:     #3d2f26;
    --success:    #34a869;
    --danger:     #e05244;
    --shadow:     0 4px 24px rgba(0,0,0,0.45);
  }

  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    background: var(--bg);
    font-family: var(--font-body);
    color: var(--text);
  }

  /* scrollbar */
  ::-webkit-scrollbar { width: 6px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: var(--border); border-radius: 99px; }

  /* radio groups */
  .radio-pill { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
  .radio-pill input[type="radio"] { display: none; }
  .radio-pill label {
    padding: 6px 16px;
    border: 1.5px solid var(--border);
    border-radius: 99px;
    font-size: 13px;
    font-family: var(--font-body);
    color: var(--text-muted);
    cursor: pointer;
    transition: all .18s ease;
    background: var(--bg-card);
    user-select: none;
  }
  .radio-pill input[type="radio"]:checked + label {
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
    font-weight: 600;
    box-shadow: 0 2px 8px rgba(193,123,63,.30);
  }
  .radio-pill label:hover { border-color: var(--accent); color: var(--accent); }

  /* number input */
  .mark-input {
    width: 100%;
    padding: 11px 14px;
    border: 1.5px solid var(--border);
    border-radius: 10px;
    background: var(--bg-card);
    font-family: var(--font-body);
    font-size: 14px;
    color: var(--text);
    outline: none;
    transition: border-color .18s;
  }
  .mark-input:focus { border-color: var(--accent); }
  .mark-input::placeholder { color: #bba898; }

  /* section title */
  .section-title {
    font-family: var(--font-head);
    font-size: 17px;
    color: var(--accent-dk);
    margin: 28px 0 14px;
    padding-bottom: 8px;
    border-bottom: 1.5px solid var(--border);
  }

  /* field group */
  .field-group { margin-bottom: 18px; }
  .field-label {
    display: block;
    font-size: 13px;
    font-weight: 600;
    color: var(--text);
    margin-bottom: 4px;
    letter-spacing: .02em;
  }
  .field-desc { font-size: 11.5px; color: var(--text-muted); margin-bottom: 6px; }

  /* step badge */
  .step-badge {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 22px; height: 22px;
    border-radius: 50%;
    background: var(--accent-lt);
    color: var(--accent-dk);
    font-size: 11px;
    font-weight: 700;
    margin-right: 8px;
    flex-shrink: 0;
  }

  /* button group */
  .button-group {
    display: flex;
    gap: 10px;
    margin-top: 8px;
  }

  /* submit button */
  .submit-btn {
    flex: 1;
    padding: 14px;
    background: var(--accent);
    color: #fff;
    border: none;
    border-radius: 12px;
    font-family: var(--font-body);
    font-size: 15px;
    font-weight: 600;
    cursor: pointer;
    letter-spacing: .03em;
    transition: background .18s, transform .12s, box-shadow .18s;
    box-shadow: 0 4px 14px rgba(193,123,63,.30);
  }
  .submit-btn:hover { background: var(--accent-dk); transform: translateY(-1px); box-shadow: 0 6px 18px rgba(193,123,63,.35); }
  .submit-btn:active { transform: translateY(0); }
  .submit-btn:disabled { opacity: .65; cursor: not-allowed; transform: none; }

  /* clear button */
  .clear-btn {
    flex: 1;
    padding: 14px;
    background: transparent;
    border: 1.5px solid var(--border);
    border-radius: 12px;
    font-family: var(--font-body);
    font-size: 15px;
    font-weight: 600;
    color: var(--text);
    cursor: pointer;
    transition: all .18s;
  }
  .clear-btn:hover { border-color: var(--accent); color: var(--accent); background: var(--accent-lt); }
  .clear-btn:active { transform: scale(0.98); }
  .clear-btn:disabled { opacity: .65; cursor: not-allowed; }

  /* error */
  .error-box {
    margin-top: 12px;
    padding: 10px 14px;
    background: #fdecea;
    border: 1px solid #f5c6c2;
    border-radius: 10px;
    color: var(--danger);
    font-size: 13px;
    font-weight: 500;
  }

  /* university card */
  .uni-card {
    background: var(--bg-card);
    border: 1.5px solid var(--border);
    border-radius: var(--radius);
    padding: 20px;
    margin-top: 14px;
    box-shadow: var(--shadow);
    transition: box-shadow .15s, border-color .15s;
    position: relative;
    min-height: auto;
    height: auto;
    overflow: visible;
    display: flex;
    flex-direction: column;
  }
  .uni-card:hover { border-color: var(--accent); box-shadow: 0 6px 20px rgba(100,60,20,.10); }
  .uni-card .uni-links { margin-top: auto; }
  .uni-card h4 { font-family: var(--font-head); font-size: 16px; color: var(--accent-dk); margin-bottom: 10px; margin-right: 45px; }
  
  .rank-badge {
    position: absolute;
    top: 14px;
    right: 14px;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: linear-gradient(135deg, var(--accent-lt), var(--accent));
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
    color: var(--accent-dk);
    font-size: 14px;
    box-shadow: 0 2px 8px rgba(193,123,63,.20);
  }

  .uni-meta { display: flex; flex-wrap: wrap; gap: 10px; margin: 8px 0; }
  .uni-tag {
    padding: 3px 12px;
    border-radius: 99px;
    font-size: 12px;
    font-weight: 500;
    background: var(--accent-lt);
    color: var(--accent-dk);
  }
  .eligible-badge {
    display: inline-block;
    padding: 4px 14px;
    border-radius: 99px;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: .04em;
  }
  .eligible-badge.yes { background: #d4edda; color: var(--success); }
  .eligible-badge.no  { background: #fdecea; color: var(--danger); }
  .eligible-badge.unknown { background: var(--accent-lt); color: var(--accent-dk); }
  .marks-row {
    display: flex; gap: 16px; flex-wrap: wrap;
    margin: 8px 0;
    font-size: 13px;
    color: var(--text-muted);
  }
  .marks-row strong { color: var(--text); }

  .merit-meter {
    height: 6px;
    background: var(--border);
    border-radius: 99px;
    overflow: hidden;
    margin-top: 8px;
  }
  .merit-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--success), var(--accent));
    border-radius: 99px;
    transition: width 0.6s ease;
  }
  .merit-label {
    font-size: 12px;
    color: var(--text-muted);
    margin-top: 4px;
  }

  .uni-links { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 10px; }
  .uni-link {
    font-size: 13px; font-weight: 600;
    padding: 6px 14px;
    border-radius: 8px;
    text-decoration: none;
    transition: opacity .15s;
  }
  .uni-link:hover { opacity: .8; }
  .uni-link.primary { background: var(--accent-lt); color: var(--accent-dk); }
  .uni-link.secondary { background: #e8f5ee; color: var(--success); }
  .guidance-list {
    margin-top: 10px;
    padding-left: 18px;
    font-size: 13px;
    color: var(--text-muted);
    line-height: 1.7;
  }
  .guidance-list li::marker { color: var(--accent); }

  /* summary stats */
  /* summary stats */
  .summary-stats {
    background: linear-gradient(135deg, var(--accent-lt) 0%, #f9f1e8 100%);
    border: 1.5px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    margin-bottom: 16px;
    display: flex;
    justify-content: space-around;
    text-align: center;
  }
  .summary-stat-item {
    flex: 1;
  }
  .summary-stat-label {
    font-size: 11px;
    color: var(--accent-dk);
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: .05em;
    margin-bottom: 6px;
  }
  .summary-stat-value {
    font-size: 18px;
    font-weight: 700;
    color: var(--accent-dk);
  }
  .summary-stat-divider {
    border-left: 1.5px solid var(--border);
  }

  /* career header */
  .career-header {
    background: linear-gradient(135deg, var(--accent-lt) 0%, #f9f1e8 100%);
    border: 1.5px solid var(--border);
    border-radius: var(--radius);
    padding: 20px;
    margin-bottom: 16px;
  }
  .career-header h3 {
    font-family: var(--font-head);
    font-size: 22px;
    color: var(--accent-dk);
  }
  .reasons-list { margin-top: 10px; padding-left: 18px; font-size: 13.5px; line-height: 1.75; color: var(--text-muted); }
  .reasons-list li::marker { color: var(--accent); }

  /* empty state */
  .empty-state {
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    height: 60%; text-align: center; color: var(--text-muted); gap: 12px;
  }
  .empty-icon { font-size: 48px; opacity: .5; }

  /* loading dots */
  .loader { display: flex; gap: 8px; justify-content: center; margin: 40px 0; }
  .loader span {
    width: 10px; height: 10px; border-radius: 50%;
    background: var(--accent);
    animation: bounce 1.2s infinite ease-in-out;
  }
  .loader span:nth-child(2) { animation-delay: .2s; }
  .loader span:nth-child(3) { animation-delay: .4s; }
  @keyframes bounce { 0%,80%,100%{transform:scale(.6);opacity:.5} 40%{transform:scale(1);opacity:1} }

  /* divider */
  .divider { border: none; border-top: 1.5px solid var(--border); margin: 20px 0; }

  /* progress bar */
  .progress-wrap { height: 4px; background: var(--border); border-radius: 99px; margin-top: 24px; }
  .progress-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--accent-lt), var(--accent));
    border-radius: 99px;
    transition: width .3s ease;
  }

  /* tabs pill */
  .recommender-tabs {
    display: flex;
    gap: 8px;
    margin: 14px 0 16px;
    background: rgba(0,0,0,0.04);
    padding: 4px;
    border-radius: 10px;
  }
  .recommender-tab-btn {
    flex: 1;
    padding: 8px 12px;
    border: none;
    border-radius: 7px;
    background: transparent;
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text-muted);
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .recommender-tab-btn.active {
    background: var(--bg-card);
    color: var(--accent-dk);
    box-shadow: 0 2px 6px rgba(0,0,0,0.06);
  }
`;
document.head.appendChild(globalStyle);

// ─── Helper: count filled fields ──────────────────────────────────
function countFilled(formData) {
  return Object.values(formData).filter(val => val !== "" && val !== null && val !== undefined).length;
}

// ─── Radio Pill Group Component ───────────────────────────────────
function RadioPills({ name, options, onChange, value }) {
  return (
    <div className="radio-pill">
      {options.map(({ val, label }) => (
        <React.Fragment key={val}>
          <input
            type="radio"
            id={`${name}-${val}`}
            name={name}
            value={val}
            onChange={onChange}
            checked={value === val}
          />
          <label htmlFor={`${name}-${val}`}>{label}</label>
        </React.Fragment>
      ))}
    </div>
  );
}

// ─── Scholarship Card Component ───────────────────────────────────
function ScholarshipCard({ scholarship, index, yourMerit, isSaved, onToggleBookmark }) {
  const hasMerit = scholarship.min_percentage !== null && scholarship.min_percentage !== undefined && String(scholarship.min_percentage).trim() !== "";
  const numericMerit = Number(yourMerit) || 0;
  const reqMerit = Number(scholarship.min_percentage) || 0;
  const isEligible = !hasMerit || numericMerit >= reqMerit;

  return (
    <div className="uni-card" style={{ minHeight: "auto", height: "auto" }}>
      <div className="rank-badge">#{index + 1}</div>

      <h4 style={{ fontSize: "16px", fontWeight: 700, color: "var(--accent-dk)", margin: "0 40px 4px 0", lineHeight: 1.3 }}>
        {scholarship.name}
      </h4>

      {scholarship.provider && (
        <p style={{ fontSize: "12.5px", fontWeight: 600, color: "var(--text-muted)", marginBottom: "8px" }}>
          🏛️ {scholarship.provider}
        </p>
      )}

      <div className="uni-meta" style={{ margin: "6px 0 10px" }}>
        {scholarship.field && <span className="uni-tag">{scholarship.field}</span>}
        {scholarship.basis && (
          <span className="uni-tag" style={{ background: "rgba(193, 123, 63, 0.12)" }}>
            {scholarship.basis}
          </span>
        )}
        {scholarship.provinces && (
          <span className="uni-tag" style={{ background: "rgba(45, 122, 79, 0.10)", color: "var(--success)" }}>
            📍 {scholarship.provinces}
          </span>
        )}
        <span className={`eligible-badge ${isEligible ? "yes" : "unknown"}`}>
          {hasMerit ? (isEligible ? "✓ Eligible" : "✗ Below Cutoff") : "✓ Open / Need-Based"}
        </span>
      </div>

      <div className="marks-row" style={{ background: "rgba(0,0,0,0.025)", padding: "7px 12px", borderRadius: "8px", margin: "6px 0 10px" }}>
        <span>
          <strong>Your Percentage:</strong> {yourMerit}%
        </span>
        {hasMerit ? (
          <>
            <span>•</span>
            <span>
              <strong>Required Cutoff:</strong> {scholarship.min_percentage}%
            </span>
          </>
        ) : (
          <>
            <span>•</span>
            <span style={{ color: "var(--success)", fontWeight: 500 }}>
              ✓ No minimum cutoff required
            </span>
          </>
        )}
      </div>

      {hasMerit && (
        <div style={{ marginBottom: "10px" }}>
          <div className="merit-meter">
            <div
              className="merit-fill"
              style={{
                width: `${Math.min(100, Math.max(15, (numericMerit / Math.max(reqMerit, 1)) * 100))}%`,
                background: isEligible ? "var(--success)" : "var(--danger)"
              }}
            />
          </div>
          <p className="merit-label">
            {isEligible
              ? `✓ Your score (${yourMerit}%) satisfies the ${scholarship.min_percentage}% requirement`
              : `Requires ${Math.round(reqMerit - numericMerit)}% more to meet the requirement`}
          </p>
        </div>
      )}

      {scholarship.why && (
        <p style={{ fontSize: "12.5px", color: "var(--accent-dk)", margin: "6px 0" }}>
          <strong>Why it suits you ({scholarship.match_score}% fit):</strong> {scholarship.why}
        </p>
      )}
      {scholarship.coverage ? (
        <div style={{ fontSize: "12.5px", color: "var(--text)", background: "rgba(193, 123, 63, 0.08)", padding: "8px 12px", borderRadius: "8px", margin: "8px 0" }}>
          <strong style={{ color: "var(--accent-dk)" }}>💰 Award &amp; Coverage:</strong>{" "}
          <span>{scholarship.coverage}</span>
        </div>
      ) : (
        <div style={{ fontSize: "12.5px", color: "var(--text-muted)", background: "rgba(0,0,0,0.02)", padding: "8px 12px", borderRadius: "8px", margin: "8px 0" }}>
          <strong style={{ color: "var(--text)" }}>💰 Award:</strong> Full / partial tuition fee coverage &amp; academic grant support
        </div>
      )}

      {scholarship.eligibility_raw ? (
        <p style={{ fontSize: "12px", color: "var(--text-muted)", marginTop: "6px", lineHeight: 1.5 }}>
          <strong style={{ color: "var(--text)" }}>📋 Eligibility:</strong> {scholarship.eligibility_raw}
        </p>
      ) : (
        <p style={{ fontSize: "12px", color: "var(--text-muted)", marginTop: "6px", lineHeight: 1.5 }}>
          <strong style={{ color: "var(--text)" }}>📋 Eligibility:</strong> Open to Pakistani students fulfilling designated academic and institution criteria.
        </p>
      )}

      <div className="uni-links" style={{ marginTop: "14px", paddingTop: "10px", borderTop: "1px solid var(--border)" }}>
        {scholarship.link ? (
          <a href={formatApplyUrl(scholarship.link || scholarship.source_url, scholarship.name)} target="_blank" rel="noopener noreferrer" className="uni-link primary">
            Apply Now →
          </a>
        ) : (
          <span className="uni-link primary" style={{ opacity: 0.7 }}>
            Details Available on Portal
          </span>
        )}
        <button
          type="button"
          onClick={() => onToggleBookmark && onToggleBookmark(scholarship)}
          className="uni-link"
          style={{
            border: isSaved ? "1.5px solid var(--accent)" : "1.5px solid var(--border)",
            background: isSaved ? "var(--accent-lt)" : "var(--bg-card)",
            color: isSaved ? "var(--accent-dk)" : "var(--text)",
            fontWeight: 600,
            cursor: "pointer",
            display: "inline-flex",
            alignItems: "center",
            gap: "5px"
          }}
          title={isSaved ? "Remove from saved opportunities in profile" : "Save scholarship to profile"}
        >
          <span>{isSaved ? "★" : "☆"}</span>
          <span>{isSaved ? "Saved" : "Save"}</span>
        </button>
      </div>
    </div>
  );
}


const SKILL_FIELDS = [
  "Analytical Thinking",
  "Problem-Solving",
  "Technical & Digital Skills",
  "Research & Investigation",
  "Communication & Presentation",
  "Decision-Making & Critical Thinking",
  "Creativity & Design",
  "Leadership & Organization",
  "Medical & Healthcare Interest",
];

const INITIAL_SKILL_STATE = Object.fromEntries(SKILL_FIELDS.map(skill => [skill, ""]));
const EMPTY_FORM_STATE = { ...INITIAL_SKILL_STATE, Matric: "", Inter: "", Background: "", City: "" };

const getFormStorageKey = (uid) => `universityRecommenderForm:${uid || "guest"}`;
const getResultStorageKey = (uid) => `universityRecommenderResult:${uid || "guest"}`;

const readSavedJson = (key) => {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
};

const INTEREST_OPTS = [
  { val: "1", label: "1" },
  { val: "2", label: "2" },
  { val: "3", label: "3" },
  { val: "4", label: "4" },
  { val: "5", label: "5" },
];

const BG_OPTS = ["ICS", "Pre-Medical", "Pre-Engineering", "Commerce", "Arts"].map(v => ({ val: v, label: v }));
const CITY_OPTS = [
  { val: "All", label: "All Cities (Nationwide)" },
  { val: "Sukkur", label: "Sukkur" },
  { val: "Islamabad", label: "Islamabad" },
  { val: "Lahore", label: "Lahore" },
  { val: "Karachi", label: "Karachi" },
  { val: "Rawalpindi", label: "Rawalpindi" },
  { val: "Peshawar", label: "Peshawar" },
  { val: "Faisalabad", label: "Faisalabad" },
  { val: "Multan", label: "Multan" },
  { val: "Quetta", label: "Quetta" },
];

// ─── Main App ─────────────────────────────────────────────────────
function UniversityRecommender() {
  const { currentUser } = useAuth();
  const navigate = useNavigate();
  const [formData, setFormData] = useState(() => {
    const saved = readSavedJson(getFormStorageKey(currentUser?.id));
    return saved ? { ...EMPTY_FORM_STATE, ...saved } : { ...EMPTY_FORM_STATE };
  });

  const [result, setResult] = useState(() => readSavedJson(getResultStorageKey(currentUser?.id)));
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [activeTab, setActiveTab] = useState("all");
  const [bookmarkTick, setBookmarkTick] = useState(0);
  const resultRef = useRef(null);

  const handleToggleUniBookmark = (uni) => {
    toggleItemBookmark(currentUser?.id, "universities", uni);
    setBookmarkTick((t) => t + 1);
  };

  const handleToggleScholarshipBookmark = (scholarship) => {
    toggleItemBookmark(currentUser?.id, "scholarships", scholarship);
    setBookmarkTick((t) => t + 1);
  };

  const isUniSaved = (uni) => isItemBookmarked(currentUser?.id, "universities", uni);
  const isScholarshipSaved = (scholarship) => isItemBookmarked(currentUser?.id, "scholarships", scholarship);

  useEffect(() => {
    let cancelled = false;

    async function loadSavedProfile() {
      const localProfile = readUserProfile(currentUser?.id);
      const _quizData = readUserQuizData(currentUser?.id) || {};
      const modelAnswers = _quizData.modelAnswers || {};

      let remoteData = null;
      if (currentUser?.id) {
        try {
          const { data } = await supabase
            .from("profiles")
            .select("marks, intermediate_marks, intermediate_group, city, interests")
            .eq("id", currentUser.id)
            .maybeSingle();
          remoteData = data;
        } catch {
          // ignore offline sync
        }
      }

      if (cancelled) return;

      const savedProfile = {
        ...(remoteData || {}),
        ...(localProfile || {}),
        intermediate_marks: localProfile?.intermediateMarks ?? remoteData?.intermediate_marks,
        intermediate_group: localProfile?.intermediateGroup ?? remoteData?.intermediate_group,
      };

      const calcMatric = savedProfile.marks !== null && savedProfile.marks !== undefined && String(savedProfile.marks).trim() !== ''
        ? String(savedProfile.marks)
        : (modelAnswers.Marks ? String(modelAnswers.Marks) : '');

      const calcInter = savedProfile.intermediate_marks || savedProfile.intermediateMarks || '';
      const calcBackground = savedProfile.intermediate_group || savedProfile.intermediateGroup || modelAnswers.Background || '';
      const calcCity = (savedProfile.city && ["Lahore", "Islamabad"].includes(savedProfile.city)) ? savedProfile.city : (savedProfile.city || '');

      const savedForm = readSavedJson(getFormStorageKey(currentUser?.id));
      const savedResult = readSavedJson(getResultStorageKey(currentUser?.id));
      if (savedResult) {
        setResult(savedResult);
      }

      setFormData((prev) => {
        const base = savedForm ? { ...EMPTY_FORM_STATE, ...savedForm } : prev;
        return {
          ...base,
          Matric: base.Matric || calcMatric,
          Inter: base.Inter || calcInter,
          Background: base.Background || calcBackground,
          City: base.City || calcCity,
        };
      });

      setProfileLoaded(true);
    }

    loadSavedProfile();
    return () => { cancelled = true; };
  }, [currentUser]);

  const totalFields = Object.keys(formData).length;
  const progress = Math.round((countFilled(formData) / totalFields) * 100);

  const handleChange = (e) => {
    const { name, value, type } = e.target;
    const nextValue = type === 'number' && value !== '' && Number(value) < 0 ? '0' : value;
    setFormData((prev) => {
      const next = { ...prev, [name]: nextValue };
      try {
        localStorage.setItem(getFormStorageKey(currentUser?.id), JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
  };

  const allSkillsSelected = SKILL_FIELDS.every(skill => Boolean(formData[skill]));

  const validateForm = () => {
    const { Matric, Inter, Background, City } = formData;

    // Check all 9 skill ratings are chosen
    if (!allSkillsSelected) {
      return "Please select your rating (1 to 5) for all nine skill areas before submitting.";
    }

    // Check academic and location fields are filled
    if (!Matric || !Inter || !Background || !City) {
      return "Please fill all academic marks, background, and city fields before submitting.";
    }

    // Validate Matric and Inter are numbers and in valid range
    const matricNum = parseFloat(Matric);
    const interNum = parseFloat(Inter);

    if (isNaN(matricNum) || isNaN(interNum)) {
      return "Marks must be valid numbers.";
    }

    if (matricNum < 0 || matricNum > 100 || interNum < 0 || interNum > 100) {
      return "Marks must be between 0 and 100.";
    }

    return "";
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      setResult(null);
      return;
    }

    setError("");
    setLoading(true);

    const avgMarks = (parseFloat(formData.Matric) + parseFloat(formData.Inter)) / 2;
    const skillPayload = Object.fromEntries(
      SKILL_FIELDS.map(skill => [skill, parseInt(formData[skill], 10)])
    );
    const finalData = {
      ...skillPayload,
      Marks: avgMarks,
      Background: formData.Background,
      City: formData.City,
      quizScores: readUserQuizData(currentUser?.id)?.scores || {},
      userId: currentUser?.id || null,
      userName: currentUser?.name || currentUser?.full_name || currentUser?.displayName || (currentUser?.email ? currentUser.email.split('@')[0] : 'Visitor'),
      userEmail: currentUser?.email || null,
    };

    try {
      const response = await fetch(`${API_URL}/predict`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(finalData)
      });
      const data = await response.json();
      if (data.error) {
        setError(data.error);
        setResult(null);
        setLoading(false);
        return;
      }
      setResult(data);
      try {
        localStorage.setItem(getFormStorageKey(currentUser?.id), JSON.stringify(formData));
        localStorage.setItem(getResultStorageKey(currentUser?.id), JSON.stringify(data));
      } catch {
        // ignore storage quota errors
      }
    } catch (err) {
      setError("Server not responding. Please make sure the backend is running.");
      setResult(null);
    }

    setLoading(false);
  };

  const handleClearForm = () => {
    setFormData({ ...EMPTY_FORM_STATE });
    setResult(null);
    setError("");
    try {
      localStorage.removeItem(getFormStorageKey(currentUser?.id));
      localStorage.removeItem(getResultStorageKey(currentUser?.id));
    } catch {
      // ignore storage errors
    }
  };

  return (
    <div style={{
      display: "flex",
      height: "calc(100vh - 80px)",
      fontFamily: "var(--font-body)",
      background: "var(--bg)",
      overflow: "hidden"
    }}>
      {/* ── LEFT PANEL ── */}
      <div style={{
        width: "48%",
        height: "100%",
        padding: "24px 28px 36px 28px",
        background: "var(--bg)",
        overflowY: "auto",
        borderRight: "1.5px solid var(--border)"
      }}>
        {/* Navigation Toolbar */}
        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginBottom: "18px" }}>
          <button type="button" onClick={() => navigate('/result')} style={{ padding: "7px 13px", border: "1px solid var(--border)", borderRadius: "8px", background: "var(--bg-card)", color: "var(--text)", fontSize: "13px", fontWeight: 600, cursor: "pointer" }}>
            ← Back to results
          </button>
          <button type="button" onClick={() => navigate('/scholarships')} style={{ padding: "7px 13px", border: "1px solid var(--border)", borderRadius: "8px", background: "var(--bg-card)", color: "var(--text)", fontSize: "13px", fontWeight: 600, cursor: "pointer" }}>
            Scholarship Finder
          </button>
          <button type="button" onClick={() => navigate('/profile')} style={{ padding: "7px 13px", border: "1px solid var(--border)", borderRadius: "8px", background: "var(--bg-card)", color: "var(--text)", fontSize: "13px", fontWeight: 600, cursor: "pointer" }}>
            Saved in Profile
          </button>
          <button type="button" onClick={() => navigate('/dashboard')} style={{ padding: "7px 13px", border: "1px solid var(--border)", borderRadius: "8px", background: "var(--bg-card)", color: "var(--text)", fontSize: "13px", fontWeight: 600, cursor: "pointer" }}>
            Dashboard
          </button>
        </div>

        {/* Header */}
        <div style={{ marginBottom: "4px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "6px" }}>
            <span style={{ fontSize: "28px" }}>🎓</span>
            <h1 style={{ fontFamily: "var(--font-head)", fontSize: "24px", color: "var(--accent-dk)", lineHeight: 1.2 }}>
              Career Counseling<br />
              <span style={{ fontSize: "14px", fontFamily: "var(--font-body)", fontWeight: 400, color: "var(--text-muted)" }}>
                Pakistan University Recommender
              </span>
            </h1>
          </div>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', background: 'rgba(45, 122, 79, 0.12)', border: '1px solid #2d7a4f', borderRadius: '6px', padding: '4px 10px', fontSize: '12px', color: '#2d7a4f', fontWeight: 600, marginTop: '4px', marginBottom: '8px' }}>
            ✓ Academic information loaded from your profile
          </div>
          <p style={{ fontSize: "13px", color: "var(--text-muted)", lineHeight: 1.6 }}>
            Answer the questions below based on your interests and academic performance to receive personalised university recommendations.
          </p>
        </div>

        {/* Progress Bar */}
        <div style={{ margin: "18px 0 4px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11px", color: "var(--text-muted)", marginBottom: "6px" }}>
            <span>Form Progress</span><span>{progress}%</span>
          </div>
          <div className="progress-wrap">
            <div className="progress-fill" style={{ width: `${progress}%` }} />
          </div>
        </div>

        <form onSubmit={handleSubmit}>

          {/* ── Skill Section ── */}
          <p className="section-title">
            <span className="step-badge">1</span> Skill Assessment
          </p>

          {SKILL_FIELDS.map((skill) => (
            <div className="field-group" key={skill}>
              <span className="field-label">{skill}</span>
              <p className="field-desc" style={{ margin: "2px 0 6px", fontSize: "12px", color: "var(--text-muted)" }}>
                Scale 1 to 5 (1 = beginner / low skill, 5 = expert / high skill)
              </p>
              <RadioPills
                name={skill}
                options={INTEREST_OPTS}
                onChange={handleChange}
                value={formData[skill]}
              />
            </div>
          ))}

          <hr className="divider" />

          {/* ── Academic Section ── */}
          <p className="section-title">
            <span className="step-badge">2</span> Academic Information
          </p>

          <div style={{ display: "flex", gap: "14px" }}>
            <div className="field-group" style={{ flex: 1 }}>
              <span className="field-label">Matric Percentage</span>
              <p className="field-desc">Your Matric result (e.g., 85)</p>
              <input
                type="number" name="Matric" min="0" max="100"
                placeholder="0 – 100" onChange={handleChange}
                value={formData.Matric}
                className="mark-input"
              />
            </div>
            <div className="field-group" style={{ flex: 1 }}>
              <span className="field-label">Intermediate Percentage</span>
              <p className="field-desc">Your Inter result (e.g., 88)</p>
              <input
                type="number" name="Inter" min="0" max="100"
                placeholder="0 – 100" onChange={handleChange}
                value={formData.Inter}
                className="mark-input"
              />
            </div>
          </div>

          <div className="field-group">
            <span className="field-label">Academic Background</span>
            <RadioPills
              name="Background"
              options={BG_OPTS}
              onChange={handleChange}
              value={formData.Background}
            />
          </div>

          <div className="field-group">
            <span className="field-label">Preferred City</span>
            <RadioPills
              name="City"
              options={CITY_OPTS}
              onChange={handleChange}
              value={formData.City}
            />
          </div>

          <div className="button-group">
            <button
              className="submit-btn"
              disabled={loading || !allSkillsSelected}
            >
              {loading ? "Analysing your profile…" : " Get My Recommendations"}
            </button>
            <button
              type="button"
              onClick={handleClearForm}
              className="clear-btn"
              disabled={loading}
            >
              Clear
            </button>
          </div>

          {!allSkillsSelected && (
            <p style={{ fontSize: "12px", color: "var(--text-muted)", marginTop: "6px", textAlign: "center" }}>
              Please select all 9 skill ratings above to submit.
            </p>
          )}

          {error && <div className="error-box">⚠️ {error}</div>}

        </form>
      </div>

      {/* ── RIGHT PANEL ── */}
      <div
        ref={resultRef}
        style={{
          width: "52%",
          height: "100%",
          padding: "24px 28px 40px 28px",
          background: "var(--bg-right)",
          overflowY: "auto"
        }}
      >

        {/* Loading */}
        {loading && (
          <div style={{ textAlign: "center", paddingTop: "60px" }}>
            <div className="loader">
              <span /><span /><span />
            </div>
            <p style={{ color: "var(--text-muted)", fontSize: "14px", marginTop: "12px" }}>
              Analysing your profile and matching universities…
            </p>
          </div>
        )}

        {/* Empty state */}
        {!result && !loading && (
          <div className="empty-state" style={{ height: "100%", justifyContent: "center" }}>
            <div className="empty-icon"></div>
            <p style={{ fontFamily: "var(--font-head)", fontSize: "18px", color: "var(--accent-dk)" }}>
              Your results will appear here
            </p>
            <p style={{ fontSize: "13px", maxWidth: "280px" }}>
              Complete the form on the left and click <strong>Get My Recommendations</strong> to see matched universities and career guidance.
            </p>
          </div>
        )}

        {/* No universities found */}
        {result && result.universities && result.universities.length === 0 && (
          <div className="error-box" style={{ marginBottom: "12px" }}>
            ⚠️ No universities found based on your current marks.
            Consider improving your marks or exploring alternative related programs.
          </div>
        )}

        {/* Results */}
        {result && (
          <div>
            {/* Career Card */}
            <div className="career-header">
              <p style={{ fontSize: "11px", fontWeight: 600, color: "var(--accent)", letterSpacing: ".08em", textTransform: "uppercase", marginBottom: "6px" }}>
                Recommended Career
              </p>
              <h3 style={{ margin: "0 0 4px 0", fontSize: "22px", color: "var(--accent-dk)" }}>
                {result.predicted_career || result.career}
              </h3>
              {(result.matched_field || result.career) && (
                <p style={{ fontSize: "13.5px", color: "var(--text-muted)", margin: "0 0 10px 0", fontWeight: 500 }}>
                  Academic Field: <strong style={{ color: "var(--text)" }}>{result.matched_field || result.career}</strong>
                </p>
              )}

              {/* Other careers considered with percentages */}
              {result.top_careers && result.top_careers.filter((c) => c.career !== (result.predicted_career || result.career)).length > 0 && (
                <p style={{ fontSize: "13px", color: "var(--text)", marginTop: "8px", lineHeight: 1.5 }}>
                  <strong style={{ color: "var(--accent-dk)" }}>Other careers the model considered:</strong>{" "}
                  {result.top_careers
                    .filter((c) => c.career !== (result.predicted_career || result.career))
                    .map((c) => `${c.career} (${Math.round(c.probability * 100)}%)`)
                    .join(", ")}
                </p>
              )}

              {/* Background notice if present */}
              {result.background_notice && (
                <div style={{ fontSize: "12.5px", color: "#854d0e", background: "#fef9c3", border: "1px solid #fde047", padding: "8px 12px", borderRadius: "8px", marginTop: "10px", lineHeight: 1.5 }}>
                  ⚠️ <strong>Background Eligibility Notice:</strong> {result.background_notice}
                </div>
              )}

              {/* Marks notice if present */}
              {result.marks_notice && (
                <div style={{ fontSize: "12.5px", color: "var(--accent-dk)", background: "var(--accent-lt)", border: "1px solid var(--border)", padding: "8px 12px", borderRadius: "8px", marginTop: "10px", lineHeight: 1.5 }}>
                  ℹ️ {result.marks_notice}
                </div>
              )}

              {/* City notice */}
              {result.city_notice && (
                <p style={{ fontSize: "12.5px", color: "var(--accent-dk)", marginTop: "8px", background: "var(--accent-lt)", padding: "6px 12px", borderRadius: "6px" }}>
                  ℹ️ {result.city_notice}
                </p>
              )}

              {/* Close top careers or low confidence warning */}
              {(() => {
                const top1 = result.top_careers?.[0]?.probability ?? result.confidence ?? 0;
                const top2 = result.top_careers?.[1]?.probability ?? 0;
                const isWithin10 = result.top_careers?.length >= 2 && Math.abs(top1 - top2) <= 0.10;
                if (result.low_confidence || isWithin10) {
                  return (
                    <div style={{ fontSize: "12.5px", color: "#92400e", background: "#fef3c7", border: "1px solid #fcd34d", padding: "8px 12px", borderRadius: "8px", marginTop: "10px", lineHeight: 1.5 }}>
                      ⚡ <strong>Close Career Match:</strong> The top recommended careers are very close in match score. We recommend exploring the other considered careers above as well to explore all suitable options.
                    </div>
                  );
                }
                return null;
              })()}

              {result.explanation && result.explanation.length > 0 && (
                <div style={{ marginTop: "10px" }}>
                  <p style={{ fontSize: "12px", fontWeight: 600, color: "var(--accent-dk)", marginBottom: "2px" }}>Why this career?</p>
                  <ul className="reasons-list">
                    {result.explanation.map((r, i) => <li key={i}>{r}</li>)}
                  </ul>
                </div>
              )}
              {result.reasons && result.reasons.length > 0 && (
                <ul className="reasons-list">
                  {result.reasons.map((r, i) => <li key={i}>{r}</li>)}
                </ul>
              )}

              <div
                style={{
                  marginTop: "12px",
                  padding: "10px 12px",
                  borderRadius: "8px",
                  background: "var(--bg-card)",
                  border: "1px solid var(--border)",
                  fontSize: "12px",
                  color: "var(--text-muted)",
                  lineHeight: 1.55,
                }}
              >
                <p style={{ fontWeight: 700, color: "var(--text)", marginBottom: "4px" }}>
                  Important Notes &amp; Disclaimers
                </p>
                <ul style={{ paddingLeft: "18px", margin: 0 }}>
                  {(result.report_notes && result.report_notes.length > 0
                    ? result.report_notes
                    : [
                        "Marks do not change your recommended career or field; marks are used only for the university and scholarship 'Eligible' check.",
                        "The training data is synthetic, so the results follow the system's domain and eligibility rules, not real student results.",
                        "Universities change their merit every year, so students must check the official university website before applying.",
                      ]
                  ).map((note, idx) => (
                    <li key={idx}>{note}</li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Recommendation Type Tabs */}
            {(() => {
              const uniCount = result.universities ? result.universities.length : 0;
              const schCount = (result.pakistan_scholarships?.length || 0) + (result.international_scholarships?.length || 0);
              return (
                <div className="recommender-tabs">
                  <button
                    type="button"
                    className={`recommender-tab-btn ${activeTab === 'all' ? 'active' : ''}`}
                    onClick={() => setActiveTab('all')}
                  >
                    ✨ All Matches ({uniCount + schCount})
                  </button>
                  <button
                    type="button"
                    className={`recommender-tab-btn ${activeTab === 'universities' ? 'active' : ''}`}
                    onClick={() => setActiveTab('universities')}
                  >
                    🏛️ Universities ({uniCount})
                  </button>
                  <button
                    type="button"
                    className={`recommender-tab-btn ${activeTab === 'scholarships' ? 'active' : ''}`}
                    onClick={() => setActiveTab('scholarships')}
                  >
                    🎓 Scholarships ({schCount})
                  </button>
                </div>
              );
            })()}

            {/* Universities Section */}
            {(activeTab === 'all' || activeTab === 'universities') && result.universities && result.universities.length > 0 && (() => {
              // eslint-disable-next-line no-unused-expressions
              bookmarkTick;
              const displayed = result.universities;
              return (
                <div style={{ marginBottom: "28px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", margin: "16px 0 10px", flexWrap: "wrap", gap: "8px" }}>
                    <p style={{ fontSize: "13px", color: "var(--text-muted)", margin: 0 }}>
                      <strong style={{ color: "var(--text)" }}>{displayed.length}</strong> matched {displayed.length === 1 ? "university" : "universities"}
                      {formData.City && formData.City !== "All" ? ` (Preferred city: ${formData.City})` : ""}
                    </p>
                  </div>

                  {displayed.map((uni, i) => {
                    const isSaved = isUniSaved(uni);
                    return (
                      <div className="uni-card" key={i}>
                        <div className="rank-badge">#{i + 1}</div>

                        <h4>{uni.University}</h4>

                        <div className="uni-meta">
                          <span className="uni-tag">{uni.Program}</span>
                          <span className="uni-tag">{uni.City}</span>
                          <span
                            className="uni-tag"
                            style={{
                              background: uni.is_broader_match ? "#fef3c7" : "#e0f2fe",
                              color: uni.is_broader_match ? "#92400e" : "#075985",
                              border: uni.is_broader_match ? "1px solid #fcd34d" : "1px solid #bae6fd",
                              fontWeight: 600,
                            }}
                          >
                            {uni.match_label || (uni.is_broader_match ? "Broader field match" : "Exact career match")}
                          </span>

                          <span
                            className={`eligible-badge ${uni.eligibility === "Eligible"
                                ? "yes"
                                : uni.eligibility === "Not Eligible"
                                  ? "no"
                                  : "unknown"
                              }`}
                          >
                            {uni.eligibility === "Eligible"
                              ? "✓ Eligible"
                              : uni.eligibility === "Not Eligible"
                                ? "✗ Not Eligible"
                                : "Merit not confirmed"}
                          </span>
                        </div>

                        <div className="marks-row">
                          <span>
                            <strong>Your Marks:</strong>{" "}
                            {uni.your_marks}%
                          </span>

                          <span>•</span>

                          <span>
                            <strong>Required Merit:</strong>{" "}
                            {uni.Merit ? `${uni.Merit}%` : "Merit not confirmed, check the university website"}
                          </span>
                        </div>

                        {/* Eligibility Progress Bar */}
                        {uni.your_marks && uni.Merit && (
                          <>
                            <div className="merit-meter">
                              <div
                                className="merit-fill"
                                style={{
                                  width: `${Math.min(
                                    (uni.your_marks / uni.Merit) * 100,
                                    100
                                  )}%`,
                                }}
                              />
                            </div>

                            <p className="merit-label">
                              {uni.your_marks >= uni.Merit
                                ? "✓ Above merit requirement"
                                : `${Math.round(
                                  uni.Merit - uni.your_marks
                                )} points needed`}
                            </p>
                          </>
                        )}

                        <p
                          style={{
                            fontSize: "13px",
                            color: "var(--text-muted)",
                            marginTop: "6px",
                          }}
                        >
                          <strong style={{ color: "var(--text)" }}>
                            Requirements:
                          </strong>{" "}
                          {uni.requirements}
                        </p>
                        {uni.why && (
                          <p style={{ fontSize: "12.5px", color: "var(--accent-dk)", margin: "4px 0" }}>
                            <strong>Why this university ({uni.match_score}% fit):</strong> {uni.why}
                          </p>
                        )}

                        {(() => {
                          const { websiteUrl, applyUrl } = formatUniversityLinks(
                            uni.link,
                            uni.University || uni.university || uni.name,
                            uni.Program || uni.program || uni.degree_name
                          );
                          return (
                            <div className="uni-links">
                              <a
                                href={websiteUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="uni-link primary"
                              >
                                Official Website
                              </a>

                              <a
                                href={applyUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="uni-link primary"
                              >
                                Apply Now →
                              </a>

                              <button
                                type="button"
                                onClick={() => handleToggleUniBookmark(uni)}
                                className="uni-link"
                                style={{
                                  border: isSaved ? "1.5px solid var(--accent)" : "1.5px solid var(--border)",
                                  background: isSaved ? "var(--accent-lt)" : "var(--bg-card)",
                                  color: isSaved ? "var(--accent-dk)" : "var(--text)",
                                  fontWeight: 600,
                                  cursor: "pointer",
                                  display: "inline-flex",
                                  alignItems: "center",
                                  gap: "5px"
                                }}
                                title={isSaved ? "Remove from saved opportunities in profile" : "Save university to Profile"}
                              >
                                <span>{isSaved ? "★" : "☆"}</span>
                                <span>{isSaved ? "Saved" : "Save"}</span>
                              </button>
                            </div>
                          );
                        })()}

                        {uni.guidance && uni.guidance.length > 0 && (
                          <>
                            <p
                              style={{
                                fontSize: "12px",
                                fontWeight: 600,
                                color: "var(--text-muted)",
                                marginTop: "12px",
                                textTransform: "uppercase",
                                letterSpacing: ".05em",
                              }}
                            >
                              Guidance
                            </p>

                            <ul className="guidance-list">
                              {uni.guidance.map((g, idx) => (
                                <li key={idx}>{g}</li>
                              ))}
                            </ul>
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              );
            })()}

            {/* Scholarship Recommendations */}
            {(activeTab === 'all' || activeTab === 'scholarships') && (() => {
              const yourMerit = (
                (parseFloat(formData.Matric || 0) + parseFloat(formData.Inter || 0)) / 2
              ).toFixed(1);

              const hasPak = result.pakistan_scholarships && result.pakistan_scholarships.length > 0;
              const hasIntl = result.international_scholarships && result.international_scholarships.length > 0;

              return (
                <div style={{ marginTop: activeTab === 'all' ? "26px" : "10px" }}>
                  {!hasPak && !hasIntl && (
                    <div
                      style={{
                        padding: "28px",
                        background: "var(--bg-card)",
                        border: "1.5px dashed var(--border)",
                        borderRadius: "var(--radius)",
                        textAlign: "center",
                        marginTop: "16px"
                      }}
                    >
                      <span style={{ fontSize: "36px", display: "block", marginBottom: "8px" }}>🎓</span>
                      <h4 style={{ fontFamily: "var(--font-head)", fontSize: "18px", color: "var(--accent-dk)", marginBottom: "8px" }}>
                        Explore 220+ Verified Scholarships
                      </h4>
                      <p style={{ fontSize: "13px", color: "var(--text-muted)", maxWidth: "420px", margin: "0 auto 16px", lineHeight: 1.6 }}>
                        No direct threshold matches found for your exact cut-off, but hundreds of need-based and open scholarships are available in our database.
                      </p>
                      <button
                        type="button"
                        onClick={() => navigate('/scholarships')}
                        style={{
                          padding: "10px 20px",
                          borderRadius: "8px",
                          background: "var(--accent)",
                          color: "#fff",
                          border: "none",
                          fontWeight: 600,
                          fontSize: "13.5px",
                          cursor: "pointer"
                        }}
                      >
                        Browse All in Scholarship Finder →
                      </button>
                    </div>
                  )}

                  {hasPak && (
                    <div style={{ marginBottom: "26px" }}>
                      <div
                        style={{
                          marginBottom: "16px",
                          padding: "16px 20px",
                          background: "linear-gradient(135deg, var(--accent-lt) 0%, #f9f1e8 100%)",
                          border: "1.5px solid var(--border)",
                          borderRadius: "var(--radius)",
                        }}
                      >
                        <p style={{ fontSize: "11px", fontWeight: 600, color: "var(--accent)", letterSpacing: ".08em", textTransform: "uppercase", marginBottom: "4px" }}>
                          Scholarship Opportunities
                        </p>
                        <h3 style={{ fontFamily: "var(--font-head)", fontSize: "20px", color: "var(--accent-dk)" }}>
                          🎓 Scholarships in Pakistan ({result.pakistan_scholarships.length})
                        </h3>
                        <p style={{ fontSize: "12.5px", color: "var(--text-muted)", marginTop: "4px" }}>
                          Verified national, provincial, and government financial aid programs available within Pakistan.
                        </p>
                      </div>

                      {result.pakistan_scholarships.map((scholarship, index) => (
                        <ScholarshipCard
                          key={index}
                          scholarship={scholarship}
                          index={index}
                          yourMerit={yourMerit}
                          isSaved={isScholarshipSaved(scholarship)}
                          onToggleBookmark={handleToggleScholarshipBookmark}
                        />
                      ))}
                    </div>
                  )}

                  {hasIntl && (
                    <div style={{ marginBottom: "26px" }}>
                      <div
                        style={{
                          marginBottom: "16px",
                          padding: "16px 20px",
                          background: "linear-gradient(135deg, var(--accent-lt) 0%, #f9f1e8 100%)",
                          border: "1.5px solid var(--border)",
                          borderRadius: "var(--radius)",
                        }}
                      >
                        <p style={{ fontSize: "11px", fontWeight: 600, color: "var(--accent)", letterSpacing: ".08em", textTransform: "uppercase", marginBottom: "4px" }}>
                          International Opportunities
                        </p>
                        <h3 style={{ fontFamily: "var(--font-head)", fontSize: "20px", color: "var(--accent-dk)" }}>
                          🌍 International Scholarships ({result.international_scholarships.length})
                        </h3>
                        <p style={{ fontSize: "12.5px", color: "var(--text-muted)", marginTop: "4px" }}>
                          Fully and partially funded programs to study abroad, open to Pakistani students.
                        </p>
                      </div>

                      {result.international_scholarships.map((scholarship, index) => (
                        <ScholarshipCard
                          key={index}
                          scholarship={scholarship}
                          index={index}
                          yourMerit={yourMerit}
                          isSaved={isScholarshipSaved(scholarship)}
                          onToggleBookmark={handleToggleScholarshipBookmark}
                        />
                      ))}
                    </div>
                  )}

                  <div style={{ marginTop: "20px", textAlign: "center" }}>
                    <button
                      type="button"
                      onClick={() => navigate('/scholarships')}
                      style={{
                        padding: "10px 22px",
                        borderRadius: "8px",
                        border: "1.5px solid var(--accent)",
                        background: "var(--bg-card)",
                        color: "var(--accent-dk)",
                        fontWeight: 600,
                        fontSize: "13.5px",
                        cursor: "pointer"
                      }}
                    >
                      Explore All 220+ Scholarships in Scholarship Finder →
                    </button>
                  </div>
                </div>
              );
            })()}

          </div>
        )}
      </div>

    </div>
  );
}

export default UniversityRecommender;