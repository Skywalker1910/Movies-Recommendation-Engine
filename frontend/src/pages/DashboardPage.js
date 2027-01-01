import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Sparkles, Play, Star, ChevronLeft, ChevronRight, Pause } from 'lucide-react';
import Navbar from '../components/Navbar';
import MovieCard from '../components/MovieCard';
import { SkeletonRow } from '../components/SkeletonCard';
import { moviesAPI } from '../api/api';
import { useAuth } from '../context/AuthContext';

const SECTIONS = [
  { section: 'recommended', title: 'Recommended for You',  accent: true },
  { section: 'favorites',   title: 'Based on Your Favourites', accent: false },
  { section: 'trending',    title: 'Trending Now',          accent: false },
];
const HERO_LIMIT = 7;
const HERO_INTERVAL_MS = 7000;

function useRecs(section) {
  const [data, setData]   = useState([]);
  const [loading, setLoading] = useState(true);
  // A finished quick round changes what we would recommend, so ask again.
  const [round, setRound] = useState(0);
  useEffect(() => {
    const onChange = () => setRound(value => value + 1);
    window.addEventListener('taste-changed', onChange);
    return () => window.removeEventListener('taste-changed', onChange);
  }, []);
  useEffect(() => {
    let active = true;
    moviesAPI.recommendations(section, 20)
      .then(r => { if (active) setData(r.data); })
      .catch(() => { if (active) setData([]); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [section, round]);
  return { data, loading };
}

function RecSection({ section, title, accent, results: { data, loading } }) {
  return (
    <div className="section">
      <div className="section-hdr">
        <h2 className="section-title">
          {accent ? <><Sparkles size={16} style={{ verticalAlign: 'text-bottom' }} /> {title}</> : title}
        </h2>
      </div>
      {loading
        ? <SkeletonRow count={7} />
        : data.length === 0
          ? <p style={{ color: 'var(--text-2)', fontSize: 14 }}>Nothing to show yet — add some favourite films to your profile.</p>
          : <div className="scroll-row">
              {data.map((m, index) => <MovieCard key={m.id} movie={m} surface={section} position={index} />)}
            </div>
      }
    </div>
  );
}

export default function DashboardPage() {
  const navigate    = useNavigate();
  const { user }    = useAuth();
  const recommended = useRecs('recommended');
  const favorites = useRecs('favorites');
  const trending = useRecs('trending');
  const [failedArtwork, setFailedArtwork] = useState([]);
  const [heroIndex, setHeroIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [focusWithin, setFocusWithin] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);
  const heroMovies = recommended.data
    .filter(movie => movie.backdrop_url || movie.poster_url)
    .slice(0, HERO_LIMIT);
  const fallbackHero = trending.data.find(movie => movie.backdrop_url || movie.poster_url) || trending.data[0];
  const slides = heroMovies.length ? heroMovies : [recommended.data[0] || fallbackHero].filter(Boolean);
  const featured = slides[heroIndex % slides.length] || null;
  const artwork = [featured?.backdrop_url, featured?.poster_url]
    .find(url => url && !failedArtwork.includes(url));

  useEffect(() => {
    if (!window.matchMedia) return;
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
    const updatePreference = () => setReducedMotion(preference.matches);
    updatePreference();
    preference.addEventListener('change', updatePreference);
    return () => preference.removeEventListener('change', updatePreference);
  }, []);

  useEffect(() => {
    if (slides.length < 2 || paused || hovered || focusWithin || reducedMotion) return;
    const timer = window.setInterval(() => setHeroIndex(index => (index + 1) % slides.length), HERO_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [slides.length, heroIndex, paused, hovered, focusWithin, reducedMotion]);

  useEffect(() => { setFailedArtwork([]); }, [featured?.id]);

  return (
    <div className="dashboard page-enter">
      <Navbar />

      {/* ── Hero banner ── */}
      <div className="hero" onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
        onFocusCapture={() => setFocusWithin(true)}
        onBlurCapture={event => { if (!event.currentTarget.contains(event.relatedTarget)) setFocusWithin(false); }}>
        {artwork && <img className={`hero-art ${artwork === featured?.backdrop_url ? 'hero-art-backdrop' : 'hero-art-poster'}`}
          key={`${featured.id}-${artwork}`} src={artwork} alt="" onError={() => setFailedArtwork(previous => [...previous, artwork])} />}
        <div className="hero-grad" />
        <div className="hero-content" key={featured?.id || 'empty'}>
          <div className="hero-badge">{recommended.data.length ? 'Picked for You' : 'Featured Film'}</div>
          <h1 className="hero-title">{featured?.title ?? 'Your personalised cinema'}</h1>
          <div className="hero-meta">
            {featured?.year   && <span>{featured.year}</span>}
            {featured?.vote_average > 0 && <span><Star size={14} /> {featured.vote_average.toFixed(1)}</span>}
            {featured?.genres?.[0] && <span>{featured.genres[0]}</span>}
          </div>
          {featured?.overview && <p className="hero-overview">{featured.overview}</p>}
          <div className="hero-actions">
            {featured && (
              <button className="btn btn-primary" onClick={() => navigate(
                `/movie/${featured.id}`, { state: { surface: 'hero', position: heroIndex % slides.length } },
              )}>
                <Play size={14} /> More Info
              </button>
            )}
            <button className="btn btn-secondary" onClick={() => navigate('/profile')}>
              My Preferences
            </button>
          </div>
        </div>
        {slides.length > 1 && <div className="hero-controls" aria-label="Featured recommendations">
          <button className="hero-control-button" type="button" aria-label="Previous featured movie"
            onClick={() => setHeroIndex(index => (index - 1 + slides.length) % slides.length)}><ChevronLeft size={19} /></button>
          <div className="hero-indicators">
            {slides.map((movie, index) => <button key={movie.id} type="button"
              className={`hero-indicator ${index === heroIndex % slides.length ? 'active' : ''}`}
              aria-label={`Show ${movie.title}`} aria-current={index === heroIndex % slides.length ? 'true' : undefined}
              onClick={() => setHeroIndex(index)} />)}
          </div>
          <button className="hero-control-button" type="button" aria-label="Next featured movie"
            onClick={() => setHeroIndex(index => (index + 1) % slides.length)}><ChevronRight size={19} /></button>
          <button className={`hero-control-button ${paused ? 'active' : ''}`} type="button"
            aria-label={paused ? 'Resume automatic rotation' : 'Pause automatic rotation'}
            aria-pressed={paused} onClick={() => setPaused(value => !value)}>{paused ? <Play size={16} /> : <Pause size={16} />}</button>
        </div>}
      </div>

      {/* ── Recommendation rows ── */}
      <div className="dash-content">
        {user?.firstName && (
          <h2 style={{ fontSize: 15, color: 'var(--text-2)', marginBottom: 32 }}>
            Welcome back, <strong style={{ color: 'var(--text)' }}>{user.firstName}</strong>
          </h2>
        )}
        {SECTIONS.map(s => <RecSection key={s.section} {...s}
          results={{ recommended, favorites, trending }[s.section]} />)}
      </div>
    </div>
  );
}
