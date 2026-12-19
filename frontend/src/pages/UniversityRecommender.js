import React, { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import supabase from "../lib/supabase";
import { readUserProfile, readUserQuizData } from "../data/userData";
import {
  clearRecommenderResult,
  isItemBookmarked,
  saveRecommenderResult,
  toggleItemBookmark,
  useUserCloudData,
} from "../data/bookmarkData";
import { formatApplyUrl, scholarshipLogo } from "./ScholarshipFinder";
import UniversityLogo from "../components/UniversityLogo";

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
  "government college university lahore": "https://www.gcu.edu.pk",
  "government college university faisalabad": "https://gcuf.edu.pk",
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

// A key matches only as whole words at the start of the name ("ITU" must not match
// "Institute", "University of the Punjab" must not match "Information Technology University
// of the Punjab"). Short abbreviations may appear anywhere as a whole word.
const nameMatchesKey = (lowerName, key) => {
  const escaped = key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  if (key.length <= 7 && !key.includes(" ")) {
    return new RegExp(`(^|[^a-z])${escaped}([^a-z]|$)`).test(lowerName);
  }
  return new RegExp(`^${escaped}([^a-z]|$)`).test(lowerName);
};

export function formatUniversityLinks(rawUrl, uniName = "", programName = "") {
  const cleanUni = String(uniName || "").trim();
  const cleanProg = String(programName || "").trim();
  const lowerUni = cleanUni.toLowerCase();

  // 1. The backend already sends each university's official website (or a search for it).
  if (rawUrl && /^https?:\/\/(www\.)?google\.[a-z.]+\/search/i.test(String(rawUrl))) {
    return { websiteUrl: rawUrl, applyUrl: rawUrl };
  }

  // 2. Older saved items: look the name up in the verified list.
  let knownOfficialSite = null;
  for (const [key, domain] of Object.entries(KNOWN_UNIVERSITY_DOMAINS)) {
    if (nameMatchesKey(lowerUni, key)) {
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

  // Only a university's own domain counts; third-party pages (blogs, Wikipedia, merit-list
  // sites) are ignored.
  const isUniversityDomain = (u) => {
    const root = getDomainRoot(u);
    return root && /\.(edu\.pk|edu|gov\.pk)$/i.test(new URL(root).hostname) ? root : "";
  };

  // The backend's link comes from its checked list of official sites, so it wins; the list
  // above is only for items saved before the backend sent links.
  let websiteUrl = "";
  if (rawUrl && !isAggregatorOrBroken(rawUrl)) {
    websiteUrl = isUniversityDomain(rawUrl);
  }
  if (!websiteUrl) websiteUrl = knownOfficialSite || "";

  // The university's own site is both the website and the place to apply.
  if (websiteUrl) {
    return { websiteUrl, applyUrl: websiteUrl };
  }

  // Unknown university: search for its official site rather than guess a wrong one.
  const searchQuery = cleanProg
    ? `${cleanUni} ${cleanProg} admissions official website Pakistan`
    : `${cleanUni} Pakistan official website`;
  const searchUrl = `https://www.google.com/search?q=${encodeURIComponent(searchQuery)}`;
  return { websiteUrl: searchUrl, applyUrl: searchUrl };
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
    --bg:         #F1F2F7;
    --bg-card:    #ffffff;
    --bg-right:   #FFFFFF;
    --accent:     #303B50;
    --accent-dk:  #252F40;
    --accent-lt:  #D4E8EA;
    --text:       #191F2B;
    --text-muted: #56638A;
    --border:     #E2E5EF;
    --success:    #2D7A4F;
    --danger:     #C0392B;
    --shadow:     0 4px 20px rgba(25, 31, 43,0.10);
    --radius:     14px;
    --font-head:  'Playfair Display', Georgia, serif;
    --font-body:  'DM Sans', sans-serif;
  }

  html.dark-mode {
    --bg:         #191F2B;
    --bg-card:    #191F2B;
    --bg-right:   #191F2B;
    --accent:     #818daf;
    --accent-dk:  #A6BAD3;
    --accent-lt:  #303B50;
    --text:       #F1F2F7;
    --text-muted: #B9C9CB;
    --border:     #303B50;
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
    box-shadow: 0 2px 8px rgba(129, 141, 175,.30);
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
  .mark-input::placeholder { color: #7F9A9F; }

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
    box-shadow: 0 4px 14px rgba(129, 141, 175,.30);
  }
  .submit-btn:hover { background: var(--accent-dk); transform: translateY(-1px); box-shadow: 0 6px 18px rgba(129, 141, 175,.35); }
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
  .uni-card:hover { border-color: var(--accent); box-shadow: 0 6px 20px rgba(25, 31, 43,.10); }
  .uni-card .uni-links { margin-top: auto; }
  .uni-card h4 { font-family: var(--font-head); font-size: 16.5px; line-height: 1.3; color: var(--accent-dk); margin: 0; }
  .uni-card { border-top: 4px solid var(--accent); gap: 10px; }
  .uni-card-head { display: flex; align-items: center; gap: 14px; }
  .uni-card-title { flex: 1; min-width: 0; }
  .uni-card-sub { margin: 4px 0 0; font-size: 13px; color: var(--text-muted); }
  .uni-card .rank-badge { position: static; flex-shrink: 0; align-self: flex-start; }
  .uni-tag--program { background: #F1F2F7; color: var(--text); font-weight: 600; }
  .uni-tag--exact { background: #D4E8EA; color: #3A465A; border: 1px solid #DDE1EF; font-weight: 600; }
  .uni-tag--broader { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; font-weight: 600; }
  .uni-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .uni-stat-box { background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 8px 12px; display: flex; flex-direction: column; gap: 2px; }
  .uni-stat-box span { font-size: 11px; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; color: var(--text-muted); }
  .uni-stat-box strong { font-size: 16px; color: var(--text); }
  .uni-also { font-size: 13px; color: var(--text-muted); margin: 0; line-height: 1.5; }
  .uni-also strong { color: var(--text); }
  .uni-link--main { flex: 1; text-align: center; padding: 9px 14px; background: linear-gradient(135deg, #66749A 0%, #56638A 100%) !important; color: #fff !important; }
  .uni-save-btn { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; border: 1.5px solid var(--border); background: var(--bg-card); color: var(--text); }
  .uni-save-btn.is-saved { border-color: var(--accent); background: var(--accent-lt); color: var(--accent-dk); }
  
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
    box-shadow: 0 2px 8px rgba(129, 141, 175,.20);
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
    background: linear-gradient(135deg, var(--accent-lt) 0%, #F1F2F7 100%);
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
    background: linear-gradient(135deg, var(--accent-lt) 0%, #F1F2F7 100%);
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
  .career-field-chip { display: inline-block; font-size: 12px; font-weight: 600; color: var(--accent-dk); background: var(--accent-lt); border: 1px solid var(--border); border-radius: 999px; padding: 3px 10px; margin-bottom: 10px; }
  .career-summary { font-size: 14px; line-height: 1.6; color: var(--text); margin: 0 0 12px; }
  .career-chip-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; }
  .career-chip-label { font-size: 12px; font-weight: 600; color: var(--text-muted); margin-right: 2px; }
  .career-chip { font-size: 12.5px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--bg-card); color: var(--text); }
  .career-chip.strength { background: #e8f5ee; border-color: #a7d7bb; color: #1f5f3c; }
  .career-note { font-size: 12.5px; line-height: 1.5; padding: 8px 12px; border-radius: 8px; margin-top: 10px; }
  .career-note.warn { color: #854d0e; background: #fef9c3; border: 1px solid #fde047; }
  .career-note.info { color: var(--accent-dk); background: var(--accent-lt); border: 1px solid var(--border); }

  /* Dark mode: a global ":root[data-theme=dark] span { color: inherit }" rule would otherwise
     give these light-background chips light text, so set readable dark-mode colours here. */
  html.dark-mode .career-chip.strength,
  :root[data-theme="dark"] .career-chip.strength { background: rgba(52, 168, 105, 0.18); border-color: rgba(52, 168, 105, 0.45); color: #9be3b9; }
  html.dark-mode .career-chip,
  :root[data-theme="dark"] .career-chip { color: var(--text); }
  html.dark-mode .career-field-chip,
  :root[data-theme="dark"] .career-field-chip { color: var(--accent-dk); }
  html.dark-mode .career-chip-label,
  :root[data-theme="dark"] .career-chip-label { color: var(--text-muted); }
  html.dark-mode .career-note.warn,
  :root[data-theme="dark"] .career-note.warn { background: rgba(234, 179, 8, 0.14); border-color: rgba(234, 179, 8, 0.45); color: #fde68a; }
  html.dark-mode .error-box,
  :root[data-theme="dark"] .error-box { background: rgba(239, 68, 68, 0.14); border-color: rgba(239, 68, 68, 0.45); color: #fca5a5; }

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
    margin: 0 0 16px;
    background: var(--bg-card, #fff);
    border: 1px solid var(--border);
    box-shadow: 0 2px 10px rgba(62,39,35,.06);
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
      <div className="uni-card-head">
        <UniversityLogo name={scholarship.provider || scholarship.name} src={scholarshipLogo(scholarship)} size={52} />
        <div className="uni-card-title">
          <h4>{scholarship.name}</h4>
          {scholarship.provider && <p className="uni-card-sub">🏛️ {scholarship.provider}</p>}
        </div>
        <div className="rank-badge" title={`Rank ${index + 1}`}>#{index + 1}</div>
      </div>

      <div className="uni-meta" style={{ margin: "6px 0 10px" }}>
        {scholarship.field && <span className="uni-tag">{scholarship.field}</span>}
        {scholarship.basis && (
          <span className="uni-tag" style={{ background: "rgba(129, 141, 175, 0.12)" }}>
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
        <div style={{ fontSize: "12.5px", color: "var(--text)", background: "rgba(129, 141, 175, 0.08)", padding: "8px 12px", borderRadius: "8px", margin: "8px 0" }}>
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
  const { currentUser, getAccessToken } = useAuth();
  const navigate = useNavigate();
  const cloud = useUserCloudData();
  const [formData, setFormData] = useState({ ...EMPTY_FORM_STATE });

  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [activeTab, setActiveTab] = useState("all");
  const bookmarkTick = cloud.bookmarks;
  const resultRef = useRef(null);
  const restoredRef = useRef(false);

  // Bring back the last result (and the answers that produced it) from Supabase.
  useEffect(() => {
    if (restoredRef.current || !cloud.loaded) return;
    restoredRef.current = true;
    const saved = cloud.recommender;
    if (saved?.result) setResult(saved.result);
    if (saved?.form) setFormData((prev) => ({ ...prev, ...saved.form }));
  }, [cloud.loaded, cloud.recommender]);

  const showSaveError = (err) => {
    setError(err?.message || "Could not save. Please try again.");
  };

  const handleToggleUniBookmark = (uni) => {
    toggleItemBookmark(currentUser?.id, "universities", uni).catch(showSaveError);
  };

  const handleToggleScholarshipBookmark = (scholarship) => {
    toggleItemBookmark(currentUser?.id, "scholarships", scholarship).catch(showSaveError);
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
      const rawBackground = savedProfile.intermediate_group || savedProfile.intermediateGroup || modelAnswers.Background || '';
      // Only pre-fill a background the recommender actually supports.
      const calcBackground = BG_OPTS.some((o) => o.val === rawBackground) ? rawBackground : '';
      const calcCity = (savedProfile.city && ["Lahore", "Islamabad"].includes(savedProfile.city)) ? savedProfile.city : (savedProfile.city || '');

      setFormData((prev) => {
        const base = prev;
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
    setFormData((prev) => ({ ...prev, [name]: nextValue }));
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
    // On phones the results panel sits below the form, so bring it into view.
    if (window.matchMedia && window.matchMedia("(max-width: 860px)").matches && resultRef.current) {
      resultRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }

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
    };

    try {
      // The backend records the assessment under the signed-in user from this token.
      let token = null;
      try {
        token = getAccessToken ? await getAccessToken() : null;
      } catch {
        token = null;
      }
      const response = await fetch(`${API_URL}/predict`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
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
      saveRecommenderResult(formData, data).catch(() => {
        // The result is still shown; it just will not be restored next time.
      });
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
    clearRecommenderResult().catch(() => {});
  };

  return (
    <div className="rec-split" style={{
      display: "flex",
      height: "calc(100vh - 80px)",
      fontFamily: "var(--font-body)",
      background: "var(--bg)",
      overflow: "hidden"
    }}>
      {/* ── LEFT PANEL ── */}
      <div className="rec-split-left" style={{
        width: "48%",
        height: "100%",
        padding: "24px 28px 36px 28px",
        background: "var(--bg)",
        overflowY: "auto",
        borderRight: "1.5px solid var(--border)"
      }}>
        {/* Navigation Toolbar */}
        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginBottom: "18px" }}>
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

          <div className="rec-marks-row" style={{ display: "flex", gap: "14px" }}>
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
        className="rec-split-right"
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
            {/* Filter first: All matches / Universities / Scholarships */}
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

            {/* Career Card */}
            <div className="career-header">
              {(() => {
                const careerName = result.predicted_career || result.career;
                const strengths = Array.isArray(result.strengths) ? result.strengths : [];
                const alsoConsider = Array.isArray(result.also_consider)
                  ? result.also_consider
                  : (result.top_careers || []).map((c) => c.career).filter((c) => c !== careerName).slice(0, 2);
                const infoNotes = [result.city_notice, result.marks_notice].filter(Boolean);
                return (
                  <>
                    <p style={{ fontSize: "11px", fontWeight: 600, color: "var(--accent)", letterSpacing: ".08em", textTransform: "uppercase", marginBottom: "6px" }}>
                      Your recommended career
                    </p>
                    <h3 style={{ margin: "0 0 8px 0", fontSize: "22px", color: "var(--accent-dk)" }}>
                      {careerName}
                    </h3>
                    {result.matched_field && <span className="career-field-chip">{result.matched_field}</span>}
                    {result.career_summary && <p className="career-summary">{result.career_summary}</p>}

                    {strengths.length > 0 && (
                      <div className="career-chip-row">
                        <span className="career-chip-label">Why it fits you:</span>
                        {strengths.map((s) => <span key={s} className="career-chip strength">{s}</span>)}
                      </div>
                    )}

                    {alsoConsider.length > 0 && (
                      <div className="career-chip-row">
                        <span className="career-chip-label">Also worth exploring:</span>
                        {alsoConsider.map((c) => <span key={c} className="career-chip">{c}</span>)}
                      </div>
                    )}

                    {result.background_notice && (
                      <div className="career-note warn">{result.background_notice}</div>
                    )}
                    {infoNotes.length > 0 && (
                      <div className="career-note info">{infoNotes.join(" ")}</div>
                    )}
                  </>
                );
              })()}
            </div>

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
                        {(() => {
                          const name = uni.University || uni.university || uni.name;
                          const { websiteUrl } = formatUniversityLinks(uni.link, name, uni.Program || uni.program || uni.degree_name);
                          const isSearch = websiteUrl.includes("google.com/search");
                          let logo = uni.logo || "";
                          if (!logo && !isSearch) {
                            try { logo = `https://www.google.com/s2/favicons?sz=128&domain=${new URL(websiteUrl).hostname}`; } catch { logo = ""; }
                          }
                          const eligibilityClass = uni.eligibility === "Eligible" ? "yes" : uni.eligibility === "Not Eligible" ? "no" : "unknown";
                          const meritPct = uni.your_marks && uni.Merit ? Math.min((uni.your_marks / uni.Merit) * 100, 100) : null;
                          return (
                            <>
                              <div className="uni-card-head">
                                <UniversityLogo name={name} src={logo} size={56} />
                                <div className="uni-card-title">
                                  <h4>{name}</h4>
                                  <p className="uni-card-sub">📍 {uni.City}</p>
                                </div>
                                <div className="rank-badge" title={`Rank ${i + 1}`}>#{i + 1}</div>
                              </div>

                              <div className="uni-meta">
                                <span className="uni-tag uni-tag--program">🎓 {uni.Program}</span>
                                <span className={`uni-tag ${uni.is_broader_match ? "uni-tag--broader" : "uni-tag--exact"}`}>
                                  {uni.match_label || (uni.is_broader_match ? "Broader field match" : "Exact career match")}
                                </span>
                                <span className={`eligible-badge ${eligibilityClass}`}>
                                  {eligibilityClass === "yes" ? "✓ Eligible" : eligibilityClass === "no" ? "✗ Not Eligible" : "Merit not confirmed"}
                                </span>
                              </div>

                              <div className="uni-stats">
                                <div className="uni-stat-box">
                                  <span>Your marks</span>
                                  <strong>{uni.your_marks}%</strong>
                                </div>
                                <div className="uni-stat-box">
                                  <span>Required merit</span>
                                  <strong>{uni.Merit ? `${uni.Merit}%` : "Not confirmed"}</strong>
                                </div>
                              </div>

                              {meritPct != null && (
                                <>
                                  <div className="merit-meter">
                                    <div className="merit-fill" style={{ width: `${meritPct}%` }} />
                                  </div>
                                  <p className="merit-label">
                                    {uni.your_marks >= uni.Merit
                                      ? "✓ Above merit requirement"
                                      : `${Math.round(uni.Merit - uni.your_marks)} points needed`}
                                  </p>
                                </>
                              )}

                              {uni.other_programs && uni.other_programs.length > 0 && (
                                <p className="uni-also">
                                  <strong>Also offers:</strong> {uni.other_programs.join(", ")}
                                </p>
                              )}

                              <div className="uni-links">
                                <a href={websiteUrl} target="_blank" rel="noreferrer" className="uni-link primary uni-link--main">
                                  {isSearch ? "Find official website ↗" : "Official website & admissions ↗"}
                                </a>
                                <button
                                  type="button"
                                  onClick={() => handleToggleUniBookmark(uni)}
                                  className={`uni-link uni-save-btn${isSaved ? " is-saved" : ""}`}
                                  aria-pressed={isSaved}
                                  title={isSaved ? "Remove from saved opportunities" : "Save this university"}
                                >
                                  <span aria-hidden="true">{isSaved ? "★" : "☆"}</span>
                                  {isSaved ? "Saved" : "Save"}
                                </button>
                              </div>
                            </>
                          );
                        })()}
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
                          background: "linear-gradient(135deg, var(--accent-lt) 0%, #F1F2F7 100%)",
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
                          background: "linear-gradient(135deg, var(--accent-lt) 0%, #F1F2F7 100%)",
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