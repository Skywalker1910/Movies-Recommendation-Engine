import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import PreviewPage from './PreviewPage';

jest.mock('../api/api', () => ({ moviesAPI: { search: jest.fn() }, BASE_URL: '' }));
jest.mock('axios', () => ({ post: jest.fn() }));

test('allows at most six genres, matching the preview endpoint', () => {
  render(<MemoryRouter><PreviewPage /></MemoryRouter>);
  const names = ['Action', 'Adventure', 'Animation', 'Comedy', 'Crime', 'Documentary', 'Drama'];
  const chip = name => screen.getByRole('button', { name });

  names.forEach(name => fireEvent.click(chip(name)));

  expect(screen.getByText('6/6')).toBeInTheDocument();
  expect(chip('Drama')).toBeDisabled();
  expect(chip('Drama')).not.toHaveClass('selected');

  fireEvent.click(chip('Action'));
  expect(chip('Drama')).toBeEnabled();
});
