import React, { useEffect, useState } from 'react';
import { Ban, Bookmark, Check, Eye, Heart, Star } from 'lucide-react';
import { tasteAPI, userAPI } from '../api/api';
import { useAuth } from '../context/AuthContext';
import { announceBadges } from './BadgeToast';
import StarRating from './StarRating';

const NOTHING_SAID = { liked: false, rating: null, notInterested: false, favorite: false };

/** Watched, like, rating and "not interested" for one film. `where` is the list it was opened from. */
export default function FilmActions({ movieId, where }) {
  const { user, refreshUser } = useAuth();
  const [state, setState] = useState(NOTHING_SAID);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const watched = Boolean(user?.watchedMovies?.includes(movieId));

  useEffect(() => {
    let active = true;
    setState(NOTHING_SAID);
    setMessage('');
    tasteAPI.feedback(movieId)
      .then(response => { if (active) setState(response.data); })
      .catch(() => {});
    return () => { active = false; };
  }, [movieId]);

  useEffect(() => {
    if (!message) return undefined;
    const timer = setTimeout(() => setMessage(''), 4000);
    return () => clearTimeout(timer);
  }, [message]);

  const run = async request => {
    setBusy(true);
    try {
      const { data } = await request();
      announceBadges(data.newBadges);
      await refreshUser();
      return data;
    } catch (error) {
      setMessage(error.response?.data?.error || 'Could not save that. Please try again.');
      return null;
    } finally {
      setBusy(false);
    }
  };

  const say = async (change, done) => {
    const data = await run(() => tasteAPI.setFeedback(movieId, { ...change, ...where }));
    if (data) { setState(data); setMessage(done); }
  };

  const toggleWatched = async () => {
    const data = await run(() => (watched
      ? userAPI.removeWatched(movieId) : userAPI.markWatched(movieId, where)));
    if (!data) return;
    // Taking a film off the watched list also removes its rating.
    if (watched) setState(previous => ({ ...previous, rating: null }));
    setMessage(watched ? 'Removed from watched' : 'Marked as watched');
  };

  return (
    <div>
      <div className="film-buttons">
        <button type="button" className={`btn ${watched ? 'btn-secondary' : 'btn-primary'}`} disabled={busy}
          onClick={toggleWatched}>
          {watched ? <><Check size={16} /> Watched — Remove</> : <><Eye size={16} /> Mark as watched</>}
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy} aria-pressed={state.liked}
          onClick={() => say({ liked: !state.liked },
            state.liked ? 'Like removed' : 'Liked. You will see more films like this')}>
          <Heart size={16} fill={state.liked ? 'currentColor' : 'none'} /> {state.liked ? 'Liked' : 'Like'}
        </button>
        <button type="button" className="btn btn-ghost" disabled={busy} aria-pressed={state.notInterested}
          onClick={() => say({ notInterested: !state.notInterested },
            state.notInterested ? 'It may be recommended again' : 'It will not be recommended again')}>
          <Ban size={16} /> {state.notInterested ? 'Not interested — Undo' : 'Not interested'}
        </button>
      </div>
      <div className="film-rating">
        <span><Star size={14} /> Your rating</span>
        <StarRating value={state.rating} disabled={busy}
          onRate={rating => say({ rating }, rating === null ? 'Rating removed'
            : rating <= 2 ? 'Rated. It will not count as a film you like' : 'Rated and marked as watched')} />
      </div>
      <p className="film-note note" role="status">{message}</p>
      {state.favorite && <p className="pill"><Bookmark size={12} /> One of your favourites</p>}
    </div>
  );
}
