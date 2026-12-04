import React, { useEffect, useMemo, useState } from 'react';
import LOGO_MANIFEST from '../data/localLogos.json';
import './UniversityLogo.css';

// have: domains with a copy in public/logos. none: sites with no usable icon anywhere
// (site down, or the icon service shows a wrong picture), so their initials are shown.
const LOCAL_LOGOS = new Set(LOGO_MANIFEST.have || []);
const NO_LOGO = new Set(LOGO_MANIFEST.none || []);
export const NO_LOGO_SOURCE = 'none';

const initialsOf = (name = '') => {
  const words = String(name)
    .replace(/\(.*?\)/g, ' ')
    .split(/[\s,&-]+/)
    .filter((w) => w && !['of', 'the', 'and', 'for'].includes(w.toLowerCase()));
  return words.slice(0, 2).map((w) => w[0].toUpperCase()).join('') || 'U';
};

/**
 * The logo shipped with the app (public/logos/<domain>.png) for a Google icon-service URL.
 * Many university and government sites have no icon that service can find, so it shows a
 * plain globe; the shipped copies were taken from each site's own icon or logo.
 */
export function localLogoFor(src) {
  const match = /google\.com\/s2\/favicons\?[^#]*\bdomain=([^&#]+)/i.exec(String(src || ''));
  if (!match) return '';
  let domain = decodeURIComponent(match[1]).toLowerCase().replace(/^www\./, '');
  // A subdomain without its own copy uses its parent site's logo (ww2.comsats.edu.pk → comsats.edu.pk).
  while (domain.split('.').length >= 2) {
    if (LOCAL_LOGOS.has(domain)) return `${process.env.PUBLIC_URL || ''}/logos/${domain}.png`;
    if (NO_LOGO.has(domain)) return NO_LOGO_SOURCE;
    domain = domain.slice(domain.indexOf('.') + 1);
  }
  return '';
}

/** University or scholarship provider logo, or its initials when no logo loads. */
export default function UniversityLogo({ name, src, size = 56, className = '' }) {
  const sources = useMemo(() => {
    const local = localLogoFor(src);
    if (local === NO_LOGO_SOURCE) return [];
    return [local, src].filter(Boolean);
  }, [src]);
  const [attempt, setAttempt] = useState(0);
  // Cards are reused when the list changes, so a new logo gets a fresh try.
  useEffect(() => setAttempt(0), [src]);
  const box = { width: size, height: size, flex: `0 0 ${size}px` };
  const current = sources[attempt];

  if (!current) {
    return (
      <span className={`uni-logo uni-logo--initials ${className}`} style={{ ...box, fontSize: size * 0.36 }} aria-hidden="true">
        {initialsOf(name)}
      </span>
    );
  }

  return (
    <span className={`uni-logo ${className}`} style={{ ...box, padding: Math.round(size * 0.12) }}>
      <img
        key={current}
        src={current}
        alt={`${name} logo`}
        loading="lazy"
        referrerPolicy="no-referrer"
        onError={() => setAttempt((n) => n + 1)}
        onLoad={(e) => {
          // The icon service answers with a tiny generic globe when a site has no icon.
          if (e.currentTarget.naturalWidth <= 16) setAttempt((n) => n + 1);
        }}
      />
    </span>
  );
}
