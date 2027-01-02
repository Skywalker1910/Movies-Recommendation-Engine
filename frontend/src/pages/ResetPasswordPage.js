import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowRight, KeyRound } from 'lucide-react';
import { authAPI } from '../api/api';
import AuthLayout from '../components/AuthLayout';
import { Field, Notice } from '../components/ui';

export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [complete, setComplete] = useState(false);
  const [loading, setLoading] = useState(false);

  const submit = async event => {
    event.preventDefault();
    setError('');
    if (!token) return setError('This reset link does not contain a token.');
    if (password.length < 8) return setError('Password must contain at least 8 characters.');
    if (password !== confirm) return setError('Passwords do not match.');
    setLoading(true);
    try {
      await authAPI.resetPassword({ token, newPassword: password });
      setComplete(true);
    } catch (err) {
      setError(err.response?.data?.error || 'Password reset failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout title="Reset password" intro={complete ? undefined : 'Choose a new password for your account.'}>
      {complete ? (
        <div className="form">
          <Notice tone="success">Your password has been updated.</Notice>
          <Link to="/login" className="btn btn-primary btn-lg">Continue to sign in <ArrowRight size={17} /></Link>
        </div>
      ) : (
        <form className="form" onSubmit={submit}>
          {error && <Notice tone="error">{error}</Notice>}
          <Field label="New password" type="password" autoComplete="new-password" placeholder="Min. 8 characters"
            value={password} onChange={event => setPassword(event.target.value)} />
          <Field label="Confirm password" type="password" autoComplete="new-password"
            value={confirm} onChange={event => setConfirm(event.target.value)} />
          <button className="btn btn-primary btn-lg" type="submit" disabled={loading}>
            <KeyRound size={17} /> {loading ? 'Resetting…' : 'Reset password'}
          </button>
        </form>
      )}
    </AuthLayout>
  );
}
