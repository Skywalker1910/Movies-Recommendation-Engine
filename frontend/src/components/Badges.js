import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Armchair, BadgeCheck, Check, Circle, Library } from 'lucide-react';
import BadgeArt from './BadgeArt';
import { Card } from './ui';

function Detail({ badge }) {
  const left = badge.films.filter(film => !film.seen);
  return (
    <div className="badge-detail">
      <strong>{badge.name}</strong>
      <p className="note">
        {badge.description}. {badge.earnedAt
          ? `Earned on ${new Date(`${badge.earnedAt}Z`).toLocaleDateString()}.`
          : `${badge.progress} of ${badge.target} so far.`}
        {badge.earnedAt && left.length > 0 && ' Our catalog has grown since; the badge stays yours.'}
      </p>
      {badge.films.length > 0 && (
        <ul className="badge-films">
          {badge.films.map(film => (
            <li key={film.id} className={film.seen ? 'seen' : ''}>
              {film.seen ? <Check size={14} aria-label="Seen" /> : <Circle size={12} aria-label="Not seen yet" />}
              <span><Link to={`/movie/${film.id}`} state={{ surface: 'badge' }}>{film.title}</Link> {film.year}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Grid({ badges, open, onToggle }) {
  return (
    <div className="badge-grid">
      {badges.map(badge => (
        <React.Fragment key={badge.key}>
          <button type="button" className={`badge ${badge.earnedAt ? 'earned' : ''}`} aria-expanded={open === badge.key}
            onClick={() => onToggle(badge.key)}>
            <BadgeArt art={badge.art} progress={badge.progress} target={badge.target} earned={Boolean(badge.earnedAt)} />
            <span className="badge-name">{badge.name}</span>
            <span className="badge-count">
              {badge.earnedAt
                ? <><BadgeCheck size={13} /> Earned</>
                : `${Math.min(badge.progress, badge.target)} of ${badge.target}`}
            </span>
          </button>
          {open === badge.key && <Detail badge={badge} />}
        </React.Fragment>
      ))}
    </div>
  );
}

export default function Badges({ badges }) {
  const [open, setOpen] = useState(null);
  const toggle = key => setOpen(current => (current === key ? null : key));
  const series = badges.filter(badge => badge.kind !== 'habit');
  const habits = badges.filter(badge => badge.kind === 'habit');
  const earned = list => `${list.filter(badge => badge.earnedAt).length} of ${list.length} earned`;
  return (
    <div className="stack">
      <p className="note">
        {badges.filter(badge => badge.earnedAt).length} earned. Each ring fills up as you go. Tap a badge for details.
      </p>
      <Card title="Series and studios" subtitle={earned(series)} icon={Library}>
        <p className="note badge-intro">
          A series is complete when you have seen all of its films <em>in our catalog</em>. The catalog has
          films up to 2017 and no TV shows, so anything newer is not counted. More series appear here once
          you have seen one of their films.
        </p>
        <Grid badges={series} open={open} onToggle={toggle} />
      </Card>
      <Card title="Viewing habits" subtitle={earned(habits)} icon={Armchair}>
        <Grid badges={habits} open={open} onToggle={toggle} />
      </Card>
    </div>
  );
}
