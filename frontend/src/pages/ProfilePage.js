import React, { useState, useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import {
  Award, Bookmark, ChevronLeft, ChevronRight, Clapperboard, Eye, KeyRound, Languages,
  LoaderCircle, Popcorn, Settings, SlidersHorizontal, Star, Tags, UserRound, X,
} from 'lucide-react';
import AppShell from '../components/AppShell';
import { useAuth } from '../context/AuthContext';
import { userAPI, moviesAPI } from '../api/api';
import useMovieSearch from '../hooks/useMovieSearch';
import { MIN_FAVOURITES, MAX_FAVOURITES } from '../content/favourites';
import { GENRES } from '../content/genres';
import LanguagePicker from '../components/LanguagePicker';
import PosterImage from '../components/PosterImage';
import TasteProfile from '../components/TasteProfile';
import {
  Card, CheckRow, Chips, EmptyState, Field, PageHeader, SaveRow, SearchInput,
} from '../components/ui';

// One route, four views. The hash names the view, so links and Back work.
const VIEWS = {
  taste: { title: 'Your taste', icon: Popcorn, description: 'How your films add up, and quick rounds to tune what we recommend.' },
  badges: { title: 'Badges', icon: Award, description: 'What you have earned, and how close you are to the rest.' },
  films: { title: 'Your films', icon: Clapperboard, description: 'The favourites behind your recommendations, and everything you have watched.' },
  settings: { title: 'Settings', icon: Settings, description: 'What we recommend, your account and your data.' },
};

const MOVIES_PER_PAGE = 20;

function useSubmit(fn, done = 'Saved') {
  const [loading, setLoading] = useState(false);
  const [msg,     setMsg]     = useState('');
  const [err,     setErr]     = useState('');
  const submit = async (...args) => {
    setLoading(true); setMsg(''); setErr('');
    try { await fn(...args); setMsg(done); setTimeout(() => setMsg(''), 3000); }
    catch (e) { setErr(e.response?.data?.error || e.message || 'Error saving. Try again.'); }
    finally { setLoading(false); }
  };
  return { loading, msg, err, submit };
}

function MovieListEditor({ movieIds, onRemove, emptyTitle, emptyText }) {
  const [movies, setMovies] = useState([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const totalPages = Math.ceil((movieIds?.length || 0) / MOVIES_PER_PAGE);
  const currentPage = Math.min(page, Math.max(totalPages, 1));
  const pageIds = movieIds?.slice((currentPage - 1) * MOVIES_PER_PAGE, currentPage * MOVIES_PER_PAGE) || [];
  const pageKey = pageIds.join(',');

  useEffect(() => {
    if (!pageKey) { setMovies([]); setLoading(false); return; }
    let active = true;
    setLoading(true);
    moviesAPI.getBatch(pageKey.split(',').map(Number))
      .then(r => { if (active) setMovies(r.data); })
      .catch(() => { if (active) setMovies([]); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [pageKey]);

  if (!movieIds?.length) return <EmptyState icon={Clapperboard} title={emptyTitle}>{emptyText}</EmptyState>;

  return (
    <div>
      <p className="note-sm">
        {movieIds.length} {movieIds.length === 1 ? 'film' : 'films'}{totalPages > 1 && ` · Page ${currentPage} of ${totalPages}`}
      </p>
      {loading && <p className="note film-list-status" role="status"><LoaderCircle size={16} className="spin" /> Loading films…</p>}
      {!loading && movies.length === 0 && <p className="note film-list-status">Film details could not be loaded for this page.</p>}
      {!loading && movies.length > 0 && (
        <ul className="film-list">
          {movies.map(movie => (
            <li key={movie.id}>
              <PosterImage src={movie.poster_thumb_url || movie.poster_url} alt="" className="film-list-poster"
                fallback={<span className="film-list-poster card-poster-fallback"><Clapperboard size={15} /></span>} />
              <div>
                <strong>{movie.title}</strong>
                <span className="card-meta">
                  {movie.vote_average > 0 && <span className="score"><Star size={12} fill="currentColor" /> {movie.vote_average.toFixed(1)}</span>}
                  {movie.year && <span>{movie.year}</span>}
                </span>
              </div>
              <button type="button" className="icon-btn" onClick={() => onRemove(movie.id)} aria-label={`Remove ${movie.title}`} title="Remove">
                <X size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {totalPages > 1 && (
        <div className="form-actions">
          <button type="button" className="btn btn-ghost btn-sm" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}><ChevronLeft size={15} /> Previous</button>
          <button type="button" className="btn btn-ghost btn-sm" disabled={currentPage === totalPages} onClick={() => setPage(currentPage + 1)}>Next <ChevronRight size={15} /></button>
        </div>
      )}
    </div>
  );
}

function MovieSearch({ onAdd, excludeIds }) {
  const [query, setQuery]     = useState('');
  const [open, setOpen]       = useState(false);
  const { results } = useMovieSearch(query);
  const visibleResults = results.filter(movie => !excludeIds.includes(movie.id));

  return (
    <div className="film-search">
      <SearchInput label="Search to add a film" placeholder="Search to add a film…"
        value={query}
        onChange={e => { setQuery(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)} />
      {open && visibleResults.length > 0 && (
        <div className="film-search-results material-panel">
          {visibleResults.map(m => (
            <button key={m.id} type="button"
              onClick={() => { onAdd(m.id); setQuery(''); setOpen(false); }}>
              <span>{m.title}</span><small>{m.year}</small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ProfilePage() {
  const { user, refreshUser, changePassword } = useAuth();
  const { hash } = useLocation();
  const view = VIEWS[hash.slice(1)] ? hash.slice(1) : 'taste';
  useEffect(() => { window.scrollTo({ top: 0, behavior: 'instant' }); }, [view]);

  const [name, setName] = useState({
    firstName: user?.firstName ?? '',
    lastName:  user?.lastName  ?? '',
  });
  const profileSave = useSubmit(async () => {
    await userAPI.updateProfile({ firstName: name.firstName, lastName: name.lastName });
    await refreshUser();
  });

  const [genres, setGenres] = useState(user?.favoriteGenres ?? []);
  const toggleGenre = g => setGenres(prev => prev.includes(g) ? prev.filter(x => x !== g) : [...prev, g]);
  const genreSave = useSubmit(async () => {
    await userAPI.updateProfile({ favoriteGenres: genres });
    await refreshUser();
  });

  const [langs, setLangs] = useState(user?.preferredLanguages ?? ['en']);
  const langSave = useSubmit(async () => {
    await userAPI.updateProfile({ preferredLanguages: langs });
    await refreshUser();
  });

  const [favIds, setFavIds] = useState(user?.favoriteMovies ?? []);
  const favSave = useSubmit(async () => {
    await userAPI.updateProfile({ favoriteMovies: favIds });
    await refreshUser();
  });
  const removeFav = id => setFavIds(prev => prev.filter(x => x !== id));
  const addFav = id => setFavIds(prev => prev.includes(id) ? prev : [...prev, id]);
  // Accounts from before these limits may hold fewer or more films. Like the
  // server, let them keep what they have saved, but not move further away.
  const savedCount = user?.favoriteMovies?.length ?? 0;
  const fewestFavs = Math.min(MIN_FAVOURITES, savedCount);
  const mostFavs = Math.max(MAX_FAVOURITES, savedCount);

  const [watchIds, setWatchIds] = useState(user?.watchedMovies ?? []);
  // Quick rounds can add films while this page is open.
  useEffect(() => { setWatchIds(user?.watchedMovies ?? []); }, [user?.watchedMovies]);
  const removeWatch = async (id) => {
    await userAPI.removeWatched(id);
    await refreshUser();
  };

  const [prefs, setPrefs] = useState({
    includeWatched:    user?.preferences?.includeWatched    ?? false,
    watchingFrequency: user?.preferences?.watchingFrequency ?? 'weekly',
  });
  const prefsSave = useSubmit(async () => {
    await userAPI.updateProfile({ preferences: prefs });
    await refreshUser();
  });

  const [passwords, setPasswords] = useState({ current: '', newPass: '', confirm: '' });
  const pwSave = useSubmit(async () => {
    if (passwords.newPass !== passwords.confirm) throw new Error('Passwords do not match');
    await changePassword({ currentPassword: passwords.current, newPassword: passwords.newPass });
    setPasswords({ current: '', newPass: '', confirm: '' });
  }, 'Password updated');

  return (
    <AppShell theme={view}>
      <PageHeader {...VIEWS[view]} />

      {/* Hidden views stay mounted, so switching never loses an unsaved change. */}
      <div className="cols" hidden={view !== 'films'}>
        <Card title="Favourite films" icon={Bookmark} subtitle={`${favIds.length} of ${MAX_FAVOURITES} chosen`}>
          <div className="stack">
            <p className="note">
              {favIds.length < MIN_FAVOURITES
                ? `With at least ${MIN_FAVOURITES}, your recommendations fit you better.`
                : `Your recommendations start from these. Keep at least ${MIN_FAVOURITES}.`}
            </p>
            {favIds.length < mostFavs && <MovieSearch onAdd={addFav} excludeIds={favIds} />}
            <MovieListEditor movieIds={favIds} onRemove={removeFav} emptyTitle="No favourite films yet"
              emptyText="Search above to add some." />
            <SaveRow form={favSave} label="Save favourites" disabled={favIds.length < fewestFavs} />
          </div>
        </Card>

        <Card title="Watched films" icon={Eye} subtitle="Changes here are saved at once">
          <MovieListEditor movieIds={watchIds} onRemove={removeWatch} emptyTitle="No watched films yet"
            emptyText="Mark a film as watched on its page and it appears here." />
        </Card>
      </div>

      <div className="settings" hidden={view !== 'settings'}>
        <h2 className="eyebrow">Recommendations</h2>
        <div className="cols">
          <div className="stack">
            <Card title="Favourite genres" icon={Tags} tone="purple">
              <div className="stack">
                <Chips label="Favourite genres" options={GENRES} isSelected={g => genres.includes(g)} onToggle={toggleGenre} />
                <SaveRow form={genreSave} label="Save genres" />
              </div>
            </Card>
            <Card title="Viewing preferences" icon={SlidersHorizontal} tone="orange">
              <div className="stack">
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
                <SaveRow form={prefsSave} label="Save preferences" />
              </div>
            </Card>
          </div>
          <Card title="Languages" icon={Languages} tone="teal">
            <div className="stack">
              <p className="note">We only recommend films made in these languages. Choose “Any language” to see films from everywhere.</p>
              <LanguagePicker value={langs} onChange={setLangs} />
              <SaveRow form={langSave} label="Save languages" />
            </div>
          </Card>
        </div>

        <h2 className="eyebrow">Your account</h2>
        <div className="cols">
          <Card title="Name" icon={UserRound} tone="blue" subtitle={user?.email}>
            <div className="stack">
              <div className="form-row">
                <Field label="First name" value={name.firstName} autoComplete="given-name"
                  onChange={e => setName(n => ({ ...n, firstName: e.target.value }))} />
                <Field label="Last name" value={name.lastName} autoComplete="family-name"
                  onChange={e => setName(n => ({ ...n, lastName: e.target.value }))} />
              </div>
              <SaveRow form={profileSave} label="Save name" />
            </div>
          </Card>
          <Card title="Password" icon={KeyRound} tone="gold">
            <div className="stack">
              <Field label="Current password" type="password" autoComplete="current-password" value={passwords.current}
                onChange={e => setPasswords(p => ({ ...p, current: e.target.value }))} />
              <div className="form-row">
                <Field label="New password" type="password" autoComplete="new-password" placeholder="Min. 8 characters"
                  value={passwords.newPass} onChange={e => setPasswords(p => ({ ...p, newPass: e.target.value }))} />
                <Field label="Confirm new password" type="password" autoComplete="new-password"
                  value={passwords.confirm} onChange={e => setPasswords(p => ({ ...p, confirm: e.target.value }))} />
              </div>
              <SaveRow form={pwSave} label="Update password" busyLabel="Updating…" />
            </div>
          </Card>
        </div>
      </div>

      <TasteProfile name={user?.firstName} version={`${user?.watchedMovies}|${user?.favoriteMovies}`} view={view} />
    </AppShell>
  );
}
