import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import FilmActions from './FilmActions';
import { tasteAPI, userAPI } from '../api/api';

const mockRefresh = jest.fn();
let mockWatched;
jest.mock('../api/api', () => ({
  tasteAPI: { feedback: jest.fn(), setFeedback: jest.fn() },
  userAPI: { markWatched: jest.fn(), removeWatched: jest.fn() },
}));
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: { watchedMovies: mockWatched }, refreshUser: mockRefresh }),
}));

const where = { surface: 'recommended', position: 3 };
const state = changes => ({ data: { liked: false, rating: null, notInterested: false, favorite: false, ...changes } });
const click = name => fireEvent.click(screen.getByRole('button', { name }));

async function open(changes = {}, watched = []) {
  mockWatched = watched;
  tasteAPI.feedback.mockResolvedValue(state(changes));
  render(<FilmActions movieId={7} where={where} />);
  await waitFor(() => expect(tasteAPI.feedback).toHaveBeenCalledWith(7));
}

test('a like is saved with the list it came from and announces new badges', async () => {
  const earned = jest.fn();
  window.addEventListener('badges-earned', earned);
  tasteAPI.setFeedback.mockResolvedValue(
    { data: { ...state({ liked: true }).data, newBadges: [{ key: 'films-5' }] } });
  await open();
  click('Like');
  expect(await screen.findByRole('button', { name: 'Liked' })).toHaveAttribute('aria-pressed', 'true');
  expect(tasteAPI.setFeedback).toHaveBeenCalledWith(7, { liked: true, ...where });
  expect(earned).toHaveBeenCalledTimes(1);
  expect(mockRefresh).toHaveBeenCalled();
  window.removeEventListener('badges-earned', earned);
});

test('stars rate the film and the current rating can be taken back', async () => {
  tasteAPI.setFeedback.mockResolvedValueOnce(state({ rating: 4 })).mockResolvedValueOnce(state());
  await open();
  click('4 stars: Liked it');
  await waitFor(() => expect(screen.getByRole('button', { name: /^4 stars/ })).toHaveAttribute('aria-pressed', 'true'));
  await waitFor(() => expect(screen.getByRole('button', { name: /^4 stars/ })).toBeEnabled());
  click('4 stars: Liked it');
  await waitFor(() => expect(tasteAPI.setFeedback).toHaveBeenLastCalledWith(7, { rating: null, ...where }));
});

test('unwatching a film clears its rating on the page', async () => {
  userAPI.removeWatched.mockResolvedValue({ data: {} });
  await open({ rating: 5 }, [7]);
  await waitFor(() => expect(screen.getByRole('button', { name: /^5 stars/ })).toHaveAttribute('aria-pressed', 'true'));
  click(/Watched — Remove/);
  await waitFor(() => expect(screen.getByRole('button', { name: /^5 stars/ })).toHaveAttribute('aria-pressed', 'false'));
});

test('a failed save changes nothing and says so', async () => {
  tasteAPI.setFeedback.mockRejectedValue({});
  await open();
  click('Not interested');
  expect(await screen.findByText(/Could not save that/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Not interested' })).toHaveAttribute('aria-pressed', 'false');
});
