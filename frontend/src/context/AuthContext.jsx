import { createContext, useContext, useEffect, useRef, useState } from "react";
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
  const refreshSequence = useRef(0);

  const clearAuthState = () => {
    refreshSequence.current += 1;
    localStorage.removeItem("smart_survey_token");
    localStorage.removeItem("smart_survey_user");
    setUser(null);
    setLoading(false);
  };

  const refreshMe = async () => {
    const sequence = ++refreshSequence.current;
    const token = localStorage.getItem("smart_survey_token");
    if (!token) {
      clearAuthState();
      setLoading(false);
      return null;
    }
    try {
      const res = await api.get("/auth/me");
      if (sequence !== refreshSequence.current || localStorage.getItem("smart_survey_token") !== token) return null;
      setUser(res.data);
      localStorage.setItem("smart_survey_user", JSON.stringify(res.data));
      return res.data;
    } catch {
      if (sequence === refreshSequence.current && localStorage.getItem("smart_survey_token") === token) clearAuthState();
      return null;
    } finally {
      if (sequence === refreshSequence.current) setLoading(false);
    }
  };

  useEffect(() => {
    refreshMe();

    const handleUnauthorized = () => {
      clearAuthState();
      setLoading(false);
    };

    const handleStorage = (e) => {
      if (e.key === "smart_survey_token") {
        if (!e.newValue) clearAuthState();
        else { setUser(null); setLoading(true); refreshMe(); }
      }
    };

    const handlePageShow = (e) => {
      const token = localStorage.getItem("smart_survey_token");
      if (!token) {
        clearAuthState();
      } else if (e.persisted) {
        setLoading(true);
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

  useEffect(() => {
    const token = localStorage.getItem("smart_survey_token");
    if (!user || !token) return undefined;
    let timer;
    try {
      const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      const { exp } = JSON.parse(atob(payload.padEnd(Math.ceil(payload.length / 4) * 4, "=")));
      if (!Number.isFinite(exp)) return undefined;
      const expireWhenDue = () => {
        if (localStorage.getItem("smart_survey_token") !== token) return;
        const remaining = exp * 1000 - Date.now();
        if (remaining <= 0) clearAuthState();
        else timer = setTimeout(expireWhenDue, Math.min(remaining, 2147483647));
      };
      expireWhenDue();
    } catch {
      // The server remains the authority and rejects invalid tokens on navigation.
    }
    return () => clearTimeout(timer);
  }, [user]);

  const login = async (identifier, password) => {
    const res = await api.post("/auth/login", { identifier, password });
    const { access_token, user: userData } = res.data;
    refreshSequence.current += 1;
    localStorage.setItem("smart_survey_token", access_token);
    localStorage.setItem("smart_survey_user", JSON.stringify(userData));
    setUser(userData);
    return userData;
  };

  const verifySession = () => {
    setLoading(true);
    return refreshMe();
  };

  const logout = async () => {
    const token = localStorage.getItem("smart_survey_token");
    clearAuthState();
    try {
      if (token) await api.post("/auth/logout", null, { headers: { Authorization: `Bearer ${token}` } });
    } catch {
      // Ignore network errors during logout
    }
  };

  return (
    <AuthContext.Provider value={{ user, setUser, loading, login, logout, refreshMe, verifySession }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
