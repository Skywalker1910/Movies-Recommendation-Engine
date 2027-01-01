import React from 'react';
import { Ticket } from 'lucide-react';

function Meter({ label, value, unit = '', children }) {
  return (
    <div className="taste-meter">
      <div className="taste-meter-head"><span>{label}</span><strong>{value}{unit}</strong></div>
      <div className="meter" aria-hidden="true"><span style={{ width: `${value}%` }} /></div>
      {children && <p>{children}</p>}
    </div>
  );
}

/** The taste card. Everything on it is a count over the user's films, and says so. */
export default function TasteCard({ card, name }) {
  const stats = [
    ['Films watched', card.filmsWatched], ['Hours watched', card.hoursWatched],
    ['Films you like', card.filmsLiked], ['Films rated', card.filmsRated],
  ];
  return (
    <section className="taste-card" aria-label="Taste card">
      <div className="taste-eyebrow"><Ticket size={14} /> {name ? `${name}'s taste card` : 'Taste card'}</div>
      <h2 className="taste-style">{card.ready ? card.style : 'Your card is taking shape'}</h2>
      {card.ready
        ? <ul className="taste-because">{card.because.map(line => <li key={line}>{line}</li>)}</ul>
        : (
          <p className="taste-because">
            {card.needed > 0
              ? `Add ${card.needed} more ${card.needed === 1 ? 'film' : 'films'} you have watched or like, and we will describe your style.`
              : 'We need a few more films with genres on record to describe your style.'}
          </p>
        )}
      <dl className="taste-stats">
        {stats.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value.toLocaleString()}</dd></div>
        ))}
      </dl>
      {card.ready && (
        <div className="taste-columns">
          <div>
            <h3>Your genres</h3>
            {card.genres.map(genre => <Meter key={genre.name} label={genre.name} value={genre.share} unit="%" />)}
            <p className="taste-foot">Share of your films in each genre. Most films have two or three, so these add up to more than 100%.</p>
          </div>
          <div>
            <h3>Your attributes</h3>
            {card.traits.map(trait => <Meter key={trait.key} label={trait.label} value={trait.value}>{trait.why}</Meter>)}
          </div>
        </div>
      )}
      <p className="taste-foot">
        Based on {card.basedOn} {card.basedOn === 1 ? 'film' : 'films'}. Films count as watched if you marked, rated or chose
        them as favourites, once each. For your genres, films you like count double and films you rated 1 or 2 stars are left out.
        {card.filmsWithoutRuntime > 0 && ` ${card.filmsWithoutRuntime} of your films have no running time on record and add no hours.`}
      </p>
    </section>
  );
}
