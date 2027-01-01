import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { MIN_FAVOURITES, MAX_FAVOURITES } from '../content/favourites';
import Brand from '../components/Brand';
import FavouritePicker from '../components/FavouritePicker';
import LanguagePicker from '../components/LanguagePicker';

const GENRES = [
  'Action', 'Adventure', 'Animation', 'Comedy', 'Crime',
  'Documentary', 'Drama', 'Family', 'Fantasy', 'History',
  'Horror', 'Music', 'Mystery', 'Romance', 'Science Fiction',
  'Thriller', 'War', 'Western',
];

const STEPS = ['Account', 'Genres and Languages', 'Favourite Films', 'Preferences'];
const TOTAL = STEPS.length;

function StepDots({ step }) {
  return (
    <div>
      <div className="reg-progress">
        {STEPS.map((_, i) => (
          <div
            key={i}
            className={`reg-step ${i < step ? 'done' : i === step ? 'active' : ''}`}
          />
        ))}
      </div>
      <div className="reg-progress-label" style={{ fontSize: 12, color: 'var(--text-2)', marginBottom: 4 }}>
        Step {step + 1} of {TOTAL} — {STEPS[step]}
      </div>
    </div>
  );
}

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

  return (
    <div className="auth-bg page-enter">
      <div className="auth-card" style={{ maxWidth: step === 2 ? 560 : 420 }}>
        <div className="auth-logo"><Brand /></div>
        <StepDots step={step} />

        {error && <div className="auth-error" style={{ marginBottom: 16 }}>{error}</div>}

        {/* ── Step 0: Account ── */}
        {step === 0 && (
          <>
            <h2 className="auth-title" style={{ marginBottom: 20 }}>Create your account</h2>
            <div className="auth-form">
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <div className="field">
                  <label>First name</label>
                  <input className="input" placeholder="Alex" value={account.firstName}
                    onChange={e => setAccount(a => ({ ...a, firstName: e.target.value }))} />
                </div>
                <div className="field">
                  <label>Last name</label>
                  <input className="input" placeholder="Smith" value={account.lastName}
                    onChange={e => setAccount(a => ({ ...a, lastName: e.target.value }))} />
                </div>
              </div>
              <div className="field">
                <label>Email</label>
                <input type="email" className="input" placeholder="you@example.com"
                  value={account.email}
                  onChange={e => setAccount(a => ({ ...a, email: e.target.value }))} />
              </div>
              <div className="field">
                <label>Password</label>
                <input type="password" className="input" placeholder="Min. 8 characters"
                  value={account.password}
                  onChange={e => setAccount(a => ({ ...a, password: e.target.value }))} />
              </div>
              <div className="field">
                <label>Confirm password</label>
                <input type="password" className="input" placeholder="Repeat password"
                  value={account.confirm}
                  onChange={e => setAccount(a => ({ ...a, confirm: e.target.value }))}
                  onKeyDown={e => e.key === 'Enter' && nextStep()} />
              </div>
            </div>
          </>
        )}

        {/* ── Step 1: Genres ── */}
        {step === 1 && (
          <>
            <h2 className="auth-title" style={{ marginBottom: 6 }}>What do you like to watch?</h2>
            <p style={{ fontSize: 14, color: 'var(--text-2)', marginBottom: 18 }}>Pick any genres that interest you.</p>
            <div className="genre-grid">
              {GENRES.map(g => (
                <button
                  key={g} type="button" aria-pressed={genres.includes(g)}
                  className={`genre-chip ${genres.includes(g) ? 'selected' : ''}`}
                  onClick={() => toggleGenre(g)}
                >{g}</button>
              ))}
            </div>
            <h3 style={{ fontSize: 16, fontWeight: 700, margin: '24px 0 4px' }}>In which languages?</h3>
            <p style={{ fontSize: 14, color: 'var(--text-2)', marginBottom: 12 }}>
              We only recommend films made in the languages you pick here. You can change this later in your profile.
            </p>
            <LanguagePicker value={languages} onChange={setLanguages} />
          </>
        )}

        {/* ── Step 2: Favourite Movies ── */}
        {step === 2 && (
          <>
            <h2 className="auth-title" style={{ marginBottom: 6 }}>Name some films you love</h2>
            <p style={{ fontSize: 14, color: 'var(--text-2)', marginBottom: 14 }}>
              Choose {MIN_FAVOURITES} to {MAX_FAVOURITES}. The more you choose, the better your first recommendations.
            </p>
            <FavouritePicker selected={favMovies} onChange={setFavMovies} genres={genres} />
          </>
        )}

        {/* ── Step 3: Preferences ── */}
        {step === 3 && (
          <>
            <h2 className="auth-title" style={{ marginBottom: 20 }}>Viewing preferences</h2>
            <div className="auth-form">
              <div className="field">
                <label>How often do you watch?</label>
                <select className="input" value={prefs.watchingFrequency}
                  onChange={e => setPrefs(p => ({ ...p, watchingFrequency: e.target.value }))}>
                  <option value="daily">Every day</option>
                  <option value="weekly">A few times a week</option>
                  <option value="monthly">A few times a month</option>
                </select>
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 12, cursor: 'pointer', padding: '12px 16px', background: 'var(--bg-3)', borderRadius: 'var(--r)', border: '1.5px solid var(--border)' }}>
                <input type="checkbox" checked={prefs.includeWatched}
                  onChange={e => setPrefs(p => ({ ...p, includeWatched: e.target.checked }))} />
                <div>
                  <div style={{ fontWeight: 600, fontSize: 14 }}>Include watched films</div>
                  <div style={{ fontSize: 12, color: 'var(--text-2)' }}>Re-recommend movies you have already seen</div>
                </div>
              </label>
              <p style={{ fontSize: 12, color: 'var(--text-2)' }}>
                To improve your recommendations we store the films you choose, watch, like and rate, and
                which recommendations you were shown and opened. Your profile page explains all of it, and you
                can delete your likes, ratings and history there.
              </p>
            </div>
          </>
        )}

        {/* Navigation buttons */}
        <div style={{ display: 'flex', gap: 10, marginTop: 28 }}>
          {step > 0 && (
            <button type="button" className="btn btn-outline" onClick={() => setStep(s => s - 1)}>
              Back
            </button>
          )}
          <button
            type="button" className="btn btn-primary" style={{ flex: 1 }}
            onClick={step === TOTAL - 1 ? handleSubmit : nextStep}
            disabled={loading || (step === 2 && favMovies.length < MIN_FAVOURITES)}
          >
            {loading ? 'Creating account…' : step === TOTAL - 1 ? 'Create Account' : 'Continue'}
          </button>
        </div>

        {step === 0 && (
          <p className="auth-switch">
            Already have an account? <Link to="/login">Sign in</Link>
          </p>
        )}
      </div>
    </div>
  );
}
