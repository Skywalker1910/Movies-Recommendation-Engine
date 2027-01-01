import React, { useEffect, useMemo, useState } from 'react';
import { Check, Clapperboard, X } from 'lucide-react';
import { moviesAPI } from '../api/api';
import { MIN_FAVOURITES, MAX_FAVOURITES } from '../content/favourites';
import useMovieSearch from '../hooks/useMovieSearch';
import PosterImage from './PosterImage';
import { SearchInput } from './ui';

const SUGGESTIONS = 40;

function progressText(count) {
  if (count < MIN_FAVOURITES) return `${count} of ${MIN_FAVOURITES} chosen`;
  if (count < MAX_FAVOURITES) return `${count} chosen. Add up to ${MAX_FAVOURITES - count} more, or continue`;
  return `${count} chosen. That is the maximum`;
}

/** Search for films, or tap well-known ones, until there are 5 to 20. */
export default function FavouritePicker({ selected, onChange, genres = [] }) {
  const [query, setQuery] = useState('');
  const [popular, setPopular] = useState([]);
  const { results, searching } = useMovieSearch(query);
  const full = selected.length >= MAX_FAVOURITES;
  const searched = query.trim().length >= 2;

  useEffect(() => {
    let active = true;
    moviesAPI.trending(SUGGESTIONS)
      .then(response => { if (active) setPopular(response.data); })
      .catch(() => {}); // search still works
    return () => { active = false; };
  }, []);

  // Films in the genres picked a step earlier come first.
  const suggestions = useMemo(() => {
    const matches = film => (film.genres || []).filter(genre => genres.includes(genre)).length;
    return [...popular].sort((a, b) => matches(b) - matches(a));
  }, [popular, genres]);

  const isSelected = film => selected.some(other => other.id === film.id);
  const toggle = film => {
    if (isSelected(film)) onChange(selected.filter(other => other.id !== film.id));
    else if (!full) onChange([...selected, film]);
  };
  const films = searched ? results : suggestions;

  return (
    <div className="picker">
      <div className="picker-progress" role="status">
        <span>{progressText(selected.length)}</span>
        <span className="meter" aria-hidden="true">
          <span style={{ width: `${Math.min(selected.length / MIN_FAVOURITES, 1) * 100}%` }} />
        </span>
      </div>
      {selected.length > 0 && (
        <div className="picked">
          {selected.map(film => (
            <button key={film.id} type="button" onClick={() => toggle(film)}
              aria-label={`Remove ${film.title}`}>
              {film.title} <X size={12} />
            </button>
          ))}
        </div>
      )}
      <SearchInput label="Search films" placeholder="Search films…"
        value={query} onChange={event => setQuery(event.target.value)} />
      <div className="note-sm">
        {searching ? 'Searching…'
          : searched ? (results.length ? 'Search results' : 'No film found. Our catalog ends in 2017.')
            : films.length > 0 && 'Or tap some well-known films'}
      </div>
      <div className="picker-grid">
        {films.map(film => {
          const chosen = isSelected(film);
          return (
            <button key={film.id} type="button" aria-pressed={chosen} disabled={full && !chosen}
              className={`picker-film ${chosen ? 'selected' : ''}`} onClick={() => toggle(film)}
              title={film.title} aria-label={film.year ? `${film.title} (${film.year})` : film.title}>
              <PosterImage src={film.poster_thumb_url || film.poster_url} alt=""
                className="picker-poster" fallback={<span className="picker-poster card-poster-fallback"><Clapperboard size={22} strokeWidth={1.5} /></span>} />
              <span className="picker-title">{film.title}</span>
              <span className="picker-year">{film.year}</span>
              {chosen && <span className="picker-check"><Check size={14} /></span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}
