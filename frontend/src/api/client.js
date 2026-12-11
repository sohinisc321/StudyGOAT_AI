import axios from "axios";

const API = axios.create({
  baseURL: "http://localhost:8000",
});

const sessionExpiryListeners = new Set();

export function onSessionExpired(listener) {
  sessionExpiryListeners.add(listener);
  return () => sessionExpiryListeners.delete(listener);
}

API.interceptors.request.use((config) => {
  if (config.url === "/auth/login" || config.url === "/auth/register") return config;
  const token = localStorage.getItem("token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

API.interceptors.response.use(undefined, (error) => {
  const token = localStorage.getItem("token");
  const sentAuthorization = error.config?.headers?.get("Authorization");
  if (error.response?.status === 401 && token && sentAuthorization === `Bearer ${token}`) {
    localStorage.removeItem("token");
    sessionExpiryListeners.forEach((listener) => listener());
  }
  return Promise.reject(error);
});

export function getApiErrorMessage(error, fallback, fieldLabels = {}) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const entry = detail.find((item) => typeof item?.msg === "string" && item.msg);
    if (entry) {
      const message = entry.msg.replace(/^Value error, /, "");
      const field = Array.isArray(entry.loc) ? entry.loc.at(-1) : undefined;
      const label = Object.hasOwn(fieldLabels, field) ? fieldLabels[field] : undefined;
      return label ? `${label} — ${message}` : message;
    }
  }
  return fallback;
}

// Auth
export const register = (data) => API.post("/auth/register", data);
export const login = (data) => API.post("/auth/login", data);
export const getMe = (signal) => API.get("/auth/me", { signal, timeout: 10_000 });

// Sessions
export const runSession = (data, idempotencyKey) => API.post("/sessions/run", data, {
  headers: { "Idempotency-Key": idempotencyKey },
});
export const getHistory = (limit = 20, offset = 0) =>
  API.get(`/sessions/history?limit=${limit}&offset=${offset}`);
export const getSession = (id) => API.get(`/sessions/${id}`);
export const deleteSession = (id) => API.delete(`/sessions/${id}`);
