import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import MovieDetailsPage from './MovieDetailsPage';
import MovieCard from '../components/MovieCard';
import { moviesAPI, tasteAPI } from '../api/api';

jest.mock('../api/api', () => ({
  moviesAPI: { getById: jest.fn(), similar: jest.fn() },
  tasteAPI: { opened: jest.fn() },
}));
jest.mock('../components/Navbar', () => () => <div />);
jest.mock('../components/FilmActions', () => ({ where }) => <p>from {where.surface || 'nowhere'}</p>);

const film = { id: 7, title: 'Seven', year: 1995, genres: [] };
const show = surface => {
  window.scrollTo = () => {};
  moviesAPI.getById.mockResolvedValue({ data: film });
  moviesAPI.similar.mockResolvedValue({ data: [] });
  tasteAPI.opened.mockResolvedValue({});
  render(
    <MemoryRouter>
      <Routes>
        <Route path="/" element={<MovieCard movie={film} surface={surface} position={4} />} />
        <Route path="/movie/:id" element={<MovieDetailsPage />} />
      </Routes>
    </MemoryRouter>
  );
  fireEvent.click(screen.getAllByText('Seven')[0]);
};

test('opening a film from a list records the list and position once', async () => {
  show('recommended');
  expect(await screen.findByText('from recommended')).toBeInTheDocument();
  await waitFor(() => expect(tasteAPI.opened).toHaveBeenCalledWith(7, { surface: 'recommended', position: 4 }));
  expect(tasteAPI.opened).toHaveBeenCalledTimes(1);
});

test('nothing is recorded for a film opened from elsewhere', async () => {
  show(undefined);
  expect(await screen.findByText('from nowhere')).toBeInTheDocument();
  expect(tasteAPI.opened).not.toHaveBeenCalled();
});
