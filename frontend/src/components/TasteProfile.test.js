import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import TasteProfile from './TasteProfile';
import { tasteAPI } from '../api/api';

jest.mock('../api/api', () => ({
  tasteAPI: { profile: jest.fn(), erase: jest.fn(), setSurveys: jest.fn() },
}));
jest.mock('../context/AuthContext', () => ({ useAuth: () => ({}) }));

const counts = {
  filmsWatched: 12, minutesWatched: 1500, hoursWatched: 25, filmsWithoutRuntime: 0,
  filmsLiked: 6, filmsRated: 3, basedOn: 13,
};
const badge = changes => ({
  key: 'films-5', name: 'Opening Night', art: 'ticket', description: 'Watch 5 films', target: 5,
  kind: 'habit', progress: 5, earnedAt: '2026-12-01T10:00:00', films: [], ...changes,
});
const data = {
  card: {
    ...counts, ready: true, style: 'The Space Cadet', because: ['6 of your 13 films are science fiction.'],
    genres: [{ name: 'Science Fiction', share: 46 }],
    traits: [{ key: 'range', label: 'Range', value: 70, why: 'Your films cover 9 genres.' }],
  },
  badges: [badge({}), badge({
    key: 'studio:dc', name: 'DC Collector', art: 'dc', kind: 'studio', progress: 1, target: 2, earnedAt: null,
    films: [{ id: 1, title: 'Seen Film', year: 2005, seen: true }, { id: 2, title: 'Open Film', year: 2008, seen: false }],
  })],
  surveysEnabled: true,
};
const show = async (answer = data) => {
  tasteAPI.profile.mockResolvedValue({ data: answer });
  render(<MemoryRouter><TasteProfile name="Alex" version="1" /></MemoryRouter>);
  await screen.findByLabelText('Taste card');
};

test('the card shows the style, the reasons and the counts', async () => {
  await show();
  for (const text of ['The Space Cadet', '6 of your 13 films are science fiction.', 'Your films cover 9 genres.', '46%', '25']) {
    expect(screen.getByText(text)).toBeInTheDocument();
  }
});

test('a new account is told how many films are missing', async () => {
  await show({ ...data, card: { ...counts, ready: false, needed: 1 } });
  expect(screen.getByText(/Add 1 more film you have watched/)).toBeInTheDocument();
});

test('a series badge lists its films and says that only our catalog counts', async () => {
  await show();
  expect(screen.getByText(/films up to 2017 and no TV shows/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /DC Collector/ }));
  expect(screen.getByText(/1 of 2 so far/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open Film' })).toHaveAttribute('href', '/movie/2');
  expect(screen.getAllByLabelText('Seen')).toHaveLength(1);
});

test('rounds can be turned off, and the switch goes back if that fails', async () => {
  tasteAPI.setSurveys.mockRejectedValueOnce({});
  await show();
  const box = screen.getByRole('checkbox');
  fireEvent.click(box);
  expect(tasteAPI.setSurveys).toHaveBeenCalledWith(false);
  expect(await screen.findByText(/Could not save that/)).toBeInTheDocument();
  expect(box).toBeChecked();
});

test('deleting stored data asks first and then reloads the card', async () => {
  tasteAPI.erase.mockResolvedValue({});
  await show();
  fireEvent.click(screen.getByRole('button', { name: 'Delete this data…' }));
  expect(tasteAPI.erase).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
  await waitFor(() => expect(tasteAPI.profile).toHaveBeenCalledTimes(2));
  expect(screen.getByText('Deleted.')).toBeInTheDocument();
});
