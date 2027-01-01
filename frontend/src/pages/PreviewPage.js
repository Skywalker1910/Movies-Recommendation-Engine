import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowLeft, Check, Clapperboard, SearchX, Sparkles, Star, UserPlus, X } from 'lucide-react';
import useMovieSearch from '../hooks/useMovieSearch';
import PosterImage from '../components/PosterImage';
import MovieCard from '../components/MovieCard';
import SkeletonCard from '../components/SkeletonCard';
import PublicHeader from '../components/PublicHeader';
import { Chips, EmptyState, SearchInput, Steps } from '../components/ui';
import { GENRES } from '../content/genres';
import axios from 'axios';

const BASE_URL = process.env.REACT_APP_API_URL ?? '';

const STEPS = ['Pick genres', 'Pick films', 'Your recommendations'];

// The preview endpoint accepts at most this many genres.
const MAX_GENRES = 6;

export default function PreviewPage() {
  const isEmbed = new URLSearchParams(window.location.search).get('embed') === 'true';
  const [step, setStep] = useState(0);

  const [genres, setGenres] = useState([]);
  const [movieSearch, setMovieSearch] = useState('');
  const [favMovies, setFavMovies] = useState([]);
  const { results: searchResults, searching } = useMovieSearch(movieSearch, { delay: 350, minLength: 1 });

  const [recs, setRecs] = useState([]);
  const [recsLoading, setRecsLoading] = useState(false);

  const toggleGenre = g =>
    setGenres(prev => prev.includes(g)
      ? prev.filter(x => x !== g)
      : [...prev, g].slice(0, MAX_GENRES));

  const toggleMovie = movie => {
    setFavMovies(prev => {
      const has = prev.some(m => m.id === movie.id);
      return has ? prev.filter(m => m.id !== movie.id) : [...prev, movie].slice(0, 5);
    });
  };

  const fetchRecs = async () => {
    setStep(2);
    setRecsLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/movies/preview`, {
        genres,
        movieIds: favMovies.map(m => m.id),
        n: 12,
      });
      setRecs(res.data);
    } catch (_) {
      setRecs([]);
    } finally {
      setRecsLoading(false);
    }
  };

  return (
    <div data-theme="public">
      {!isEmbed && <PublicHeader />}

      <main className={`preview page-enter ${isEmbed ? 'preview-embed' : ''}`}>
        <header className="preview-head">
          <p className="eyebrow"><Sparkles size={13} /> Live preview</p>
          <h1 className="heading">Try movie recommendations</h1>
          <p className="note">Pick your taste, get AI-powered picks. No account needed.</p>
        </header>

        <Steps labels={STEPS} step={step} />

        {/* Step 0: Genres */}
        {step === 0 && (
          <section className="panel panel-body preview-step">
            <div>
              <h2 className="section-title">What genres do you enjoy?</h2>
              <p className="note">Select up to {MAX_GENRES}. <strong className="tone-accent">{genres.length}/{MAX_GENRES}</strong></p>
            </div>
            <Chips label="Genres" options={GENRES} isSelected={g => genres.includes(g)} onToggle={toggleGenre}
              isDisabled={g => genres.length >= MAX_GENRES && !genres.includes(g)} />
            <div className="preview-nav">
              <button type="button" className="btn btn-primary" onClick={() => setStep(1)} disabled={genres.length === 0}>
                Next <ArrowRight size={16} />
              </button>
            </div>
          </section>
        )}

        {/* Step 1: Films */}
        {step === 1 && (
          <section className="panel panel-body preview-step">
            <div>
              <h2 className="section-title">Name some films you love</h2>
              <p className="note">Select up to 5 films. <strong className="tone-accent">{favMovies.length}/5</strong></p>
            </div>
            {favMovies.length > 0 && (
              <div className="picked">
                {favMovies.map(m => (
                  <button key={m.id} type="button" aria-label={`Remove ${m.title}`} onClick={() => toggleMovie(m)}>
                    {m.title} <X size={12} />
                  </button>
                ))}
              </div>
            )}
            <SearchInput label="Search films" placeholder="Search films…"
              value={movieSearch} onChange={e => setMovieSearch(e.target.value)} />
            {searching && <p className="note-sm" role="status">Searching…</p>}
            {searchResults.length > 0 && (
              <div className="pick-list">
                {searchResults.map(movie => {
                  const selected = favMovies.some(m => m.id === movie.id);
                  return (
                    <button key={movie.id} type="button" aria-pressed={selected} onClick={() => toggleMovie(movie)}>
                      <PosterImage src={movie.poster_url} alt="" className="film-list-poster"
                        fallback={<span className="film-list-poster card-poster-fallback"><Clapperboard size={15} /></span>} />
                      <span>
                        <strong>{movie.title}</strong>
                        <span className="card-meta">
                          {movie.vote_average > 0 && <span className="score"><Star size={12} fill="currentColor" /> {movie.vote_average.toFixed(1)}</span>}
                          {movie.year && <span>{movie.year}</span>}
                        </span>
                      </span>
                      {selected && <Check size={18} className="tone-accent" />}
                    </button>
                  );
                })}
              </div>
            )}
            <div className="preview-nav">
              <button type="button" className="btn btn-ghost" onClick={() => setStep(0)}>
                <ArrowLeft size={16} /> Back
              </button>
              <button type="button" className="btn btn-primary" onClick={fetchRecs} disabled={favMovies.length === 0}>
                Get recommendations <Sparkles size={16} />
              </button>
            </div>
          </section>
        )}

        {/* Step 2: Results */}
        {step === 2 && (
          <section className="panel panel-body preview-step">
            <h2 className="section-title"><Sparkles size={19} className="tone-gold" /> Recommended for you</h2>
            {recsLoading && (
              <div className="preview-grid" role="status" aria-label="Loading films">
                {Array.from({ length: 12 }, (_, index) => <SkeletonCard key={index} />)}
              </div>
            )}
            {!recsLoading && recs.length === 0 && (
              <EmptyState icon={SearchX} title="No recommendations found">Try different films.</EmptyState>
            )}
            {!recsLoading && recs.length > 0 && (
              <div className="preview-grid">
                {recs.map(m => <MovieCard key={m.id} movie={m} />)}
              </div>
            )}
            <div className="preview-nav">
              <button type="button" className="btn btn-ghost" onClick={() => { setStep(1); setRecs([]); }}>
                <ArrowLeft size={16} /> Change picks
              </button>
              {!isEmbed && (
                <Link to="/register" className="btn btn-primary">
                  <UserPlus size={16} /> Create account for full experience
                </Link>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
