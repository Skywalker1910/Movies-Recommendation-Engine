import React, { createContext, useContext, useState, useCallback, useEffect } from 'react';
import { authAPI, userAPI } from '../api/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser]       = useState(null);
  const [token, setToken]     = useState(() => localStorage.getItem('token'));
  const [loading, setLoading] = useState(!!localStorage.getItem('token'));
  // True after the server refused the session, so the sign-in page can say why.
  const [sessionEnded, setSessionEnded] = useState(false);

  const startSession = useCallback((newToken, newUser) => {
    localStorage.setItem('token', newToken);
    setToken(newToken);
    if (newUser) setUser(newUser);
    setSessionEnded(false);
  }, []);

  useEffect(() => {
    const onEnded = () => { setToken(null); setUser(null); setSessionEnded(true); };
    window.addEventListener('session-ended', onEnded);
    return () => window.removeEventListener('session-ended', onEnded);
  }, []);

  // On mount: validate stored token
  useEffect(() => {
    if (!token) { setLoading(false); return; }
    authAPI.me()
      .then(res => setUser(res.data))
      .catch(() => { localStorage.removeItem('token'); setToken(null); })
      .finally(() => setLoading(false));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const login = useCallback(async (email, password) => {
    const res = await authAPI.login(email, password);
    startSession(res.data.token, res.data.user);
    return res.data.user;
  }, [startSession]);

  const register = useCallback(async (formData) => {
    const res = await authAPI.register(formData);
    startSession(res.data.token, res.data.user);
    return res.data.user;
  }, [startSession]);

  // The server ends every session on a password change and returns a new token
  // for this one.
  const changePassword = useCallback(async (passwords) => {
    const res = await userAPI.changePassword(passwords);
    startSession(res.data.token);
  }, [startSession]);

  const logout = useCallback(() => {
    // Revoke on the server too. Signing out here must not wait for, or depend on, it.
    const current = localStorage.getItem('token');
    if (current) authAPI.logout(current)?.catch(() => {});
    localStorage.removeItem('token');
    setToken(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const res = await authAPI.me();
      setUser(res.data);
    } catch (_) {}
  }, []);

  return (
    <AuthContext.Provider value={{
      user, token, loading, sessionEnded, login, register, logout, refreshUser, changePassword,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within <AuthProvider>');
  return ctx;
}
