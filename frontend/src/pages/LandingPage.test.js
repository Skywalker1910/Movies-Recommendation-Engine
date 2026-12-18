import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import LandingPage from './LandingPage';

test('prioritizes onboarding and expands linked research details', () => {
  render(<MemoryRouter><LandingPage /></MemoryRouter>);

  expect(screen.getByRole('heading', { name: 'Find your next favorite film.' })).toBeInTheDocument();
  expect(screen.getAllByRole('link', { name: /Create your profile/i })[0]).toHaveAttribute('href', '/register');
  expect(screen.getByRole('link', { name: 'Try a preview' })).toHaveAttribute('href', '/preview');

  const datasetCard = screen.getByText('Ratings and movie metadata').closest('details');
  expect(datasetCard).not.toHaveAttribute('open');
  fireEvent.click(within(datasetCard).getByText('Ratings and movie metadata'));
  expect(datasetCard).toHaveAttribute('open');
  expect(within(datasetCard).getByRole('link', { name: /Explore the dataset/ }))
    .toHaveAttribute('href', 'https://github.com/Skywalker1910/Movies-Recommendation-Engine/blob/main/documents/data_science/01_eda_movielens.md');
});
