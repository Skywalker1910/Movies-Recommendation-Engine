import React, { useEffect, useState } from 'react';
import { tasteAPI } from '../api/api';
import Badges from './Badges';
import TasteCard from './TasteCard';
import { requestRound } from './SurveyPrompt';

function QuickRounds({ enabled, onChange }) {
  const [error, setError] = useState('');
  const change = async event => {
    const wanted = event.target.checked;
    setError('');
    onChange(wanted);
    try { await tasteAPI.setSurveys(wanted); } catch (_) {
      onChange(!wanted);
      setError('Could not save that. Please try again.');
    }
  };
  return (
    <div className="profile-section">
      <div className="profile-section-title">Quick Rounds</div>
      <p className="profile-note">
        Five short questions about films. Your answers tune your recommendations and count towards your badges.
      </p>
      <label className="check-row">
        <input type="checkbox" checked={enabled} onChange={change} />
        <span>
          <strong>Offer me a round now and then</strong>
          <small>At most about once a day, in a corner of the page. You can always close it.</small>
        </span>
      </label>
      {error && <div className="error-banner">{error}</div>}
      <div className="profile-action">
        <button type="button" className="btn btn-primary btn-sm" onClick={requestRound}>Play a round now</button>
      </div>
    </div>
  );
}

function StoredData({ onErased }) {
  const [asking, setAsking] = useState(false);
  const [message, setMessage] = useState('');
  const erase = async () => {
    try {
      await tasteAPI.erase();
      setMessage('Deleted.');
      onErased();
    } catch (error) {
      setMessage(error.response?.data?.error || 'Could not delete. Please try again.');
    }
    setAsking(false);
  };
  return (
    <div className="profile-section">
      <div className="profile-section-title">What We Store About Your Taste</div>
      <ul className="plain-list">
        <li>The favourites, genres and languages you chose, and the films you marked as watched.</li>
        <li>Films you liked, rated or marked as not interesting, and when.</li>
        <li>Your answers in quick rounds: which films we showed, in what order, why we picked them, what you answered and when.</li>
        <li>The lists of recommendations you were shown (the latest 300) and the films you opened from them.</li>
        <li>The badges you earned.</li>
      </ul>
      <p className="profile-note">
        We use this for your recommendations, for this page, and to check and improve the recommender. We do
        not use it to guess your age, gender or anything else about you as a person. If your account is
        deleted, all of it goes too.
      </p>
      <div className="profile-action">
        {message && <span className="profile-note" role="status">{message}</span>}
        {asking ? (
          <>
            <span className="profile-note">Delete likes, ratings, answers, activity and badges? Favourites and watched films stay, and so do badges they earn.</span>
            <button type="button" className="btn btn-outline btn-sm" onClick={() => setAsking(false)}>Keep</button>
            <button type="button" className="btn btn-primary btn-sm" onClick={erase}>Delete</button>
          </>
        ) : (
          <button type="button" className="btn btn-outline btn-sm" onClick={() => { setMessage(''); setAsking(true); }}>
            Delete this data…
          </button>
        )}
      </div>
    </div>
  );
}

/** Card, badges, round settings and stored data. `version` changes when the user's films do. */
export default function TasteProfile({ name, version }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const onChange = () => setReload(value => value + 1);
    window.addEventListener('taste-changed', onChange);
    return () => window.removeEventListener('taste-changed', onChange);
  }, []);

  useEffect(() => {
    let active = true;
    tasteAPI.profile()
      .then(response => { if (active) { setData(response.data); setFailed(false); } })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [version, reload]);

  if (!data) {
    return (
      <div className="profile-section profile-note" role="status">
        {failed ? 'Your taste card could not be loaded. Reload the page to try again.' : 'Drawing your taste card…'}
      </div>
    );
  }
  return (
    <>
      <TasteCard card={data.card} name={name} />
      <div className="profile-section">
        <div className="profile-section-title">Badges</div>
        <Badges badges={data.badges} />
      </div>
      <QuickRounds enabled={data.surveysEnabled}
        onChange={surveysEnabled => setData(previous => ({ ...previous, surveysEnabled }))} />
      <StoredData onErased={() => setReload(value => value + 1)} />
    </>
  );
}
