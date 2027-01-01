import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Calendar, ChevronLeft, ChevronRight, Clapperboard, Flame, Heart, Info, Pause, Play,
  SlidersHorizontal, Sparkles, Star, Tag,
} from 'lucide-react';
import AppShell from '../components/AppShell';
import FilmRow from '../components/FilmRow';
import { EmptyState } from '../components/ui';
import { moviesAPI } from '../api/api';

const SECTIONS = [
  { section: 'recommended', title: 'Recommended for you', icon: Sparkles, tone: 'gold' },
  { section: 'favorites', title: 'Based on your favourites', icon: Heart, tone: 'red' },
  { section: 'trending', title: 'Trending now', icon: Flame, tone: 'orange' },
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

export default function DashboardPage() {
  const navigate = useNavigate();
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

  const empty = (
    <div className="panel">
      <EmptyState icon={Clapperboard} title="Nothing to show yet"
        action={<Link to="/profile#films" className="btn btn-secondary btn-sm">Add favourite films</Link>}>
        Add some favourite films to your profile and this row fills up.
      </EmptyState>
    </div>
  );

  return (
    <AppShell theme="home">
      {/* ── Featured films ── */}
      <section className="hero" aria-label="Featured films"
        onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
        onFocusCapture={() => setFocusWithin(true)}
        onBlurCapture={event => { if (!event.currentTarget.contains(event.relatedTarget)) setFocusWithin(false); }}>
        {artwork && <img className={`hero-art ${artwork === featured?.backdrop_url ? 'hero-art-backdrop' : 'hero-art-poster'}`}
          key={`${featured.id}-${artwork}`} src={artwork} alt="" onError={() => setFailedArtwork(previous => [...previous, artwork])} />}
        <div className="hero-grad" />
        <div className="hero-content" key={featured?.id || 'empty'}>
          <p className="eyebrow"><Sparkles size={13} /> {recommended.data.length ? 'Picked for you' : 'Featured film'}</p>
          <h1 className="hero-title">{featured?.title ?? 'Your personalised cinema'}</h1>
          <div className="facts">
            {featured?.vote_average > 0 && <span className="score"><Star size={14} fill="currentColor" /> {featured.vote_average.toFixed(1)}</span>}
            {featured?.year   && <span><Calendar size={14} /> {featured.year}</span>}
            {featured?.genres?.[0] && <span><Tag size={14} /> {featured.genres[0]}</span>}
          </div>
          {featured?.overview && <p className="hero-overview">{featured.overview}</p>}
          <div className="hero-actions">
            {featured && (
              <button type="button" className="btn btn-primary" onClick={() => navigate(
                `/movie/${featured.id}`, { state: { surface: 'hero', position: heroIndex % slides.length } },
              )}>
                <Info size={16} /> More info
              </button>
            )}
            <button type="button" className="btn btn-secondary" onClick={() => navigate('/profile#settings')}>
              <SlidersHorizontal size={16} /> My preferences
            </button>
          </div>
        </div>
        {slides.length > 1 && <div className="hero-controls material" role="group" aria-label="Featured recommendations">
          <button className="icon-btn" type="button" aria-label="Previous featured movie"
            onClick={() => setHeroIndex(index => (index - 1 + slides.length) % slides.length)}><ChevronLeft size={18} /></button>
          <div className="hero-indicators">
            {slides.map((movie, index) => <button key={movie.id} type="button"
              className={`hero-indicator ${index === heroIndex % slides.length ? 'active' : ''}`}
              aria-label={`Show ${movie.title}`} aria-current={index === heroIndex % slides.length ? 'true' : undefined}
              onClick={() => setHeroIndex(index)} />)}
          </div>
          <button className="icon-btn" type="button" aria-label="Next featured movie"
            onClick={() => setHeroIndex(index => (index + 1) % slides.length)}><ChevronRight size={18} /></button>
          <button className="icon-btn" type="button"
            aria-label={paused ? 'Resume automatic rotation' : 'Pause automatic rotation'}
            aria-pressed={paused} onClick={() => setPaused(value => !value)}>{paused ? <Play size={14} fill="currentColor" /> : <Pause size={14} fill="currentColor" />}</button>
        </div>}
      </section>

      {SECTIONS.map(({ section, ...row }) => {
        const { data, loading } = { recommended, favorites, trending }[section];
        return <FilmRow key={section} {...row} surface={section} films={data} loading={loading} empty={empty} />;
      })}
    </AppShell>
  );
}
