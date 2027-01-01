import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Ban, Check, Clapperboard, Eye, EyeOff, Play, X, Zap } from 'lucide-react';
import { tasteAPI } from '../api/api';
import { useAuth } from '../context/AuthContext';
import { announceBadges } from './BadgeToast';
import PosterImage from './PosterImage';
import StarRating from './StarRating';

// An automatic round is offered at a random moment after the app opens. The
// server decides whether one is due at all.
const WAIT_SECONDS = [25, 75];
const TRY_AGAIN_SECONDS = 20;
// Buttons change place between steps. Without this pause, the second half of a
// double click on "Seen it" would land on a star and record a low rating.
const SETTLE_MS = 350;
const PAGES = /^\/(dashboard|movie\/)/;

const settle = () => new Promise(resolve => { setTimeout(resolve, SETTLE_MS); });
const between = ([low, high]) => (low + Math.random() * (high - low)) * 1000;

/** Start a round now, from anywhere in the app. */
export const requestRound = () => window.dispatchEvent(new Event('round-requested'));

function Film({ film }) {
  return (
    <span className="round-film">
      <PosterImage src={film.poster_thumb_url || film.poster_url} alt="" className="round-poster" loading="eager"
        fallback={<span className="round-poster card-poster-fallback" aria-hidden="true"><Clapperboard size={22} strokeWidth={1.5} /></span>} />
      <span>
        <strong>{film.title}</strong>
        <small>{[film.year, film.genres?.slice(0, 2).join(', ')].filter(Boolean).join(' · ')}</small>
        {film.director && <small>By {film.director}</small>}
      </span>
    </span>
  );
}

/**
 * Quick rounds: a small card in the corner that never covers or blocks the page.
 * Any failure to get one is silent, because nothing in the app depends on it.
 */
