import React, { useId } from 'react';

// Original line art on a 48 x 48 grid, one motif per badge. They stand for an
// idea (a skyline, a comic page, a ringed planet), never for a studio's or a
// film's own logo or characters. The number is the hue of the whole badge.
const MOTIFS = {
  // Habits
  ticket:    [350, <><path d="M6 14h36v6a4 4 0 0 0 0 8v6H6v-6a4 4 0 0 0 0-8z" /><path d="M31 16v16" strokeDasharray="2 4" /></>],
  reel:      [350, <><circle cx="24" cy="24" r="18" /><circle cx="24" cy="24" r="2" />{[0, 72, 144, 216, 288].map(a => <circle key={a} cx="24" cy="13" r="4" transform={`rotate(${a} 24 24)`} />)}</>],
  seat:      [350, <><path d="M14 8h20a4 4 0 0 1 4 4v14H10V12a4 4 0 0 1 4-4z" /><path d="M5 20v15h38V20M12 35v6M36 35v6" /></>],
  clock:     [32, <><circle cx="24" cy="24" r="18" /><path d="M24 13v11l8 5M24 6v2M24 40v2M6 24h2M40 24h2" /></>],
  compass:   [160, <><circle cx="24" cy="24" r="18" /><path d="M33 15l-5 13-13 5 5-13z" fill="currentColor" fillOpacity=".35" /></>],
  atlas:     [160, <path d="M5 12l13-4 12 4 13-4v28l-13 4-12-4-13 4zM18 8v28M30 12v28" />],
  hourglass: [265, <path d="M13 6h22M13 42h22M16 6c0 10 16 10 16 18S16 32 16 42M32 6c0 10-16 10-16 18s16 8 16 18M21 38h6" />],
  globe:     [200, <><circle cx="24" cy="24" r="18" /><ellipse cx="24" cy="24" rx="8" ry="18" /><path d="M6 24h36M9 15h30M9 33h30" /></>],
  road:      [25, <path d="M19 7L7 41M29 7l12 34M24 9v4M24 19v6M24 32v9" />],
  gem:       [190, <path d="M14 9h20l8 11-18 21L6 20zM6 20h36M18 20l6 21 6-21M14 9l4 11 6-11 6 11 4-11" />],
  clapper:   [0, <path d="M7 19h34v21H7zM7 19l2-9h33l-1 9M17 10l-4 9M27 10l-4 9M37 10l-4 9" />],
  star:      [45, <path d="M24 6l5.5 11.6 12.5 1.7-9.2 8.8 2.3 12.6L24 34.5l-11.1 6.2 2.3-12.6L6 19.3l12.5-1.7z" fill="currentColor" fillOpacity=".3" />],
  question:  [285, <><path d="M7 9h34v23H25l-9 8v-8H7z" /><path d="M20 17a4 4 0 1 1 5.5 3.8C24 21.5 24 22.5 24 24M24 28v.01" /></>],
  // Studio sets
  'marvel-studios': [355, <path d="M7 7h15l-3 14H7zM27 7h14v10l-17 5zM7 26h12l5 15H7zM25 27l16-5v19H30z" fill="currentColor" fillOpacity=".22" />],
  dc:        [215, <><circle cx="38" cy="11" r="4" fill="currentColor" fillOpacity=".4" /><path d="M4 41h40M7 41V27h8M15 41V18h7M22 41V12l4-5 4 5v29M30 23h10v18M35 29v.01M35 35v.01M26 18v.01M26 25v.01" /></>],
  pixar:     [140, <><path d="M6 27h15v14H6z" fill="currentColor" fillOpacity=".22" /><circle cx="34" cy="33" r="8" fill="currentColor" fillOpacity=".22" /><path d="M24 6l10 15H14z" fill="currentColor" fillOpacity=".22" /></>],
  ghibli:    [95, <path d="M10 33C9 17 21 9 39 8c1 17-8 28-23 27M8 42c4-11 12-19 21-24M31 40c4 1 8-1 9-5M37 42c3 0 5-1 6-3" />],
  // Genres, for series
  Action:    [12, <path d="M24 4l4 11 10-6-4 11 10 4-10 4 4 11-10-6-4 11-4-11-10 6 4-11-10-4 10-4-4-11 10 6z" fill="currentColor" fillOpacity=".25" />],
  Adventure: [150, <path d="M4 40l14-22 8 12 5-7 13 17zM18 18V7l9 3-9 4" />],
  Animation: [310, <path d="M8 40l3-11L32 8l8 8-21 21zM27 13l8 8M11 29l8 8" />],
  Comedy:    [48, <><circle cx="24" cy="24" r="18" /><path d="M13 26h22c-1 13-21 13-22 0zM15 18c1-3 5-3 6 0M27 18c1-3 5-3 6 0" /></>],
  Crime:     [235, <path d="M20 8a12 12 0 1 1 0 24 12 12 0 0 1 0-24zM29 29l12 12M15 22c0-7 10-7 10 0M20 21v6" />],
  Documentary: [185, <path d="M6 14h24v20H6zM30 22l12-7v18l-12-7M12 20v.01" />],
  Drama:     [335, <path d="M5 8h38M8 8c0 14-1 22-2 32h8c4-9 6-20 6-32M40 8c0 14 1 22 2 32h-8c-4-9-6-20-6-32" />],
  Family:    [110, <path d="M24 4l12 14-12 16-12-16zM24 4v30M12 18h24M24 34c-5 4 5 5 0 10" />],
  Fantasy:   [270, <path d="M14 41V21h20v20zM11 21v-9h6v4h4v-4h6v4h4v-4h6v9zM20 41v-8a4 4 0 0 1 8 0v8" />],
  History:   [38, <path d="M9 8h30M12 13h24M14 13v23M21 13v23M27 13v23M34 13v23M11 36h26M7 41h34" />],
  Horror:    [0, <path d="M34 33A17 17 0 1 1 22 8a14 14 0 0 0 12 25zM35 12v.01M40 21v.01M30 18v.01" />],
  Music:     [300, <><path d="M18 35V11l19-4v23" /><circle cx="13.5" cy="35" r="4.5" /><circle cx="32.5" cy="30" r="4.5" /></>],
  Mystery:   [255, <><circle cx="24" cy="24" r="19" /><path d="M24 12a6 6 0 0 1 3 11l3 12H18l3-12a6 6 0 0 1 3-11z" /></>],
  Romance:   [345, <path d="M24 41C8 29 5 20 9 13c4-6 12-6 15 1 3-7 11-7 15-1 4 7 1 16-15 28z" fill="currentColor" fillOpacity=".25" />],
  'Science Fiction': [220, <><circle cx="24" cy="24" r="10" /><ellipse cx="24" cy="24" rx="21" ry="6" transform="rotate(-22 24 24)" /><path d="M9 9v.01M40 38v.01M37 7v.01" /></>],
  Thriller:  [245, <path d="M24 25c-1-4 5-5 6 0 1 6-9 8-12 1-3-8 6-15 14-11 10 5 9 19-1 24-13 6-26-3-25-17" />],
  War:       [80, <><path d="M15 5l9 15 9-15M15 5h18" /><circle cx="24" cy="31" r="11" /><path d="M24 26v10M19 31h10" /></>],
  Western:   [22, <path d="M14 7C3 20 7 41 24 41S45 20 34 7h-7c9 13 5 25-3 25s-12-12-3-25z" />],
};
const FALLBACK = MOTIFS.reel;
const MAX_SEGMENTS = 30;

