import { createContext, useContext, useEffect, useState } from "react";
import api from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const token = localStorage.getItem("smart_survey_token");
    const saved = localStorage.getItem("smart_survey_user");
    if (!token || !saved) return null;
    try {
      return JSON.parse(saved);
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(true);

  const clearAuthState = () => {
    localStorage.removeItem("smart_survey_token");
    localStorage.removeItem("smart_survey_user");
    setUser(null);
  };

  const refreshMe = async () => {
    const token = localStorage.getItem("smart_survey_token");
    if (!token) {
      clearAuthState();
      setLoading(false);
      return null;
    }
    try {
      const res = await api.get("/auth/me");
      setUser(res.data);
      localStorage.setItem("smart_survey_user", JSON.stringify(res.data));
      return res.data;
    } catch {
      clearAuthState();
      return null;
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshMe();

    const handleUnauthorized = () => {
      clearAuthState();
      setLoading(false);
    };

    const handleStorage = (e) => {
      if (e.key === "smart_survey_token" && !e.newValue) {
        clearAuthState();
      }
    };

    const handlePageShow = (e) => {
      const token = localStorage.getItem("smart_survey_token");
      if (!token) {
        clearAuthState();
      } else if (e.persisted) {
        refreshMe();
      }
    };

    window.addEventListener("smart-survey:unauthorized", handleUnauthorized);
    window.addEventListener("storage", handleStorage);
    window.addEventListener("pageshow", handlePageShow);
    return () => {
      window.removeEventListener("smart-survey:unauthorized", handleUnauthorized);
      window.removeEventListener("storage", handleStorage);
      window.removeEventListener("pageshow", handlePageShow);
    };
  }, []);

  const login = async (identifier, password) => {
    const res = await api.post("/auth/login", { identifier, password });
    const { access_token, user: userData } = res.data;
    localStorage.setItem("smart_survey_token", access_token);
    localStorage.setItem("smart_survey_user", JSON.stringify(userData));
    setUser(userData);
    return userData;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } catch {
      // Ignore network errors during logout
    } finally {
      clearAuthState();
    }
  };

  return (
    <AuthContext.Provider value={{ user, setUser, loading, login, logout, refreshMe }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
