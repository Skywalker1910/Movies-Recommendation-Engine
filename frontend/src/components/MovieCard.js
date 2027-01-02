import React from 'react';
import { Link } from 'react-router-dom';
import { Clapperboard, Star } from 'lucide-react';
import PosterImage from './PosterImage';

// Hue and saturation of the card shown when a film has no poster.
const GENRE_COLORS = {
  Action: [0, 70], Adventure: [30, 65], Animation: [180, 60], Comedy: [50, 55],
  Crime: [260, 40], Documentary: [200, 50], Drama: [220, 45], Family: [140, 55],
  Fantasy: [280, 60], History: [35, 45], Horror: [0, 35], Music: [310, 55],
  Mystery: [270, 50], Romance: [340, 55], 'Science Fiction': [200, 60],
  Thriller: [240, 45], War: [15, 40], Western: [25, 50],
};

export function fallbackGradient(movie) {
  const [hue, saturation] = GENRE_COLORS[movie.genres?.[0]] || [220, 40];
  return `linear-gradient(160deg, hsl(${hue},${saturation - 15}%,22%) 0%, hsl(${hue + 30},${saturation - 20}%,9%) 100%)`;
}

/** `surface` and `position` name the list this card is in; the film page passes them on. */
export default function MovieCard({ movie, surface, position }) {
  if (!movie) return null;
  return (
    <Link className="card" to={`/movie/${movie.id}`} state={surface ? { surface, position } : undefined}>
      <div className="card-art">
        <PosterImage src={movie.poster_thumb_url || movie.poster_url} alt="" className="card-poster"
          fallback={(
            <div className="card-poster card-poster-fallback" style={{ background: fallbackGradient(movie) }}>
              <Clapperboard size={34} strokeWidth={1.4} />
            </div>
          )} />
        {movie.genres?.length > 0 && (
          <div className="card-tags" aria-hidden="true">
            {movie.genres.slice(0, 2).map(genre => <span key={genre}>{genre}</span>)}
          </div>
        )}
      </div>
      <div className="card-title">{movie.title}</div>
      <div className="card-meta">
        {movie.vote_average > 0 && (
          <span className="score"><Star size={12} fill="currentColor" /> {movie.vote_average.toFixed(1)}</span>
        )}
        {movie.year && <span>{movie.year}</span>}
      </div>
      {movie.reason && <div className="card-reason">{movie.reason}</div>}
    </Link>
  );
}
