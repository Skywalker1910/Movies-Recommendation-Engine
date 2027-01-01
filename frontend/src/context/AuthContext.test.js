import { act, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider, useAuth } from './AuthContext';
import LoginPage from '../pages/LoginPage';
import { authAPI, userAPI } from '../api/api';

jest.mock('../api/api', () => ({
  authAPI: { me: jest.fn() },
  userAPI: { changePassword: jest.fn() },
}));

let auth;
function Page() {
  auth = useAuth();
  return auth.user ? <p>Signed in</p> : <LoginPage />;
}

beforeEach(async () => {
  localStorage.setItem('token', 'old');
  authAPI.me.mockResolvedValue({ data: { firstName: 'Test' } });
  render(<MemoryRouter><AuthProvider><Page /></AuthProvider></MemoryRouter>);
  expect(await screen.findByText('Signed in')).toBeInTheDocument();
});
afterEach(() => localStorage.clear());

test('a password change stores the new token and stays signed in', async () => {
  userAPI.changePassword.mockResolvedValue({ data: { token: 'new' } });
  await act(() => auth.changePassword({ currentPassword: 'a', newPassword: 'b' }));
  expect(localStorage.getItem('token')).toBe('new');
  expect(screen.getByText('Signed in')).toBeInTheDocument();
});

test('a refused session leads to the sign-in page with an explanation', () => {
  act(() => { window.dispatchEvent(new Event('session-ended')); });
  expect(screen.getByRole('status')).toHaveTextContent('Your session has ended');
});
