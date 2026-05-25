import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import Navbar from "../components/Navbar";
import { getHistory, deleteSession } from "../api/client";

const LOAD_COLORS = {
  light: "text-emerald-400 bg-emerald-400/10",
  medium: "text-amber-400 bg-amber-400/10",
  heavy: "text-red-400 bg-red-400/10",
};

function formatDate(iso) {
  const utc = iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z";
  return new Date(utc).toLocaleDateString("en-IN", {
    day: "numeric", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

export default function History() {
  const [sessions, setSessions] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState(null);

  useEffect(() => {
    getHistory()
      .then((res) => {
        setSessions(res.data.sessions);
        setTotal(res.data.total);
      })
      .finally(() => setLoading(false));
  }, []);

  const handleDelete = async (e, id) => {
    e.preventDefault();
    e.stopPropagation();
    if (!confirm("Delete this session?")) return;
    setDeletingId(id);
    try {
      await deleteSession(id);
      setSessions((prev) => prev.filter((s) => s.id !== id));
      setTotal((t) => t - 1);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="min-h-screen bg-stone-950 text-stone-100">
      <Navbar />
      <main className="max-w-3xl mx-auto px-6 py-10">
        <div className="mb-8 flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-black tracking-tight">Study history</h1>
            <p className="text-stone-500 text-sm mt-1">
              {total} session{total !== 1 ? "s" : ""} recorded
            </p>
          </div>
          <Link to="/study"
            className="px-4 py-2 bg-amber-400 text-stone-950 rounded-xl font-black text-sm hover:bg-amber-300 transition-all">
            New session →
          </Link>
        </div>

        {loading && (
          <div className="text-stone-500 text-sm animate-pulse">Loading sessions...</div>
        )}

        {!loading && sessions.length === 0 && (
          <div className="text-center py-24">
            <div className="text-5xl mb-4">📭</div>
            <p className="text-stone-400 font-medium">No sessions yet.</p>
            <Link to="/study" className="text-amber-400 text-sm hover:underline mt-2 inline-block">
              Start your first session →
            </Link>
          </div>
        )}

        <div className="space-y-3">
          {sessions.map((session) => (
            <Link key={session.id} to={`/history/${session.id}`}
              className="block p-5 rounded-xl border border-stone-800 bg-stone-900/40 hover:border-stone-600 hover:bg-stone-900/80 transition-all group">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <p className="text-stone-100 font-semibold text-sm truncate group-hover:text-amber-400 transition-colors">
                    {session.exam_topic}
                  </p>
                  <p className="text-stone-500 text-xs mt-1 font-mono">
                    {formatDate(session.created_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {session.load_decision && (
                    <span className={`text-xs font-bold px-2 py-0.5 rounded-full uppercase ${LOAD_COLORS[session.load_decision] || ""}`}>
                      {session.load_decision}
                    </span>
                  )}
                  {session.total_tokens && (
                    <span className="text-xs text-stone-600 font-mono hidden sm:block">
                      {session.total_tokens.toLocaleString()} tokens
                    </span>
                  )}
                  <button
                    onClick={(e) => handleDelete(e, session.id)}
                    disabled={deletingId === session.id}
                    className="text-stone-700 hover:text-red-400 transition-colors text-lg leading-none p-1 opacity-0 group-hover:opacity-100"
                    title="Delete session"
                  >
                    ×
                  </button>
                </div>
              </div>
            </Link>
          ))}
        </div>
      </main>
    </div>
  );
}
