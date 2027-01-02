import React from 'react';
import {
  Clock, Eye, Gem, Globe, Heart, History, Hourglass, LayoutGrid, Layers, Star, Ticket,
} from 'lucide-react';
import { Stat } from './ui';

// One icon per attribute the server sends, see _traits in backend/app/taste.py.
const TRAIT_ICONS = {
  range: LayoutGrid, series: Layers, throwback: History, world: Globe, deep: Gem,
  stamina: Hourglass, generosity: Star,
};

function Meter({ label, value, unit = '', icon: Icon, children }) {
  return (
    <div className="taste-meter">
      <div><span>{Icon && <Icon size={14} />}{label}</span><strong>{value}{unit}</strong></div>
      <div className="meter" aria-hidden="true"><span style={{ width: `${value}%` }} /></div>
      {children && <p>{children}</p>}
    </div>
  );
}

/** The taste card. Everything on it is a count over the user's films, and says so. */
export default function TasteCard({ card, name }) {
  return (
    <section className="taste-card" aria-label="Taste card">
      <div className="taste-main">
        <p className="eyebrow"><Ticket size={14} /> {name ? `${name}'s taste card` : 'Taste card'}</p>
        <h2>{card.ready ? card.style : 'Your card is taking shape'}</h2>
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
          <Stat label="Films watched" value={card.filmsWatched.toLocaleString()} icon={Eye} tone="teal" />
          <Stat label="Hours watched" value={card.hoursWatched.toLocaleString()} icon={Clock} tone="blue" />
          <Stat label="Films you like" value={card.filmsLiked.toLocaleString()} icon={Heart} tone="red" />
          <Stat label="Films rated" value={card.filmsRated.toLocaleString()} icon={Star} tone="gold" />
        </dl>
      </div>
      {card.ready && (
        <>
          <div className="taste-part">
            <h3>Your genres</h3>
            {card.genres.map(genre => <Meter key={genre.name} label={genre.name} value={genre.share} unit="%" />)}
            <p className="note-sm">Share of your films in each genre. Most films have two or three, so these add up to more than 100%.</p>
          </div>
          <div className="taste-part">
            <h3>Your attributes</h3>
            {card.traits.map(trait => (
              <Meter key={trait.key} label={trait.label} value={trait.value} icon={TRAIT_ICONS[trait.key]}>{trait.why}</Meter>
            ))}
          </div>
        </>
      )}
      <p className="taste-foot note-sm">
        Based on {card.basedOn} {card.basedOn === 1 ? 'film' : 'films'}. Films count as watched if you marked, rated or chose
        them as favourites, once each. For your genres, films you like count double and films you rated 1 or 2 stars are left out.
        {card.filmsWithoutRuntime > 0 && ` ${card.filmsWithoutRuntime} of your films have no running time on record and add no hours.`}
      </p>
    </section>
  );
}
