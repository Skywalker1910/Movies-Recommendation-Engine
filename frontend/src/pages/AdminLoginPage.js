import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ShieldCheck } from 'lucide-react';
import AuthLayout from '../components/AuthLayout';
import { Field, Notice } from '../components/ui';
import { useAdminAuth } from '../context/AdminAuthContext';

export default function AdminLoginPage() {
  const { login } = useAdminAuth();
  const [form, setForm] = useState({ email: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async event => {
    event.preventDefault();
    setError('');
    setBusy(true);
    try {
      await login(form.email, form.password);
    } catch (err) {
      setError(err.response?.data?.error || 'Administrator sign-in failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout theme="admin" title="Administrator access"
      above={<p className="eyebrow"><ShieldCheck size={14} /> Restricted system</p>}
      intro="Use the credentials assigned to your separate administrator account."
      below={<Link to="/"><ArrowLeft size={14} /> Return to the application</Link>}>
      <form className="form" onSubmit={submit}>
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Administrator email" type="email" required autoComplete="username" value={form.email}
          onChange={event => setForm(current => ({ ...current, email: event.target.value }))} />
        <Field label="Password" type="password" required autoComplete="current-password" value={form.password}
          onChange={event => setForm(current => ({ ...current, password: event.target.value }))} />
        <button className="btn btn-primary btn-lg" type="submit" disabled={busy}>
          <ShieldCheck size={17} /> {busy ? 'Authenticating…' : 'Access admin center'}
        </button>
      </form>
    </AuthLayout>
  );
}
