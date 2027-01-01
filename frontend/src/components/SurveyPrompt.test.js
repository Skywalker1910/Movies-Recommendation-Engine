import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import SurveyPrompt, { requestRound } from './SurveyPrompt';
import { tasteAPI } from '../api/api';

const mockAuth = { user: { id: 1 }, refreshUser: jest.fn() };
jest.mock('../api/api', () => ({
  tasteAPI: {
    nextSurvey: jest.fn(), startSurvey: jest.fn(), answerSurvey: jest.fn(),
    dismissSurvey: jest.fn(), setSurveys: jest.fn(),
  },
}));
jest.mock('../context/AuthContext', () => ({ useAuth: () => mockAuth }));

const film = (id, title) => ({ id, title, year: 1999, genres: ['Drama'] });
const survey = {
  id: 9, title: 'A Mixed Bag', intro: 'Five films we think you know.',
  items: [
    { position: 0, film: film(1, 'First Film'), other: null },
    { position: 1, film: film(2, 'Left Film'), other: film(3, 'Right Film') },
  ],
};
const click = name => fireEvent.click(screen.getByRole('button', { name }));

beforeEach(() => {
  mockAuth.user = { id: 1 };
  tasteAPI.startSurvey.mockResolvedValue({});
  tasteAPI.answerSurvey.mockResolvedValue({ data: {} });
  tasteAPI.dismissSurvey.mockResolvedValue({});
  tasteAPI.setSurveys.mockResolvedValue({});
  tasteAPI.nextSurvey.mockResolvedValue({ data: { survey } });
});
afterEach(() => jest.useRealTimers());

const show = (path = '/dashboard') => render(
  <MemoryRouter initialEntries={[path]}><SurveyPrompt /></MemoryRouter>
);
const pass = seconds => act(async () => { jest.advanceTimersByTime(seconds * 1000); });

test('a round is offered later, not at once, and never as a modal', async () => {
  jest.useFakeTimers();
  show();
  await pass(24);
  expect(tasteAPI.nextSurvey).not.toHaveBeenCalled();
  await pass(52);
  expect(tasteAPI.nextSurvey).toHaveBeenCalledWith(false);
  expect(screen.getByText('A Mixed Bag')).toBeInTheDocument();
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(document.body).toHaveFocus();
});

test('nothing is offered on other pages, when none is due, or when signed out', async () => {
  jest.useFakeTimers();
  const { unmount } = show('/profile');
  await pass(200);
  expect(tasteAPI.nextSurvey).not.toHaveBeenCalled();
  unmount();
  tasteAPI.nextSurvey.mockResolvedValue({ data: { survey: null, retryAfterSeconds: null } });
  const second = show();
  await pass(600);
  expect(tasteAPI.nextSurvey).toHaveBeenCalledTimes(1);
  expect(screen.queryByLabelText('Quick round')).not.toBeInTheDocument();
  second.unmount();
  mockAuth.user = null;
  show();
  await pass(600);
  expect(tasteAPI.nextSurvey).toHaveBeenCalledTimes(1);
});

test('"Do not ask again" turns rounds off and closes the card', async () => {
  jest.useFakeTimers();
  show();
  await pass(76);
  click('Do not ask again');
  expect(tasteAPI.setSurveys).toHaveBeenCalledWith(false);
  expect(tasteAPI.dismissSurvey).toHaveBeenCalledWith(9);
  expect(screen.queryByLabelText('Quick round')).not.toBeInTheDocument();
});

test('a requested round goes through rating, a pair and the end', async () => {
  const changed = jest.fn();
  window.addEventListener('taste-changed', changed);
  show('/profile');
  act(() => requestRound());
  await screen.findByText('First Film');
  expect(tasteAPI.nextSurvey).toHaveBeenCalledWith(true);
  click('Seen it');
  click('1 star: Disliked it'); // the second half of a double click
  expect(tasteAPI.answerSurvey).not.toHaveBeenCalled();
  await waitFor(() => expect(screen.getByRole('button', { name: '4 stars: Liked it' })).toBeEnabled());
  click('4 stars: Liked it');
  await screen.findByText('Left Film');
  expect(tasteAPI.answerSurvey).toHaveBeenLastCalledWith(9, { position: 0, response: 'seen', rating: 4 });
  await waitFor(() => expect(screen.getByRole('button', { name: /Right Film/ })).toBeEnabled());
  click(/Right Film/);
  await screen.findByText(/1 film rated/);
  expect(tasteAPI.answerSurvey).toHaveBeenLastCalledWith(9, { position: 1, response: 'second', rating: null });
  expect(changed).toHaveBeenCalledTimes(1);
  click('Done');
  expect(tasteAPI.dismissSurvey).not.toHaveBeenCalled();
  window.removeEventListener('taste-changed', changed);
});

test('a failed answer stays on the question', async () => {
  tasteAPI.answerSurvey.mockRejectedValue({});
  show('/profile');
  act(() => requestRound());
  await screen.findByText('First Film');
  click('Not seen');
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save that');
  await waitFor(() => expect(screen.getByRole('button', { name: 'Not seen' })).toBeEnabled());
});
