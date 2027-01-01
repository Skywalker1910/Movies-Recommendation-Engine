import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity, AppWindow, ArrowRight, BrainCircuit, Cpu, Database, Gauge, Hourglass, KeyRound, Link2,
  LogOut, Plus, RefreshCw, Save, ScrollText, Server, ShieldCheck, SlidersHorizontal, Trash2,
  UserCog, UserRound, UserX, Users, Waypoints,
} from 'lucide-react';
import Brand from '../components/Brand';
import {
  Card, EmptyState, Field, Notice, PageHeader, Pill, SearchInput, Stat,
} from '../components/ui';
import { adminAPI } from '../api/api';
import { useAdminAuth } from '../context/AdminAuthContext';

const MODEL_FIELDS = [
  ['popularityWeight', 'Popularity weight', 0.05],
  ['funkSvdWeight', 'FunkSVD weight', 0.05],
  ['genreBoost', 'Genre boost', 0.05],
  ['candidatePoolSize', 'Candidate pool', 1],
  ['similarUserCount', 'Similar users', 1],
  ['minimumSimilarity', 'Minimum similarity', 0.01],
];

const SECTIONS = [
  ['operations', 'Operations', Activity],
  ['models', 'Models', BrainCircuit],
  ['users', 'Users', Users],
  ['controls', 'Controls', SlidersHorizontal],
  ['audit', 'Audit log', ScrollText],
];

const textList = value => (value || []).join(', ');
const parseTextList = value => value.split(',').map(item => item.trim()).filter(Boolean);
const parseIdList = value => value.split(',').map(item => item.trim()).filter(Boolean).map(item => {
  const id = Number(item);
  if (!Number.isInteger(id) || id <= 0) throw new Error('Movie IDs must be positive integers.');
  return id;
});

function userForm(user) {
  return {
    firstName: user.firstName || '',
    lastName: user.lastName || '',
    email: user.email || '',
    movielensUserId: user.movielensUserId ?? '',
    favoriteGenres: textList(user.favoriteGenres),
    favoriteMovies: textList(user.favoriteMovies),
    watchedMovies: textList(user.watchedMovies),
    includeWatched: Boolean(user.preferences?.includeWatched),
    watchingFrequency: user.preferences?.watchingFrequency || 'weekly',
    isActive: user.isActive !== false,
  };
}

/** The state of one service. `tone` is ok, bad or neither when it is not known. */
function Health({ name, icon: Icon, state, tone, children }) {
  return (
    <article className="tile">
      <header><Icon size={18} className="tone-accent" /><span>{name}</span><Pill tone={tone}>{state}</Pill></header>
      {children}
    </article>
  );
}

