import React from 'react';
import { useAdminAuth } from '../context/AdminAuthContext';
import AdminLoginPage from '../pages/AdminLoginPage';
import { LoadingPage } from './ui';

export default function AdminRoute({ children }) {
  const { admin, loading } = useAdminAuth();

  if (loading) return <LoadingPage />;
  return admin ? children : <AdminLoginPage />;
}
