import axios from "axios";

const API = axios.create({
  baseURL: "http://localhost:8000",
});

// Attach JWT token to every request automatically
API.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Auth
export const register = (data) => API.post("/auth/register", data);
export const login = (data) => API.post("/auth/login", data);
export const getMe = () => API.get("/auth/me");

// Sessions
export const runSession = (data) => API.post("/sessions/run", data);
export const getHistory = (limit = 20, offset = 0) =>
  API.get(`/sessions/history?limit=${limit}&offset=${offset}`);
export const getSession = (id) => API.get(`/sessions/${id}`);
export const deleteSession = (id) => API.delete(`/sessions/${id}`);
