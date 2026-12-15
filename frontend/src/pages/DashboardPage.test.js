import React, { act } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import DashboardPage from './DashboardPage';
import { moviesAPI } from '../api/api';

jest.mock('../api/api', () => ({
  moviesAPI: { recommendations: jest.fn(), trending: jest.fn() },
}));
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: { firstName: 'Test' } }),
}));
jest.mock('../components/Navbar', () => () => <div />);
jest.mock('../components/MovieCard', () => () => <div />);

const recommended = Array.from({ length: 8 }, (_, index) => ({
  id: index + 1,
  title: `Movie ${index + 1}`,
  poster_url: `https://example.invalid/${index + 1}.jpg`,
  genres: ['Drama'],
  vote_average: 8,
}));

test('rotates through at most seven personalized featured movies and wraps', async () => {
  moviesAPI.recommendations.mockImplementation(section => Promise.resolve({
    data: section === 'recommended' ? recommended : [],
  }));
  moviesAPI.trending.mockResolvedValue({ data: [] });

  render(<MemoryRouter><DashboardPage /></MemoryRouter>);
  expect(await screen.findByRole('heading', { name: 'Movie 1', level: 1 })).toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: /^Show Movie/ })).toHaveLength(7);

  fireEvent.click(screen.getByRole('button', { name: 'Previous featured movie' }));
  expect(screen.getByRole('heading', { name: 'Movie 7', level: 1 })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Next featured movie' }));
  expect(screen.getByRole('heading', { name: 'Movie 1', level: 1 })).toBeInTheDocument();
  expect(moviesAPI.trending).not.toHaveBeenCalled();
});

test('advances automatically and pauses on hover', async () => {
  moviesAPI.recommendations.mockImplementation(section => Promise.resolve({
    data: section === 'recommended' ? recommended : [],
  }));
  moviesAPI.trending.mockResolvedValue({ data: [] });

  const { unmount } = render(<MemoryRouter><DashboardPage /></MemoryRouter>);
  const title = await screen.findByRole('heading', { name: 'Movie 1', level: 1 });
  const hero = title.closest('.hero');
  fireEvent.mouseEnter(hero);
  jest.useFakeTimers();
  try {
    act(() => jest.advanceTimersByTime(7000));
    expect(screen.getByRole('heading', { name: 'Movie 1', level: 1 })).toBeInTheDocument();
    fireEvent.mouseLeave(hero);
    act(() => jest.advanceTimersByTime(7000));
    expect(screen.getByRole('heading', { name: 'Movie 2', level: 1 })).toBeInTheDocument();
  } finally {
    unmount();
    jest.useRealTimers();
  }
});
