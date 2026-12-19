/**
 * Centralized API client for the FastAPI backend.
 * Uses Vite proxy (`/api` -> `http://localhost:8000`) in development.
 */

const TOKEN_KEY = 'ai_study_token';
const USER_KEY = 'ai_study_user';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';

export const authStorage = {
  getToken: () => localStorage.getItem(TOKEN_KEY),
  setSession: (token, user) => {
    localStorage.setItem(TOKEN_KEY, token);
    if (user) localStorage.setItem(USER_KEY, JSON.stringify(user));
  },
  getUser: () => {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  },
  clear: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  },
};

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = authStorage.getToken();
  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }

  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  if (!isFormData && options.body !== undefined && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const contentType = res.headers.get('content-type') || '';
  const payload = contentType.includes('application/json')
    ? await res.json().catch(() => ({}))
    : { detail: await res.text().catch(() => '') };

  if (!res.ok) {
    if (res.status === 401 && !path.startsWith('/auth/login') && !path.startsWith('/auth/register')) {
      authStorage.clear();
      window.dispatchEvent(new Event('auth:expired'));
    }
    const detail = payload?.detail;
    const message =
      (typeof detail === 'string' && detail) ||
      (Array.isArray(detail) && detail.map((d) => d.msg || String(d)).join(', ')) ||
      payload?.message ||
      `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }

  return payload;
}

export const api = {
  health: () => request('/health'),

  auth: {
    register: async (name, email, password) => {
      const data = await request('/auth/register', {
        method: 'POST',
        body: JSON.stringify({ name, email, password }),
      });
      authStorage.setSession(data.access_token, data.user);
      return data;
    },
    login: async (email, password) => {
      const data = await request('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      authStorage.setSession(data.access_token, data.user);
      return data;
    },
    me: () => request('/auth/me'),
  },

  documents: {
    list: () => request('/documents'),
    get: (id) => request(`/documents/${id}`),
    chunks: (id) => request(`/documents/${id}/chunks`),
    upload: (file) => {
      const formData = new FormData();
      formData.append('file', file);
      return request('/documents/upload', { method: 'POST', body: formData });
    },
    reprocess: (id) => request(`/documents/${id}/reprocess`, { method: 'POST' }),
    delete: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
  },

  chat: {
    send: ({ message, document_ids = [], conversation_id = null, difficulty_level = 'intermediate' }) =>
      request('/chat', {
        method: 'POST',
        body: JSON.stringify({ message, document_ids, conversation_id, difficulty_level }),
      }),
    listConversations: () => request('/conversations'),
    getConversation: (id) => request(`/conversations/${id}`),
    deleteConversation: (id) => request(`/conversations/${id}`, { method: 'DELETE' }),
  },

  quizzes: {
    list: () => request('/quizzes'),
    get: (id) => request(`/quizzes/${id}`),
    generate: (payload) =>
      request('/quizzes/generate', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    submit: (quizId, answers) =>
      request(`/quizzes/${quizId}/submit`, {
        method: 'POST',
        body: JSON.stringify({ answers }),
      }),
    listAttempts: () => request('/quizzes/attempts'),
    getAttempt: (id) => request(`/quizzes/attempts/${id}`),
    delete: (id) => request(`/quizzes/${id}`, { method: 'DELETE' }),
  },

  progress: {
    summary: () => request('/progress/summary'),
  },

  studyPlans: {
    list: () => request('/study-plans'),
    get: (id) => request(`/study-plans/${id}`),
    create: (payload) =>
      request('/study-plans', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    updateTask: (planId, taskId, status) =>
      request(`/study-plans/${planId}/tasks/${taskId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      }),
    delete: (id) => request(`/study-plans/${id}`, { method: 'DELETE' }),
  },

  assistant: {
    route: (payload) =>
      request('/assistant/route', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
  },
};
