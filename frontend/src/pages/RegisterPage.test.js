import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import RegisterPage from './RegisterPage';
import { moviesAPI } from '../api/api';

const mockRegister = jest.fn();
jest.mock('../api/api', () => ({ moviesAPI: { trending: jest.fn(), search: jest.fn() } }));
jest.mock('../context/AuthContext', () => ({ useAuth: () => ({ register: mockRegister }) }));

const films = Array.from({ length: 22 }, (_, i) => ({
  id: i + 1, title: `Film ${i + 1}`, year: 2000, genres: [i === 21 ? 'Horror' : 'Drama'],
}));
const click = name => fireEvent.click(screen.getByRole('button', { name }));
const film = number => screen.getByRole('button', { name: `Film ${number} (2000)` });
const next = () => screen.getByRole('button', { name: 'Continue' });

beforeEach(() => { window.scrollTo = () => {}; });

function toLikes() {
  moviesAPI.trending.mockResolvedValue({ data: films });
  render(<MemoryRouter><RegisterPage /></MemoryRouter>);
  for (const [field, value] of [['Alex', 'A'], ['Smith', 'B'], ['you@example.com', 'a@example.com'],
    ['Min. 8 characters', 'Password123!'], ['Repeat password', 'Password123!']]) {
    fireEvent.change(screen.getByPlaceholderText(field), { target: { value } });
  }
  click('Continue');
}

async function toFilms() {
  toLikes();
  click('Continue');
  await screen.findByText('Film 1');
}

test('five films are needed and twenty are the most', async () => {
  await toFilms();
  for (let i = 1; i <= 4; i += 1) fireEvent.click(film(i));
  expect(next()).toBeDisabled();
  fireEvent.click(film(5));
  expect(next()).toBeEnabled();
  for (let i = 6; i <= 20; i += 1) fireEvent.click(film(i));
  expect(film(21)).toBeDisabled();
  expect(screen.getByRole('status')).toHaveTextContent('20 chosen. That is the maximum');
  click('Remove Film 1');
  expect(film(21)).toBeEnabled();
});

test('films of a chosen genre are suggested first', async () => {
  toLikes();
  click('Horror');
  click('Continue');
  await screen.findByText('Film 1');
  const shown = screen.getAllByRole('button', { pressed: false }).map(button => button.title);
  expect(shown[0]).toBe('Film 22');
});

test.each([
  ['English is preselected', () => {}, ['en']],
  ['any language is an empty list', () => click('Any language'), []],
  ['languages can be added', () => click('Japanese'), ['en', 'ja']],
])('%s', async (_, choose, expected) => {
  mockRegister.mockResolvedValue({});
  toLikes();
  choose();
  click('Continue');
  await screen.findByText('Film 1');
  for (let i = 1; i <= 5; i += 1) fireEvent.click(film(i));
  click('Continue');
  click('Create Account');
  await waitFor(() => expect(mockRegister).toHaveBeenCalledWith(expect.objectContaining({
    preferredLanguages: expected, favoriteMovies: [1, 2, 3, 4, 5],
  })));
});

test('a refused film list leads back to the film step', async () => {
  mockRegister.mockRejectedValue({ response: { data: { error: 'Choose at least 5 favorite films' } } });
  await toFilms();
  for (let i = 1; i <= 5; i += 1) fireEvent.click(film(i));
  click('Continue');
  click('Create Account');
  expect(await screen.findByText('Choose at least 5 favorite films')).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Name some films you love' })).toBeInTheDocument();
});
