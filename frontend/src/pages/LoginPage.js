import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { LogIn } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import AuthLayout from '../components/AuthLayout';
import { Field, Notice } from '../components/ui';

export default function LoginPage() {
  const { login, sessionEnded } = useAuth();
  const navigate     = useNavigate();
  const [form, setForm]   = useState({ email: '', password: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const set = key => e => setForm(f => ({ ...f, [key]: e.target.value }));

  const handleSubmit = async e => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await login(form.email, form.password);
      navigate('/dashboard', { replace: true });
    } catch (err) {
      setError(err.response?.data?.error || 'Login failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout title="Welcome back" intro="Sign in to see your personalised recommendations."
      below={<>Don't have an account? <Link to="/register">Create one</Link></>}>
      <form className="form" onSubmit={handleSubmit}>
        {error && <Notice tone="error">{error}</Notice>}
        {!error && sessionEnded && <Notice>Your session has ended. Please sign in again.</Notice>}
        <Field label="Email" type="email" required placeholder="you@example.com" autoComplete="email"
          value={form.email} onChange={set('email')} />
        <Field label="Password" type="password" required placeholder="••••••••" autoComplete="current-password"
          value={form.password} onChange={set('password')} />
        <button type="submit" className="btn btn-primary btn-lg" disabled={loading}>
          <LogIn size={17} /> {loading ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </AuthLayout>
  );
}
