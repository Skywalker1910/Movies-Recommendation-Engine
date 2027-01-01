import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowRight, KeyRound, ShieldCheck } from 'lucide-react';
import AuthLayout from '../components/AuthLayout';
import { Field, Notice } from '../components/ui';
import { adminAPI } from '../api/api';

export default function AdminPasswordSetupPage() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [complete, setComplete] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async event => {
    event.preventDefault();
    setError('');
    if (!token) return setError('This setup link does not contain a token.');
    if (password.length < 12) return setError('Use at least 12 characters.');
    if (password !== confirmation) return setError('Passwords do not match.');
    setBusy(true);
    try {
      await adminAPI.setPassword({ token, newPassword: password });
      sessionStorage.removeItem('adminToken');
      setComplete(true);
    } catch (err) {
      setError(err.response?.data?.error || 'Administrator password setup failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout theme="admin" title={complete ? 'Password configured' : 'Set administrator password'}
      above={<p className="eyebrow"><ShieldCheck size={14} /> Administrator setup</p>}>
      {complete ? (
        <div className="form">
          <Notice tone="success">Your isolated administrator credential is ready.</Notice>
          <Link to="/admin" className="btn btn-primary btn-lg">Continue to admin login <ArrowRight size={17} /></Link>
        </div>
      ) : (
        <form className="form" onSubmit={submit}>
          {error && <Notice tone="error">{error}</Notice>}
          <Field label="New password" type="password" autoComplete="new-password" placeholder="Min. 12 characters"
            value={password} onChange={event => setPassword(event.target.value)} />
          <Field label="Confirm password" type="password" autoComplete="new-password"
            value={confirmation} onChange={event => setConfirmation(event.target.value)} />
          <button type="submit" className="btn btn-primary btn-lg" disabled={busy}>
            <KeyRound size={17} /> {busy ? 'Saving…' : 'Set administrator password'}
          </button>
        </form>
      )}
    </AuthLayout>
  );
}
