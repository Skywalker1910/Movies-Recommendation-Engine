import React, { useEffect, useState } from 'react';
import { useLocation, useParams, useNavigate } from 'react-router-dom';
import {
  AlignLeft, ArrowLeft, Calendar, Clapperboard, Clock, Megaphone, SearchX, Sparkles, Star,
  ThumbsUp, Users,
} from 'lucide-react';
import AppShell from '../components/AppShell';
import FilmActions from '../components/FilmActions';
import FilmRow from '../components/FilmRow';
import { fallbackGradient } from '../components/MovieCard';
import PosterImage from '../components/PosterImage';
import { Card, EmptyState } from '../components/ui';
import { moviesAPI, tasteAPI } from '../api/api';

export default function MovieDetailsPage() {
  const { id }      = useParams();
  const navigate    = useNavigate();
  const location    = useLocation();
  // Set when the film was opened from one of our lists, see MovieCard.
  const { surface, position, recorded } = location.state || {};

  const [movie, setMovie]     = useState(null);
  const [similar, setSimilar] = useState([]);
  const [simLoading, setSimLoading] = useState(true);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    window.scrollTo(0, 0);
    setLoading(true);
    setSimLoading(true);

    moviesAPI.getById(id)
      .then(r => setMovie(r.data))
      .catch(() => setMovie(null))
      .finally(() => setLoading(false));

    moviesAPI.similar(id, 12)
      .then(r => setSimilar(r.data))
      .catch(() => setSimilar([]))
      .finally(() => setSimLoading(false));
  }, [id]);

  useEffect(() => {
    if (!surface || recorded) return;
    tasteAPI.opened(Number(id), { surface, position }).catch(() => {});
    // The browser keeps this state on reload, which is not a second opening.
    navigate(location.pathname, { replace: true, state: { surface, position, recorded: true } });
  }, [id, surface, position, recorded, location.pathname, navigate]);

  if (loading) return (
    <AppShell theme="film"><div className="film-hero skeleton" role="status" aria-label="Loading film" /></AppShell>
  );

  if (!movie) return (
    <AppShell theme="film">
      <div className="panel">
        <EmptyState icon={SearchX} title="Movie not found" as="h1" action={(
          <button type="button" className="btn btn-secondary" onClick={() => navigate(-1)}><ArrowLeft size={16} /> Go back</button>
        )} />
      </div>
    </AppShell>
  );

  return (
    <AppShell theme="film">
      <section className="film-hero" aria-label={movie.title}>
        <PosterImage src={movie.backdrop_url} alt="" className="film-hero-art" loading="eager" fallback={(
          <PosterImage src={movie.poster_url} alt="" className="film-hero-art soft" loading="eager"
            fallback={<div className="film-hero-art" style={{ background: fallbackGradient(movie) }} />} />
        )} />
        <div className="film-hero-grad" />
        <div className="film-hero-body">
          <PosterImage
            src={movie.poster_url}
            alt={`${movie.title} poster`}
            className="film-poster"
            loading="eager"
            fallback={(
              <div className="film-poster card-poster-fallback" style={{ background: fallbackGradient(movie) }}
                role="img" aria-label={`${movie.title} poster unavailable`}>
                <Clapperboard size={34} strokeWidth={1.4} />
              </div>
            )}
          />
          <div>
            <h1>{movie.title}</h1>
            {movie.tagline && <p className="film-tagline">{movie.tagline}</p>}
            <div className="facts">
              {movie.vote_average > 0 && <span className="score"><Star size={14} fill="currentColor" /> {movie.vote_average.toFixed(1)}</span>}
              {movie.year        && <span><Calendar size={14} /> {movie.year}</span>}
              {movie.runtime     && <span><Clock size={14} /> {movie.runtime} min</span>}
              {movie.vote_count  > 0 && <span><Users size={14} /> {movie.vote_count.toLocaleString()} ratings</span>}
            </div>
            {movie.genres?.length > 0 && (
              <ul className="chips" aria-label="Genres">
                {movie.genres.map(genre => <li key={genre} className="pill">{genre}</li>)}
              </ul>
            )}
          </div>
        </div>
      </section>

      <div className="cols film-body">
        <Card title="About the film" icon={AlignLeft}>
          <p className="film-overview">{movie.overview || 'We have no description of this film.'}</p>
          {(movie.director || movie.cast?.length > 0) && (
            <dl className="film-people">
              {movie.director && (
                <div><dt><Megaphone size={14} /> Director</dt><dd><span className="pill">{movie.director}</span></dd></div>
              )}
              {movie.cast?.length > 0 && (
                <div><dt><Users size={14} /> Cast</dt><dd>{movie.cast.map(name => <span key={name} className="pill">{name}</span>)}</dd></div>
              )}
            </dl>
          )}
        </Card>
        <Card title="Your take" icon={ThumbsUp}>
          <FilmActions movieId={Number(id)} where={{ surface, position }} />
        </Card>
      </div>

      <FilmRow title="Similar films" icon={Sparkles} tone="gold" surface="similar" films={similar} loading={simLoading}
        empty={<p className="note">No similar films found.</p>} />
    </AppShell>
  );
}