function Ring({ progress, target, colour }) {
  const radius = 43;
  const length = 2 * Math.PI * radius;
  const common = { cx: 48, cy: 48, r: radius, fill: 'none', strokeWidth: 5, transform: 'rotate(-90 48 48)' };
  if (target > MAX_SEGMENTS) {
    return (
      <>
        <circle {...common} className="badge-track" />
        <circle {...common} stroke={colour} strokeDasharray={`${length * Math.min(progress / target, 1)} ${length}`} />
      </>
    );
  }
  const step = length / target;
  const gap = target > 1 ? 3 : 0;
  return Array.from({ length: target }, (_, index) => (
    <circle key={index} {...common} className={index < progress ? undefined : 'badge-track'}
      stroke={index < progress ? colour : undefined}
      strokeDasharray={`${step - gap} ${length - step + gap}`} strokeDashoffset={-index * step} />
  ));
}

/** A badge whose ring has one segment per film (or other step), lit once it is done. */
export default function BadgeArt({ art, progress, target, earned, size = 88 }) {
  const gradient = `badge-${useId().replace(/:/g, '')}`;
  const [hue, motif] = MOTIFS[art] || FALLBACK;
  return (
    <svg className={`badge-art ${earned ? 'earned' : ''}`} viewBox="0 0 96 96" width={size} height={size} aria-hidden="true">
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={`hsl(${hue} 62% 42%)`} />
          <stop offset="1" stopColor={`hsl(${hue + 25} 65% 20%)`} />
        </linearGradient>
      </defs>
      <Ring progress={earned ? target : progress} target={target} colour={`hsl(${hue} 80% 64%)`} />
      <g className="badge-face">
        <circle cx="48" cy="48" r="36" fill={`url(#${gradient})`} />
        <g transform="translate(24 24)" color="#fff" fill="none" stroke="currentColor" strokeWidth="2.4"
          strokeLinecap="round" strokeLinejoin="round">{motif}</g>
      </g>
    </svg>
  );
}
