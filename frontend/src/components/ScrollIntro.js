import React, { useEffect, useRef, useState } from 'react';
import { Cpu, Stethoscope, Wrench, Briefcase, Palette, ArrowDown, Compass } from 'lucide-react';
import './ScrollIntro.css';

const CARDS = [
  { key: 'tech', title: 'Technology', line: 'CS, AI, Software', Icon: Cpu },
  { key: 'med', title: 'Medical', line: 'MBBS, Pharmacy, Health', Icon: Stethoscope },
  { key: 'eng', title: 'Engineering', line: 'Electrical, Civil, Mech', Icon: Wrench },
  { key: 'biz', title: 'Business', line: 'BBA, Finance, Marketing', Icon: Briefcase },
  { key: 'art', title: 'Arts & Design', line: 'Design, Media, Law', Icon: Palette },
];

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const ease = (t) => 1 - Math.pow(1 - t, 3);
const seg = (p, a, b) => clamp((p - a) / (b - a));

export default function ScrollIntro({ onSkip }) {
  const wrapRef = useRef(null);
  const [p, setP] = useState(0);

  useEffect(() => {
    let raf = 0;
    const update = () => {
      raf = 0;
      const el = wrapRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const total = el.offsetHeight - window.innerHeight;
      setP(clamp(-rect.top / Math.max(total, 1)));
    };
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(update); };
    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
      if (raf) cancelAnimationFrame(raf);
    };
  }, []);

  // Tap / click / keyboard moves the story forward one beat
  const advance = () => {
    const el = wrapRef.current;
    if (!el) return;
    const total = el.offsetHeight - window.innerHeight;
    const top = el.getBoundingClientRect().top + window.scrollY;
    const steps = [0, 0.12, 0.28, 0.44, 0.6, 0.76, 0.92, 1];
    const next = steps.find((s) => s > p + 0.02) ?? 1;
    window.scrollTo({ top: top + total * next, behavior: 'smooth' });
  };

  // ---- scenes ----
  const headOut = ease(seg(p, 0.16, 0.28));
  const finalIn = ease(seg(p, 0.86, 0.96));
  const stackFade = ease(seg(p, 0.84, 0.93));

  const cardStyle = (c, i) => {
    const swipeStart = 0.2 + i * 0.13;
    const swipe = ease(seg(p, swipeStart, swipeStart + 0.12));
    const dir = i % 2 === 0 ? -1 : 1;
    const restRot = (i - 2) * 3;
    const stackOffset = window.innerWidth <= 760 ? 6 : 20;
    const x = stackOffset + (i - 2) * 0.8 + swipe * dir * 130;
    const y = (i - 2) * 0.8 - swipe * 40;
    const rot = restRot * (1 - swipe) + swipe * dir * 22;
    const scale = 0.96 + i * 0.01 - swipe * 0.04;
    const opacity = (1 - swipe) * (1 - stackFade);
    return {
      transform: `translate(calc(-50% + ${x}vw), calc(-50% + ${y}vh)) rotate(${rot}deg) scale(${scale})`,
      opacity,
      zIndex: 10 + (CARDS.length - i),
      background: 'var(--nl-card)',
      color: 'var(--nl-text)',
    };
  };

  const hint = p < 0.06 ? 1 : 0;

  return (
    <section className="intro" ref={wrapRef} aria-label="Introduction">
      <div className="intro__stage" onClick={advance}>
        <div className="intro__glow intro__glow--a" style={{ transform: `translate(${p * -8}vw, ${p * 10}vh)` }} />
        <div className="intro__glow intro__glow--b" style={{ transform: `translate(${p * 10}vw, ${p * -12}vh)` }} />

        <button
          type="button"
          className="intro__skip"
          onClick={(e) => { e.stopPropagation(); onSkip && onSkip(); }}
        >
          Skip intro
        </button>

        {/* Scene 1: opening line */}
        <div
          className="intro__head"
          style={{ opacity: 1 - headOut, transform: `translate(-50%, calc(-50% - ${headOut * 12}vh)) scale(${1 - headOut * 0.08})` }}
        >
          <span className="intro__eyebrow"><Compass size={16} /> CareerGuide</span>
          <h1>Not sure what to study after Matric or Intermediate?</h1>
          <p>Explore your paths. Scroll or tap to see what fits you.</p>
        </div>

        {/* Scene 2: cards swipe away one by one */}
        {CARDS.map((c, i) => (
          <div key={c.key} className="intro__card" style={cardStyle(c, i)} aria-hidden="true">
            <c.Icon size={44} strokeWidth={1.6} />
            <h3>{c.title}</h3>
            <span>{c.line}</span>
            <em>0{i + 1} / 05</em>
          </div>
        ))}

        {/* Scene 3: closing text */}
        <div
          className="intro__final"
          style={{ opacity: finalIn, transform: `translate(-50%, calc(-50% + ${(1 - finalIn) * 8}vh))` }}
        >
          <h2>Find the one that is <span>yours.</span></h2>
          <p>A 5-minute quiz, matched universities and scholarships, made for Pakistani students.</p>
          <span className="intro__arrow"><ArrowDown size={22} /></span>
        </div>

        <div className="intro__progress"><i style={{ transform: `scaleX(${p})` }} /></div>
        <div className="intro__hint" style={{ opacity: hint }}>
          <ArrowDown size={18} /> Scroll or tap
        </div>
      </div>
    </section>
  );
}
