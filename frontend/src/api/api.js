import axios from 'axios';

const BASE_URL = process.env.REACT_APP_API_URL ?? '';

const http = axios.create({ baseURL: BASE_URL });
const adminHttp = axios.create({ baseURL: BASE_URL });

// ── Request interceptor: attach Bearer token ──────────────────────────────
http.interceptors.request.use(config => {
  const token = localStorage.getItem('token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// ── Response interceptor: end the session on 401 ──────────────────────────
// Expired and revoked tokens both answer 401. AuthContext listens for the event.
http.interceptors.response.use(
  res => res,
  err => {
    const aboutSession = !/\/auth\/(login|logout)$/.test(err.config?.url ?? '');
    const current = localStorage.getItem('token');
    // A slow request may still carry the token from before a password change;
    // its refusal says nothing about the token stored since.
    const sentCurrent = err.config?.headers?.Authorization === `Bearer ${current}`;
    if (err.response?.status === 401 && aboutSession && current && sentCurrent) {
      localStorage.removeItem('token');
      window.dispatchEvent(new Event('session-ended'));
    }
    return Promise.reject(err);
  }
);

// Administration has an independent credential and request pipeline.
adminHttp.interceptors.request.use(config => {
  const token = sessionStorage.getItem('adminToken');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

adminHttp.interceptors.response.use(
  res => res,
  err => {
    if (err.response?.status === 401 && !err.config?.url?.includes('/admin/auth/login')) {
      sessionStorage.removeItem('adminToken');
      window.dispatchEvent(new Event('admin-auth-invalid'));
    }
    return Promise.reject(err);
  }
);

// ── Auth ──────────────────────────────────────────────────────────────────
export const authAPI = {
    register: data     => http.post('/auth/register', data),
    login:   (em, pw) => http.post('/auth/login', { email: em, password: pw }),
    me:      ()       => http.get('/auth/me'),
    // The token is passed in because it is removed from storage right after.
    logout:  token    => http.post('/auth/logout', null, { headers: { Authorization: `Bearer ${token}` } }),
    resetPassword: data => http.post('/auth/reset-password', data),
};

// ── Movies ────────────────────────────────────────────────────────────────
export const moviesAPI = {
  search:          (q, limit = 10)            => http.get('/movies/search',          { params: { q, limit } }),
  trending:        (limit = 20)               => http.get('/movies/trending',         { params: { limit } }),
  getById:         id                         => http.get(`/movies/${id}`),
  getBatch:        ids                        => http.post('/movies/batch',           { ids }),
  similar:         (id, n = 10)              => http.get(`/movies/similar/${id}`,   { params: { n } }),
  recommendations: (section = 'recommended', n = 20) =>
    http.get('/movies/recommendations', { params: { section, n } }),
};

// ── User ──────────────────────────────────────────────────────────────────
export const userAPI = {
  getProfile:     ()      => http.get('/user/profile'),
  updateProfile:  data    => http.put('/user/profile', data),
  changePassword: data    => http.put('/user/password', data),
  markWatched:    (movieId, where) => http.post('/user/watch', { movieId, ...where }),
  removeWatched:  movieId => http.delete(`/user/watch/${movieId}`),
};

// ── Taste: likes, ratings, badges and quick rounds ────────────────────────
// `where` is { surface, position }: the list a film was opened from, if any.
export const tasteAPI = {
  profile:       ()      => http.get('/user/taste'),
  erase:         ()      => http.delete('/user/taste'),
  feedback:      movieId => http.get(`/user/feedback/${movieId}`),
  setFeedback:   (movieId, change) => http.put(`/user/feedback/${movieId}`, change),
  opened:        (movieId, where)  => http.post('/user/events', { action: 'opened', movieId, ...where }),
  setSurveys:    enabled   => http.put('/user/surveys/settings', { enabled }),
  nextSurvey:    requested => http.post('/user/surveys/next', { requested }),
  startSurvey:   id        => http.post(`/user/surveys/${id}/start`),
  answerSurvey:  (id, answer) => http.post(`/user/surveys/${id}/answers`, answer),
  dismissSurvey: id        => http.post(`/user/surveys/${id}/dismiss`),
};

export const adminAPI = {
  login:         (email, password)        => adminHttp.post('/admin/auth/login', { email, password }),
  me:            ()                       => adminHttp.get('/admin/auth/me'),
  logout:        ()                       => adminHttp.post('/admin/auth/logout'),
  setPassword:   data                     => adminHttp.post('/admin/auth/reset-password', data),
  summary:       ()                       => adminHttp.get('/admin/summary'),
  accounts:      ()                       => adminHttp.get('/admin/accounts'),
  systemHealth:  ()                       => adminHttp.get('/admin/system/health'),
  checkTmdb:     ()                       => adminHttp.post('/admin/integrations/tmdb/check'),
  clearTmdbCache: ()                      => adminHttp.delete('/admin/integrations/tmdb/cache'),
  models:        ()                       => adminHttp.get('/admin/models'),
  verifyModels:  ()                       => adminHttp.post('/admin/models/verify'),
  users:         (q = '', page = 1)      => adminHttp.get('/admin/users', { params: { q, page } }),
  user:          id                       => adminHttp.get(`/admin/users/${id}`),
  updateUser:    (id, data)               => adminHttp.patch(`/admin/users/${id}`, data),
  resetPassword: id                       => adminHttp.post(`/admin/users/${id}/password-reset`),
  mlProfile:     id                       => adminHttp.get(`/admin/users/${id}/ml-profile`),
  recommendations: (id, n = 10)          => adminHttp.get(`/admin/users/${id}/recommendations`, { params: { n } }),
  modelConfig:   ()                       => adminHttp.get('/admin/model-config'),
  createModelConfig: data                 => adminHttp.post('/admin/model-config/versions', data),
  activateModelConfig: id                 => adminHttp.post(`/admin/model-config/versions/${id}/activate`),
  auditLog:      (limit = 50)             => adminHttp.get('/admin/audit-log', { params: { limit } }),
};

export default http;
