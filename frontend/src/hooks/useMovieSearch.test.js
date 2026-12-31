import React, { act, useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import useMovieSearch from './useMovieSearch';
import { moviesAPI } from '../api/api';

jest.mock('../api/api', () => ({ moviesAPI: { search: jest.fn() } }));

function SearchHarness() {
  const [query, setQuery] = useState('');
  const { results } = useMovieSearch(query, { delay: 0, minLength: 1 });
  return <><input aria-label="Query" value={query} onChange={event => setQuery(event.target.value)} />
    <div>{results.map(movie => movie.title).join(', ')}</div></>;
}

test('ignores a stale movie search response after the query changes', async () => {
  const pending = {};
  moviesAPI.search.mockImplementation(query => new Promise(resolve => { pending[query] = resolve; }));
  render(<SearchHarness />);

  fireEvent.change(screen.getByRole('textbox', { name: 'Query' }), { target: { value: 'alien' } });
  await waitFor(() => expect(pending.alien).toBeDefined());
  fireEvent.change(screen.getByRole('textbox', { name: 'Query' }), { target: { value: 'aliens' } });
  await waitFor(() => expect(pending.aliens).toBeDefined());

  await act(async () => { pending.aliens({ data: [{ title: 'Aliens' }] }); });
  expect(await screen.findByText('Aliens')).toBeInTheDocument();
  await act(async () => { pending.alien({ data: [{ title: 'Alien' }] }); });
  expect(screen.getByText('Aliens')).toBeInTheDocument();
});
