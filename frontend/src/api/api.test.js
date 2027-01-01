// axios ships as an ES module that Jest cannot load here, so record the handlers
// api.js registers and call them directly.
const mockHandlers = [];
jest.mock('axios', () => ({
  create: () => ({
    interceptors: {
      request: { use: onRequest => mockHandlers.push({ onRequest }) },
      response: { use: (_ok, onError) => { mockHandlers[mockHandlers.length - 1].onError = onError; } },
    },
  }),
}));

require('./api');
const [{ onRequest, onError }] = mockHandlers;
const ended = jest.fn();

beforeEach(() => {
  localStorage.clear();
  ended.mockClear();
  window.addEventListener('session-ended', ended);
});
afterEach(() => window.removeEventListener('session-ended', ended));

const failure = (status, url, token) => ({
  config: { url, headers: { Authorization: `Bearer ${token}` } },
  response: { status },
});

test('a refused session is cleared and announced once', async () => {
  localStorage.setItem('token', 'old');
  await expect(onError(failure(401, '/user/profile', 'old'))).rejects.toBeTruthy();
  await expect(onError(failure(401, '/movies/recommendations', 'old'))).rejects.toBeTruthy();
  expect(localStorage.getItem('token')).toBeNull();
  expect(ended).toHaveBeenCalledTimes(1);
});

test('a late answer to the old token does not end the session that replaced it', async () => {
  localStorage.setItem('token', 'new');
  await expect(onError(failure(401, '/movies/recommendations', 'old'))).rejects.toBeTruthy();
  expect(localStorage.getItem('token')).toBe('new');
  expect(ended).not.toHaveBeenCalled();
});

test('other refusals, such as a wrong current password, keep the session', async () => {
  localStorage.setItem('token', 'old');
  await expect(onError(failure(403, '/user/password', 'old'))).rejects.toBeTruthy();
  await expect(onError(failure(401, '/auth/login', 'old'))).rejects.toBeTruthy();
  expect(localStorage.getItem('token')).toBe('old');
  expect(ended).not.toHaveBeenCalled();
});

test('each request carries the token stored at that moment', () => {
  localStorage.setItem('token', 'new');
  expect(onRequest({ headers: {} }).headers.Authorization).toBe('Bearer new');
});
