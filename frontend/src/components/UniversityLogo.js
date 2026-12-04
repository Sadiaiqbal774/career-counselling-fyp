import React, { useEffect, useState } from 'react';
import './UniversityLogo.css';

const initialsOf = (name = '') => {
  const words = String(name)
    .replace(/\(.*?\)/g, ' ')
    .split(/[\s,&-]+/)
    .filter((w) => w && !['of', 'the', 'and', 'for'].includes(w.toLowerCase()));
  return words.slice(0, 2).map((w) => w[0].toUpperCase()).join('') || 'U';
};

/** University logo from its official website, or its initials when there is no logo. */
export default function UniversityLogo({ name, src, size = 56, className = '' }) {
  const [failed, setFailed] = useState(false);
  // Cards are reused when the list changes, so a new logo gets a fresh try.
  useEffect(() => setFailed(false), [src]);
  const box = { width: size, height: size, flex: `0 0 ${size}px` };

  if (!src || failed) {
    return (
      <span className={`uni-logo uni-logo--initials ${className}`} style={{ ...box, fontSize: size * 0.36 }} aria-hidden="true">
        {initialsOf(name)}
      </span>
    );
  }

  return (
    <span className={`uni-logo ${className}`} style={{ ...box, padding: Math.round(size * 0.12) }}>
      <img
        src={src}
        alt={`${name} logo`}
        loading="lazy"
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
        onLoad={(e) => {
          // The icon service answers with a tiny generic globe when a site has no icon.
          if (e.currentTarget.naturalWidth <= 16) setFailed(true);
        }}
      />
    </span>
  );
}
