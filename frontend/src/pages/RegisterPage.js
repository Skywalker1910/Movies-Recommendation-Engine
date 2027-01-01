import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, UserPlus } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { MIN_FAVOURITES, MAX_FAVOURITES } from '../content/favourites';
import { GENRES } from '../content/genres';
import AuthLayout from '../components/AuthLayout';
import FavouritePicker from '../components/FavouritePicker';
import LanguagePicker from '../components/LanguagePicker';
import { CheckRow, Chips, Field, Notice, Steps } from '../components/ui';

const STEPS = [
  { label: 'Account', title: 'Create your account' },
  {
    label: 'Genres and languages', title: 'What do you like to watch?',
    intro: 'Pick any genres that interest you.', size: 'auth-md',
  },
  {
    label: 'Favourite films', title: 'Name some films you love', size: 'auth-lg',
    intro: `Choose ${MIN_FAVOURITES} to ${MAX_FAVOURITES}. The more you choose, the better your first recommendations.`,
  },
  { label: 'Preferences', title: 'Viewing preferences' },
];
const TOTAL = STEPS.length;

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate      = useNavigate();
  const [step, setStep] = useState(0);
  const [error, setError]   = useState('');
  const [loading, setLoading] = useState(false);

  /* Step 1 */
  const [account, setAccount] = useState({ firstName: '', lastName: '', email: '', password: '', confirm: '' });
  /* Step 2 */
  const [genres, setGenres] = useState([]);
  const [languages, setLanguages] = useState(['en']); // empty means any
  /* Step 3 */
  const [favMovies, setFavMovies] = useState([]);
  /* Step 4 */
  const [prefs, setPrefs] = useState({ includeWatched: false, watchingFrequency: 'weekly' });

  // Steps differ in height, so start each one, and then the dashboard, at the top.
  useEffect(() => {
    window.scrollTo(0, 0);
    return () => window.scrollTo(0, 0);
  }, [step]);

  const toggleGenre = g =>
    setGenres(prev => prev.includes(g) ? prev.filter(x => x !== g) : [...prev, g]);

  const nextStep = () => {
    setError('');
    if (step === 0) {
      const { firstName, lastName, email, password, confirm } = account;
      if (!firstName || !lastName || !email || !password) { setError('All fields are required.'); return; }
      if (password.length < 8) { setError('Password must be at least 8 characters.'); return; }
      if (password !== confirm) { setError('Passwords do not match.'); return; }
    }
    setStep(s => s + 1);
  };

  const handleSubmit = async () => {
    setError('');
    setLoading(true);
    try {
      await register({
        firstName:         account.firstName,
        lastName:          account.lastName,
        email:             account.email,
        password:          account.password,
        favoriteGenres:    genres,
        preferredLanguages: languages,
        favoriteMovies:    favMovies.map(m => m.id),
        includeWatched:    prefs.includeWatched,
        watchingFrequency: prefs.watchingFrequency,
      });
      navigate('/dashboard', { replace: true });
    } catch (err) {
      const reason = err.response?.data?.error || 'Registration failed.';
      setError(reason);
      setStep(/favorite film/i.test(reason) ? 2 : 0);
    } finally {
      setLoading(false);
    }
  };

  const setField = key => event => setAccount(current => ({ ...current, [key]: event.target.value }));
  const last = step === TOTAL - 1;

  return (
    <AuthLayout {...STEPS[step]} above={<Steps labels={STEPS.map(({ label }) => label)} step={step} />}
      below={step === 0 && <>Already have an account? <Link to="/login">Sign in</Link></>}>
      <div className="form">
        {error && <Notice tone="error">{error}</Notice>}

        {/* ── Step 0: Account ── */}
        {step === 0 && (
          <>
            <div className="form-row">
              <Field label="First name" placeholder="Alex" autoComplete="given-name" value={account.firstName} onChange={setField('firstName')} />
              <Field label="Last name" placeholder="Smith" autoComplete="family-name" value={account.lastName} onChange={setField('lastName')} />
            </div>
            <Field label="Email" type="email" placeholder="you@example.com" autoComplete="email"
              value={account.email} onChange={setField('email')} />
            <Field label="Password" type="password" placeholder="Min. 8 characters" autoComplete="new-password"
              value={account.password} onChange={setField('password')} />
            <Field label="Confirm password" type="password" placeholder="Repeat password" autoComplete="new-password"
              value={account.confirm} onChange={setField('confirm')} onKeyDown={e => e.key === 'Enter' && nextStep()} />
          </>
        )}

        {/* ── Step 1: Genres ── */}
        {step === 1 && (
          <>
            <Chips label="Genres" options={GENRES} isSelected={g => genres.includes(g)} onToggle={toggleGenre} />
            <div>
              <h2 className="section-title">In which languages?</h2>
              <p className="note">We only recommend films made in the languages you pick here. You can change this later in your profile.</p>
            </div>
            <LanguagePicker value={languages} onChange={setLanguages} />
          </>
        )}

        {/* ── Step 2: Favourite films ── */}
        {step === 2 && <FavouritePicker selected={favMovies} onChange={setFavMovies} genres={genres} />}

        {/* ── Step 3: Preferences ── */}
        {step === 3 && (
          <>
            <Field label="How often do you watch?">
              {id => (
                <select id={id} className="input" value={prefs.watchingFrequency}
                  onChange={e => setPrefs(p => ({ ...p, watchingFrequency: e.target.value }))}>
                  <option value="daily">Every day</option>
                  <option value="weekly">A few times a week</option>
                  <option value="monthly">A few times a month</option>
                </select>
              )}
            </Field>
            <CheckRow title="Include watched films" hint="Recommend films you have already seen again"
              checked={prefs.includeWatched}
              onChange={e => setPrefs(p => ({ ...p, includeWatched: e.target.checked }))} />
            <p className="note-sm">
              To improve your recommendations we store the films you choose, watch, like and rate, and
              which recommendations you were shown and opened. Your profile page explains all of it, and you
              can delete your likes, ratings and history there.
            </p>
          </>
        )}

        {/* Navigation buttons */}
        <div className="auth-nav">
          {step > 0 && (
            <button type="button" className="btn btn-secondary btn-lg" onClick={() => setStep(s => s - 1)}>
              <ArrowLeft size={17} /> Back
            </button>
          )}
          <button
            type="button" className="btn btn-primary btn-lg"
            onClick={last ? handleSubmit : nextStep}
            disabled={loading || (step === 2 && favMovies.length < MIN_FAVOURITES)}
          >
            {last
              ? <><UserPlus size={17} /> {loading ? 'Creating account…' : 'Create Account'}</>
              : <>Continue <ArrowRight size={17} /></>}
          </button>
        </div>
      </div>
    </AuthLayout>
  );
}
