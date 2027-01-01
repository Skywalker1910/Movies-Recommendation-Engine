import React, { useEffect, useState } from 'react';
import { Database, Play, Trash2, Zap } from 'lucide-react';
import { tasteAPI } from '../api/api';
import Badges from './Badges';
import TasteCard from './TasteCard';
import { requestRound } from './SurveyPrompt';
import { Card, CheckRow, Notice } from './ui';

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
    <Card title="Quick rounds" subtitle="Five short questions about films" icon={Zap} tone="gold" action={(
      <button type="button" className="btn btn-primary btn-sm" onClick={requestRound}><Play size={14} /> Play a round now</button>
    )}>
      <div className="stack">
        <p className="note">Your answers tune your recommendations and count towards your badges.</p>
        <CheckRow title="Offer me a round now and then" checked={enabled} onChange={change}
          hint="At most about once a day, in a corner of the page. You can always close it." />
        {error && <Notice tone="error">{error}</Notice>}
      </div>
    </Card>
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
    <Card title="What we store about your taste" icon={Database} tone="teal">
      <ul className="bullets note">
        <li>The favourites, genres and languages you chose, and the films you marked as watched.</li>
        <li>Films you liked, rated or marked as not interesting, and when.</li>
        <li>Your answers in quick rounds: which films we showed, in what order, why we picked them, what you answered and when.</li>
        <li>The lists of recommendations you were shown (the latest 300) and the films you opened from them.</li>
        <li>The badges you earned.</li>
      </ul>
      <p className="note">
        We use this for your recommendations, for this page, and to check and improve the recommender. We do
        not use it to guess your age, gender or anything else about you as a person. If your account is
        deleted, all of it goes too.
      </p>
      <div className="form-actions stored-actions">
        {message && <span className="note" role="status">{message}</span>}
        {asking ? (
          <>
            <span className="note">Delete likes, ratings, answers, activity and badges? Favourites and watched films stay, and so do badges they earn.</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setAsking(false)}>Keep</button>
            <button type="button" className="btn btn-danger btn-sm" onClick={erase}><Trash2 size={14} /> Delete</button>
          </>
        ) : (
          <button type="button" className="btn btn-danger btn-sm" onClick={() => { setMessage(''); setAsking(true); }}>
            <Trash2 size={14} /> Delete this data…
          </button>
        )}
      </div>
    </Card>
  );
}

/**
 * Card, badges, round settings and stored data. `version` changes when the user's
 * films do. `view` shows one part of it (taste, badges or settings); all without it.
 */
export default function TasteProfile({ name, version, view }) {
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

  const hides = part => Boolean(view) && view !== part;

  if (!data) {
    if (view && !['taste', 'badges', 'settings'].includes(view)) return null;
    return failed
      ? <Notice tone="error">Your taste card could not be loaded. Reload the page to try again.</Notice>
      : <div className="taste-loading skeleton" role="status"><span className="sr-only">Drawing your taste card…</span></div>;
  }
  return (
    <>
      <div className="stack" hidden={hides('taste')}>
        <TasteCard card={data.card} name={name} />
        <QuickRounds enabled={data.surveysEnabled}
          onChange={surveysEnabled => setData(previous => ({ ...previous, surveysEnabled }))} />
      </div>
      <div hidden={hides('badges')}><Badges badges={data.badges} /></div>
      <div hidden={hides('settings')} className="settings">
        <h2 className="eyebrow">Your data</h2>
        <StoredData onErased={() => setReload(value => value + 1)} />
      </div>
    </>
  );
}