/** Label and value pairs in a row of small boxes. */
function Figures({ items }) {
  return (
    <dl className="figures">
      {items.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
  );
}

function Table({ head, children }) {
  return (
    <div className="table-wrap" tabIndex={0} role="group" aria-label="Scrollable table">
      <table className="table"><thead><tr>{head.map(name => <th key={name}>{name}</th>)}</tr></thead><tbody>{children}</tbody></table>
    </div>
  );
}

export default function AdminPage() {
  const { admin, logout } = useAdminAuth();
  const [summary, setSummary] = useState(null);
  const [systemHealth, setSystemHealth] = useState(null);
  const [modelInventory, setModelInventory] = useState({ models: [], pipeline: [] });
  const [adminAccounts, setAdminAccounts] = useState([]);
  const [users, setUsers] = useState([]);
  const [totalUsers, setTotalUsers] = useState(0);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState(null);
  const [modelData, setModelData] = useState({ versions: [] });
  const [modelForm, setModelForm] = useState({});
  const [modelReason, setModelReason] = useState('');
  const [audit, setAudit] = useState([]);
  const [resetLink, setResetLink] = useState(null);
  const [diagnostics, setDiagnostics] = useState(null);
  const [loadingDiagnostics, setLoadingDiagnostics] = useState(false);
  const [busy, setBusy] = useState(false);
  const [operation, setOperation] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const reportError = err => setError(err.response?.data?.error || err.message || 'Request failed.');

  const loadUsers = async (search = query) => {
    const response = await adminAPI.users(search);
    setUsers(response.data.items);
    setTotalUsers(response.data.total);
  };

  const refreshOverview = async () => {
    const [summaryResponse, modelResponse, auditResponse, healthResponse, inventoryResponse, accountsResponse] = await Promise.all([
      adminAPI.summary(), adminAPI.modelConfig(), adminAPI.auditLog(30),
      adminAPI.systemHealth(), adminAPI.models(), adminAPI.accounts(),
    ]);
    setSummary(summaryResponse.data);
    setModelData(modelResponse.data);
    setModelForm(modelResponse.data.active?.config || modelResponse.data.defaults || {});
    setAudit(auditResponse.data);
    setSystemHealth(healthResponse.data);
    setModelInventory(inventoryResponse.data);
    setAdminAccounts(accountsResponse.data);
  };

  useEffect(() => {
    setBusy(true);
    Promise.all([loadUsers(''), refreshOverview()])
      .catch(reportError)
      .finally(() => setBusy(false));
    // Initial load only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chooseUser = user => {
    setSelected(user);
    setForm(userForm(user));
    setResetLink(null);
    setDiagnostics(null);
    setMessage('');
    setError('');
  };

  const updateForm = (field, value) => setForm(current => ({ ...current, [field]: value }));

  const saveUser = async () => {
    setBusy(true); setError(''); setMessage('');
    try {
      const payload = {
        firstName: form.firstName,
        lastName: form.lastName,
        email: form.email,
        movielensUserId: form.movielensUserId === '' ? null : Number(form.movielensUserId),
        favoriteGenres: parseTextList(form.favoriteGenres),
        favoriteMovies: parseIdList(form.favoriteMovies),
        watchedMovies: parseIdList(form.watchedMovies),
        preferences: {
          includeWatched: form.includeWatched,
          watchingFrequency: form.watchingFrequency,
        },
        isActive: form.isActive,
      };
      const response = await adminAPI.updateUser(selected.id, payload);
      setSelected(response.data);
      setForm(userForm(response.data));
      setMessage('User attributes saved.');
      await Promise.all([loadUsers(), refreshOverview()]);
    } catch (err) {
      reportError(err);
    } finally {
      setBusy(false);
    }
  };

  const createReset = async () => {
    if (!window.confirm(`Create a password-reset link for ${selected.email}?`)) return;
    setBusy(true); setError(''); setMessage('');
    try {
      const response = await adminAPI.resetPassword(selected.id);
      setResetLink(response.data);
      setMessage('Password-reset link created.');
      await refreshOverview();
    } catch (err) {
      reportError(err);
    } finally {
      setBusy(false);
    }
  };

  const loadDiagnostics = async () => {
    setLoadingDiagnostics(true); setError('');
    try {
      const [profile, recommendations] = await Promise.all([
        adminAPI.mlProfile(selected.id), adminAPI.recommendations(selected.id, 5),
      ]);
      setDiagnostics({ profile: profile.data, recommendations: recommendations.data });
    } catch (err) {
      reportError(err);
    } finally {
      setLoadingDiagnostics(false);
    }
  };

  const saveModel = async () => {
    setBusy(true); setError(''); setMessage('');
    try {
      const config = Object.fromEntries(
        MODEL_FIELDS.map(([field]) => [field, Number(modelForm[field])])
      );
      await adminAPI.createModelConfig({ config, reason: modelReason, activate: true });
      setModelReason('');
      setMessage('A new active model configuration was created.');
      await refreshOverview();
    } catch (err) {
      reportError(err);
    } finally {
      setBusy(false);
    }
  };

  const activateVersion = async id => {
    setBusy(true); setError('');
    try {
      await adminAPI.activateModelConfig(id);
      setMessage(`Model configuration ${id} activated.`);
      await refreshOverview();
    } catch (err) {
      reportError(err);
    } finally {
      setBusy(false);
    }
  };

  const runOperation = async (name, action, successMessage) => {
    setOperation(name); setError(''); setMessage('');
    try {
      const response = await action();
      setMessage(successMessage(response?.data));
      await refreshOverview();
    } catch (err) {
      reportError(err);
    } finally {
      setOperation('');
    }
  };

  const checkTmdb = () => runOperation(
    'tmdb', adminAPI.checkTmdb,
    data => data.probe?.healthy
      ? `TMDB responded in ${data.probe.latencyMs} ms.`
      : (data.probe?.message || 'TMDB health check failed.'),
  );

  const clearTmdbCache = () => runOperation(
    'cache', adminAPI.clearTmdbCache,
    data => `Cleared ${data.entriesRemoved} cached TMDB entries.`,
  );

  const verifyModels = () => runOperation(
    'models', adminAPI.verifyModels,
    data => `Verified ${data.models.filter(model => model.available).length} model components.`,
  );

  const refreshSystem = () => runOperation(
    'refresh', () => Promise.resolve({ data: null }),
    () => 'Operational status refreshed.',
  );

  const search = async event => {
    event.preventDefault();
    setBusy(true); setError('');
    try { await loadUsers(query); } catch (err) { reportError(err); }
    finally { setBusy(false); }
  };

  const tmdbConfigured = summary?.integrations?.tmdb?.configured;
  const api = systemHealth?.api;
  const database = systemHealth?.database;
  const tmdb = systemHealth?.tmdb;
  const models = systemHealth?.models;
  const textArea = field => id => (
    <textarea id={id} className="input" rows={2} value={form[field]} onChange={e => updateForm(field, e.target.value)} />
  );

  return (
    <div data-theme="admin">
      <header className="admin-bar material">
        <Link to="/admin" className="admin-brand" aria-label="Operations console"><Brand markOnly /><span>Operations console</span></Link>
        <div className="admin-who"><strong>{admin?.displayName}</strong><small>{admin?.email}</small></div>
        <Link to="/" className="btn btn-ghost btn-sm"><AppWindow size={15} /> <span>Application</span></Link>
        <button type="button" className="btn btn-ghost btn-sm" onClick={logout}><LogOut size={15} /> <span>Sign out</span></button>
      </header>
      <nav className="admin-sections material" aria-label="Sections of the admin center">
        {SECTIONS.map(([id, label, Icon]) => <a key={id} href={`#${id}`}><Icon size={15} /> {label}</a>)}
      </nav>

      <main className="admin page-enter">
        <PageHeader title="Admin Center" icon={ShieldCheck}
          description="Monitor services, manage accounts, inspect recommendation signals, and version serving controls.">
          <Pill tone={tmdbConfigured ? 'ok' : undefined}>TMDB {tmdbConfigured ? 'configured' : 'not configured'}</Pill>
        </PageHeader>

        <div className="stack">
          {error && <Notice tone="error">{error}</Notice>}
          {message && <Notice tone="success">{message}</Notice>}

          <dl className="stats">
            <Stat label="Total users" value={summary?.users?.total ?? '-'} icon={Users} tone="blue" />
            <Stat label="Isolated admins" value={summary?.administrators?.active ?? '-'} icon={UserCog} tone="purple" />
            <Stat label="Inactive" value={summary?.users?.inactive ?? '-'} icon={UserX} tone="red" />
            <Stat label="Pending resets" value={summary?.users?.passwordResetPending ?? '-'} icon={Hourglass} tone="gold" />
          </dl>

          <Card id="operations" title="System operations" icon={Activity} tone="green"
            subtitle="Live service state and controlled diagnostic actions" action={(
              <button type="button" className="btn btn-secondary btn-sm" onClick={refreshSystem} disabled={Boolean(operation)}>
                <RefreshCw size={14} className={operation === 'refresh' ? 'spin' : ''} /> {operation === 'refresh' ? 'Refreshing…' : 'Refresh status'}
              </button>
            )}>
            <div className="stack">
              <div className="tiles">
                <Health name="Backend API" icon={Server} tone={api?.healthy ? 'ok' : 'bad'} state={api?.healthy ? 'Healthy' : 'Unavailable'}>
                  <small>Uptime {api?.uptimeSeconds ?? '-'} seconds</small>
                  <small>Python {api?.python || '-'}</small>
                </Health>
                <Health name="Database" icon={Database} tone={database?.healthy ? 'ok' : 'bad'} state={database?.healthy ? 'Healthy' : 'Unavailable'}>
                  <small>Query latency {database?.latencyMs ?? '-'} ms</small>
                </Health>
                <Health name="TMDB API" icon={Link2} tone={tmdb?.lastCheck?.healthy ? 'ok' : undefined} state={tmdb?.configured ? 'Configured' : 'Disabled'}>
                  <small>Authentication {tmdb?.authentication || '-'}</small>
                  <small>Last probe {tmdb?.lastCheck?.latencyMs ?? '-'} ms</small>
                </Health>
                <Health name="Model artifacts" icon={Cpu} tone={models?.artifactsAvailable ? 'ok' : undefined} state={models?.artifactsLoaded ? 'Loaded' : 'Lazy loaded'}>
                  <small>{models?.trainingUsers?.toLocaleString() || '-'} training users</small>
                  <small>{models?.trainingMovies?.toLocaleString() || '-'} training movies</small>
                </Health>
              </div>
              <Figures items={[
                ['TMDB cache', `${tmdb?.cache?.entries ?? 0} / ${tmdb?.cache?.maximumEntries ?? '-'}`],
                ['Request timeout', `${tmdb?.timeoutSeconds ?? '-'} s`],
                ['TMDB workers', tmdb?.workers ?? '-'],
                ['Admin accounts', adminAccounts.length],
              ]} />
              <div className="film-buttons">
                <button type="button" className="btn btn-primary btn-sm" onClick={checkTmdb} disabled={Boolean(operation)}>
                  <Gauge size={14} /> {operation === 'tmdb' ? 'Checking TMDB…' : 'Run TMDB health check'}
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={verifyModels} disabled={Boolean(operation)}>
                  <BrainCircuit size={14} /> {operation === 'models' ? 'Loading models…' : 'Load and verify models'}
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={clearTmdbCache} disabled={Boolean(operation)}>
                  <Trash2 size={14} /> {operation === 'cache' ? 'Clearing…' : 'Clear TMDB cache'}
                </button>
              </div>
              <ul className="admin-accounts">
                {adminAccounts.map(account => (
                  <li key={account.id}>
                    <UserCog size={18} className="tone-muted" />
                    <span><strong>{account.displayName}</strong><small>{account.email}</small></span>
                    <small>Last login {account.lastLoginAt ? new Date(account.lastLoginAt).toLocaleString() : 'Never'}</small>
                    <Pill tone={account.isActive ? 'ok' : undefined}>{account.isActive ? 'Active' : 'Inactive'}</Pill>
                  </li>
                ))}
              </ul>
            </div>
          </Card>

          <Card id="models" title="Models in service" icon={BrainCircuit} tone="purple"
            subtitle="The complete live recommendation pipeline and its artifact state">
            <div className="stack">
              <ol className="admin-pipeline">
                {(modelInventory.pipeline || []).map((stage, index) => (
                  <li key={stage}>{index > 0 && <ArrowRight size={14} />}<span className="pill">{stage.replace(/_/g, ' ')}</span></li>
                ))}
              </ol>
              <div className="tiles tiles-wide">
                {(modelInventory.models || []).map(model => (
                  <article key={model.key} className="tile">
                    <header>
                      <div><h3>{model.name}</h3><small>{model.category}</small></div>
                      <Pill tone={model.available ? 'ok' : undefined}>
                        {model.available ? (model.loaded ? 'Loaded' : 'Available') : 'Missing'}
                      </Pill>
                    </header>
                    <p className="note">{model.purpose}</p>
                    <dl className="pairs">{Object.entries(model.configuration || {}).map(([key, value]) => (
                      <div key={key}><dt>{key}</dt><dd>{value ?? '-'}</dd></div>
                    ))}</dl>
                    {!!model.artifacts?.length && (
                      <details>
                        <summary>{model.artifacts.length} artifacts</summary>
                        <dl className="pairs">{model.artifacts.map(file => (
                          <div key={file.name}><dt>{file.name}</dt><dd>{file.present ? `${(file.sizeBytes / 1048576).toFixed(1)} MB` : 'Missing'}</dd></div>
                        ))}</dl>
                      </details>
                    )}
                  </article>
                ))}
              </div>
            </div>
          </Card>

          <Card id="users" title="Users" icon={Users} tone="blue" subtitle={`${totalUsers} accounts`} action={(
            <form className="admin-search" onSubmit={search}>
              <SearchInput label="Search users" value={query} onChange={event => setQuery(event.target.value)}
                placeholder="Search name or email" />
              <button type="submit" className="btn btn-secondary btn-sm" disabled={busy}>Search</button>
            </form>
          )}>
            <div className="admin-users">
              <div className="admin-user-list">
                {users.map(user => (
                  <button key={user.id} type="button" className="admin-user" aria-pressed={selected?.id === user.id} onClick={() => chooseUser(user)}>
                    <span className="nav-avatar" aria-hidden="true">{user.firstName?.[0]}{user.lastName?.[0]}</span>
                    <span><strong>{user.firstName} {user.lastName}</strong><small>{user.email}</small></span>
                    <Pill tone={user.isActive ? 'ok' : undefined}>{user.isActive ? 'Active' : 'Inactive'}</Pill>
                  </button>
                ))}
                {!users.length && <EmptyState icon={Users} title="No users found" />}
              </div>

              {!form ? <div className="tile"><EmptyState icon={UserRound} title="Select a user to inspect and edit" /></div> : (
                <div className="tile admin-editor">
                  <header><div><h3>{selected.firstName} {selected.lastName}</h3><small>User #{selected.id}</small></div></header>
                  <div className="admin-fields">
                    <Field label="First name" value={form.firstName} onChange={e => updateForm('firstName', e.target.value)} />
                    <Field label="Last name" value={form.lastName} onChange={e => updateForm('lastName', e.target.value)} />
                    <Field wide label="Email" type="email" value={form.email} onChange={e => updateForm('email', e.target.value)} />
                    <Field label="MovieLens user ID" type="number" value={form.movielensUserId} onChange={e => updateForm('movielensUserId', e.target.value)} />
                    <Field label="Watching frequency">
                      {id => (
                        <select id={id} className="input" value={form.watchingFrequency} onChange={e => updateForm('watchingFrequency', e.target.value)}>
                          <option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option>
                        </select>
                      )}
                    </Field>
                    <Field wide label="Favorite genres">{textArea('favoriteGenres')}</Field>
                    <Field wide label="Favorite TMDB IDs">{textArea('favoriteMovies')}</Field>
                    <Field wide label="Watched TMDB IDs">{textArea('watchedMovies')}</Field>
                  </div>
                  <div className="admin-checks">
                    <label><input type="checkbox" checked={form.includeWatched} onChange={e => updateForm('includeWatched', e.target.checked)} /> Include watched titles</label>
                    <label><input type="checkbox" checked={form.isActive} onChange={e => updateForm('isActive', e.target.checked)} /> Account active</label>
                  </div>
                  <div className="film-buttons">
                    <button type="button" className="btn btn-primary btn-sm" onClick={saveUser} disabled={busy}><Save size={14} /> Save user</button>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={createReset} disabled={busy}><KeyRound size={14} /> Create reset link</button>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={loadDiagnostics} disabled={loadingDiagnostics}>
                      <Waypoints size={14} /> {loadingDiagnostics ? 'Loading model data…' : 'Load ML diagnostics'}
                    </button>
                  </div>
                  {resetLink && (
                    <div className="admin-result">
                      <Field label="One-time reset link">{id => <textarea id={id} className="input" rows={2} readOnly value={resetLink.resetUrl} />}</Field>
                      <small>Expires {new Date(resetLink.expiresAt).toLocaleString()}</small>
                    </div>
                  )}
                  {diagnostics && (
                    <div className="admin-result">
                      <h3>ML profile</h3>
                      <Figures items={[
                        ['Mapped', diagnostics.profile.mapped ? 'Yes' : 'No'],
                        ['Ratings', diagnostics.profile.ratingCount ?? '-'],
                        ['Mean rating', diagnostics.profile.meanRating ?? '-'],
                        ['Method', diagnostics.profile.similarityMethod || '-'],
                      ]} />
                      {diagnostics.profile.message && <p className="note">{diagnostics.profile.message}</p>}
                      {!!diagnostics.profile.similarUsers?.length && (
                        <Table head={['MovieLens user', 'Similarity']}>
                          {diagnostics.profile.similarUsers.map(user => <tr key={user.movieLensUserId}><td>{user.movieLensUserId}</td><td>{user.similarity.toFixed(4)}</td></tr>)}
                        </Table>
                      )}
                      <h3>Recommendation score preview</h3>
                      <ul className="admin-scores">{diagnostics.recommendations.map(movie => (
                        <li key={movie.id}>
                          <span>{movie.title}</span><strong>{movie.recommendationScore?.toFixed(4) ?? '-'}</strong>
                          <small>{Object.entries(movie.scoreComponents || {}).map(([key, value]) => `${key}: ${value ?? 'n/a'}`).join(' | ')}</small>
                        </li>
                      ))}</ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          </Card>

          <Card id="controls" title="Model controls" icon={SlidersHorizontal} tone="orange" subtitle="Create an auditable serving configuration">
            <div className="stack">
              <div className="admin-controls">
                {MODEL_FIELDS.map(([field, label, step]) => (
                  <Field key={field} label={label} type="number" step={step} value={modelForm[field] ?? ''}
                    onChange={e => setModelForm(current => ({ ...current, [field]: e.target.value }))} />
                ))}
                <Field wide label="Change reason" value={modelReason} onChange={e => setModelReason(e.target.value)} placeholder="Why is this configuration changing?" />
              </div>
              <div><button type="button" className="btn btn-primary btn-sm" onClick={saveModel} disabled={busy}><Plus size={14} /> Create and activate version</button></div>
              <Table head={['Version', 'Created', 'Reason', 'Status', 'Action']}>
                {(modelData.versions || []).map(version => (
                  <tr key={version.id}>
                    <td>#{version.id}</td><td>{new Date(version.createdAt).toLocaleString()}</td><td>{version.reason || '-'}</td>
                    <td><Pill tone={version.isActive ? 'ok' : undefined}>{version.isActive ? 'Active' : 'Inactive'}</Pill></td>
                    <td>{!version.isActive && <button type="button" className="btn btn-ghost btn-sm" onClick={() => activateVersion(version.id)}>Activate</button>}</td>
                  </tr>
                ))}
              </Table>
            </div>
          </Card>

          <Card id="audit" title="Audit log" icon={ScrollText} tone="teal" subtitle="Recent administrative changes">
            <Table head={['Time', 'Administrator', 'Action', 'Target', 'Details']}>
              {audit.map(event => (
                <tr key={event.id}>
                  <td>{new Date(event.createdAt).toLocaleString()}</td><td>{event.adminName || event.adminId}</td><td>{event.action}</td>
                  <td>{event.targetName || event.targetUserId || '-'}</td><td className="admin-details">{JSON.stringify(event.details)}</td>
                </tr>
              ))}
            </Table>
          </Card>
        </div>
      </main>
    </div>
  );
}