export default function SurveyPrompt() {
  const { user, refreshUser } = useAuth();
  const { pathname } = useLocation();
  const userId = user?.id;
  const [survey, setSurvey] = useState(null);
  const [stage, setStage] = useState(null); // null, invite, question, rating, done or message
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const latest = useRef({});
  latest.current = { pathname, stage };

  const show = useCallback((next, firstStage) => {
    setSurvey(next); setIndex(0); setAnswers([]); setMessage(''); setStage(firstStage);
  }, []);

  const begin = useCallback(async next => {
    setBusy(true);
    try {
      await tasteAPI.startSurvey(next.id);
      show(next, 'question');
    } catch (_) { setStage(null); } finally { setBusy(false); }
  }, [show]);

  // Offer a round once per visit, at a random moment.
  useEffect(() => {
    setStage(null);
    if (!userId) return undefined;
    let active = true;
    let timer;
    const attempt = async () => {
      if (latest.current.stage) return; // the user started one in the meantime
      if (document.hidden || !PAGES.test(latest.current.pathname)) {
        timer = setTimeout(attempt, TRY_AGAIN_SECONDS * 1000);
        return;
      }
      try {
        const { data } = await tasteAPI.nextSurvey(false);
        if (!active || latest.current.stage) return;
        if (data.survey) show(data.survey, 'invite');
        else if (data.retryAfterSeconds) timer = setTimeout(attempt, (data.retryAfterSeconds + 5) * 1000);
      } catch (_) { /* no round this time */ }
    };
    timer = setTimeout(attempt, between(WAIT_SECONDS));
    return () => { active = false; clearTimeout(timer); };
  }, [userId, show]);

  // Or start one on request.
  useEffect(() => {
    if (!userId) return undefined;
    const onRequest = async () => {
      if (latest.current.stage && !['message', 'done'].includes(latest.current.stage)) return;
      setMessage('Choosing five films…'); setStage('message');
      try {
        const { data } = await tasteAPI.nextSurvey(true);
        if (data.survey) await begin(data.survey);
        else {
          setMessage(data.retryAfterSeconds
            ? 'The recommender is still starting up. Please try again in a minute.'
            : 'No more rounds for today. Come back tomorrow.');
        }
      } catch (error) {
        setMessage(error.response?.data?.error || 'Could not start a round. Please try again.');
      }
    };
    window.addEventListener('round-requested', onRequest);
    return () => window.removeEventListener('round-requested', onRequest);
  }, [userId, begin]);

  if (!userId || !stage) return null;

  const finish = () => { refreshUser(); window.dispatchEvent(new Event('taste-changed')); };

  const close = () => {
    if (survey && ['invite', 'question', 'rating'].includes(stage)) {
      tasteAPI.dismissSurvey(survey.id).catch(() => {});
      if (answers.length) finish();
    }
    setStage(null); setSurvey(null);
  };

  const stopAsking = () => { tasteAPI.setSurveys(false).catch(() => {}); close(); };

  const answer = async (response, rating = null) => {
    setBusy(true); setMessage('');
    try {
      const [{ data }] = await Promise.all([
        tasteAPI.answerSurvey(survey.id, { position: index, response, rating }), settle(),
      ]);
      announceBadges(data.newBadges);
      setAnswers([...answers, { response, rating }]);
      if (index + 1 < survey.items.length) { setIndex(index + 1); setStage('question'); }
      else { setStage('done'); finish(); }
    } catch (error) {
      setMessage(error.response?.data?.error || 'Could not save that. Please try again.');
    } finally { setBusy(false); }
  };

  const askRating = async () => {
    setStage('rating'); setBusy(true);
    await settle();
    setBusy(false);
  };

  const item = survey?.items[index];
  const asking = stage === 'question' || stage === 'rating';
  const rated = answers.filter(entry => entry.rating).length;

  return (
    <aside className="round material-panel" aria-label="Quick round" data-theme="taste"
      onKeyDown={event => { if (event.key === 'Escape') close(); }}>
      <div className="round-head">
        <Zap size={18} className="tone-gold" />
        <strong>{stage === 'message' ? 'Quick round' : stage === 'done' ? 'Thanks for playing' : survey.title}</strong>
        <button type="button" className="icon-btn" aria-label="Close this round" onClick={close}><X size={16} /></button>
      </div>

      {stage === 'message' && <p role="status">{message}</p>}

      {stage === 'invite' && (
        <div role="status">
          <p>{survey.intro}</p>
          <p className="note-sm">Five questions, about half a minute. Your answers tune your recommendations.</p>
          <div className="round-actions">
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => begin(survey)}><Play size={14} /> Play</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={close}>Not now</button>
            <button type="button" className="btn-link" onClick={stopAsking}>Do not ask again</button>
          </div>
        </div>
      )}

      {asking && (
        <div className="steps" role="img" aria-label={`Question ${index + 1} of ${survey.items.length}`}>
          {survey.items.map((entry, i) => <span key={entry.position} className={i <= index ? 'on' : ''} />)}
        </div>
      )}

      {asking && !item.other && (
        <>
          <Film film={item.film} />
          {item.extra && <p className="note-sm">A wildcard, picked to match your taste.</p>}
          {stage === 'question' ? (
            <div className="round-actions" role="group" aria-label={`Have you seen ${item.film.title}?`}>
              <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={askRating}><Eye size={14} /> Seen it</button>
              <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => answer('not_seen')}><EyeOff size={14} /> Not seen</button>
              <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => answer('not_interested')}><Ban size={14} /> Not interested</button>
              <button type="button" className="btn-link" disabled={busy} onClick={() => answer('skipped')}>Skip</button>
            </div>
          ) : (
            <div className="round-rating">
              <p>How was it?</p>
              <StarRating value={null} disabled={busy} onRate={stars => answer('seen', stars)} />
              <button type="button" className="btn-link" disabled={busy} onClick={() => answer('seen')}>Seen it, but no rating</button>
            </div>
          )}
        </>
      )}

      {asking && item.other && (
        <>
          <p className="round-ask">Which did you prefer?</p>
          <div className="round-pair" role="group" aria-label="Which did you prefer?">
            <button type="button" disabled={busy} onClick={() => answer('first')}><Film film={item.film} /></button>
            <button type="button" disabled={busy} onClick={() => answer('second')}><Film film={item.other} /></button>
          </div>
          <div className="round-actions">
            <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => answer('tie')}>Equally good</button>
            <button type="button" className="btn-link" disabled={busy} onClick={() => answer('skipped')}>Skip</button>
          </div>
        </>
      )}
      {asking && message && <p className="round-error" role="alert">{message}</p>}

      {stage === 'done' && (
        <div role="status">
          <p>
            {rated > 0 && `${rated} ${rated === 1 ? 'film' : 'films'} rated. `}
            Your recommendations take your answers into account from now on.
          </p>
          <div className="round-actions">
            <button type="button" className="btn btn-primary btn-sm" onClick={close}><Check size={14} /> Done</button>
          </div>
        </div>
      )}
    </aside>
  );
}
