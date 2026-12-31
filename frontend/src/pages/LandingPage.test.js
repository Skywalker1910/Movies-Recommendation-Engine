import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import LandingPage from './LandingPage';
import results from '../content/modelResults.json';

beforeEach(() => render(<MemoryRouter><LandingPage /></MemoryRouter>));

test('offers sign-up, preview and sign-in in that order', () => {
  expect(screen.getByRole('heading', { name: 'Find your next favorite film.' })).toBeInTheDocument();
  const create = screen.getByRole('link', { name: /Create your profile/i });
  const preview = screen.getByRole('link', { name: /Try the preview/i });
  const signIn = screen.getByRole('link', { name: /Sign in to your account/i });
  expect(create).toHaveAttribute('href', '/register');
  expect(preview).toHaveAttribute('href', '/preview');
  expect(signIn).toHaveAttribute('href', '/login');
  expect(create.compareDocumentPosition(preview) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(preview.compareDocumentPosition(signIn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test('describes the data and models, with scores taken from the results file', () => {
  ['MovieLens ratings and film metadata', 'From a baseline to an item model',
    'A network that works for new users'].forEach(title =>
    expect(screen.getByRole('heading', { name: title })).toBeInTheDocument());
  const hybrid = results.models['EASE + Mult-VAE + recency']['ndcg@10'][0];
  expect(screen.getByText(hybrid.toFixed(3))).toBeInTheDocument();
  expect(screen.getByText(/It is not a live A\/B test/)).toBeInTheDocument();
});
