import { useState, useEffect } from "react";
import { getMe, onSessionExpired } from "../api/client";
import { AuthContext } from "./useAuth";

const signedOut = { user: null, loading: false, restoreFailed: false };
const restoring = { ...signedOut, loading: true };
const restoreFailed = { ...signedOut, restoreFailed: true };

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => localStorage.getItem("token") ? restoring : signedOut);
  const [restoreAttempt, setRestoreAttempt] = useState(0);

  useEffect(() => onSessionExpired(() => setSession(signedOut)), []);

  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) return;
    const controller = new AbortController();
    const isCurrent = () => !controller.signal.aborted && localStorage.getItem("token") === token;

    getMe(controller.signal)
      .then(({ data }) => {
        if (isCurrent()) setSession({ ...signedOut, user: data });
      })
      .catch(() => {
        if (isCurrent()) setSession(restoreFailed);
      });

    return () => controller.abort();
  }, [restoreAttempt]);

  const retrySession = () => {
    setSession(localStorage.getItem("token") ? restoring : signedOut);
    setRestoreAttempt((attempt) => attempt + 1);
  };

  const loginUser = (token, userData) => {
    localStorage.setItem("token", token);
    setSession({ ...signedOut, user: userData });
  };

  const logoutUser = () => {
    localStorage.removeItem("token");
    setSession(signedOut);
  };

  return (
    <AuthContext.Provider value={{ ...session, retrySession, loginUser, logoutUser }}>
      {children}
    </AuthContext.Provider>
  );
}
