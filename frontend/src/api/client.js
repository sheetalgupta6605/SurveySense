import axios from "axios";
import { resolveApiBaseUrl } from "./apiBaseUrl";

export const BACKEND_ORIGIN = import.meta.env.VITE_BACKEND_ORIGIN || "";
const API_BASE_URL = resolveApiBaseUrl(
  import.meta.env.VITE_API_BASE_URL,
  BACKEND_ORIGIN,
  window.location.hostname
);

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("smart_survey_token");
  if (token && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const url = error.config?.url || "";
      const sentToken = error.config?.headers?.Authorization?.replace(/^Bearer\s+/i, "");
      if (!url.includes("/auth/login") && !url.includes("/auth/register") && sentToken && sentToken === localStorage.getItem("smart_survey_token")) {
        localStorage.removeItem("smart_survey_token");
        localStorage.removeItem("smart_survey_user");
        window.dispatchEvent(new Event("smart-survey:unauthorized"));
      }
    }
    return Promise.reject(error);
  }
);

export function resolveFileUrl(path) {
  if (!path) return null;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${BACKEND_ORIGIN}${path}`;
}

export function extractErrorMessage(err, fallback = "An unexpected error occurred.") {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  }
  return err?.message || fallback;
}

export default api;
