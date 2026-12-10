import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { useAuth } from "./context/useAuth";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Study from "./pages/Study";
import History from "./pages/History";
import SessionDetail from "./pages/SessionDetail";

function AuthRoute({ children, requireUser = false }) {
  const { user, loading, restoreFailed, retrySession } = useAuth();
  if (loading) return (
    <div className="min-h-screen flex items-center justify-center bg-stone-950">
      <div className="text-amber-400 text-2xl font-mono animate-pulse">loading...</div>
    </div>
  );
  if (restoreFailed) return (
    <main className="min-h-screen flex flex-col items-center justify-center gap-4 bg-stone-950 px-4 text-stone-100">
      <p role="status">Could not verify your session. Check your connection and try again.</p>
      <button type="button" onClick={retrySession} className="rounded-lg bg-amber-400 px-4 py-2 text-stone-950">
        Retry
      </button>
    </main>
  );
  if (requireUser && !user) return <Navigate to="/login" replace />;
  if (!requireUser && user) return <Navigate to="/study" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<AuthRoute><Login /></AuthRoute>} />
          <Route path="/register" element={<AuthRoute><Register /></AuthRoute>} />
          <Route path="/study" element={<AuthRoute requireUser><Study /></AuthRoute>} />
          <Route path="/history" element={<AuthRoute requireUser><History /></AuthRoute>} />
          <Route path="/history/:id" element={<AuthRoute requireUser><SessionDetail /></AuthRoute>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
