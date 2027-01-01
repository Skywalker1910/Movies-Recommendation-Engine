import React, { useState } from 'react';
import { Star } from 'lucide-react';

const WORDS = ['', 'Disliked it', 'Not great', 'It was fine', 'Liked it', 'Loved it'];

/** Five star buttons. `onRate` gets 1 to 5, or null when the current rating is tapped again. */
export default function StarRating({ value, onRate, disabled, size = 24 }) {
  const [preview, setPreview] = useState(0);
  const shown = preview || value || 0;
  return (
    <div className="stars" role="group" aria-label="Your rating" onMouseLeave={() => setPreview(0)}>
      {[1, 2, 3, 4, 5].map(stars => (
        <button key={stars} type="button" className={`star ${stars <= shown ? 'on' : ''}`}
          aria-label={`${stars} ${stars === 1 ? 'star' : 'stars'}: ${WORDS[stars]}`}
          aria-pressed={value === stars} disabled={disabled}
          onMouseEnter={() => setPreview(stars)}
          onClick={() => { setPreview(0); onRate(value === stars ? null : stars); }}>
          <Star size={size} fill={stars <= shown ? 'currentColor' : 'none'} />
        </button>
      ))}
      <span className="stars-word" aria-hidden="true">{WORDS[shown]}</span>
    </div>
  );
}
