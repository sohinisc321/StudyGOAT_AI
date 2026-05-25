import { useState, useEffect } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import Navbar from "../components/Navbar";
import AgentCard from "../components/AgentCard";
import { getSession, deleteSession } from "../api/client";

const LOAD_COLORS = {
  light: "text-emerald-400 bg-emerald-400/10 border-emerald-400/30",
  medium: "text-amber-400 bg-amber-400/10 border-amber-400/30",
  heavy: "text-red-400 bg-red-400/10 border-red-400/30",
};

function formatDate(iso) {
  const utc = iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z";
  return new Date(utc).toLocaleDateString("en-IN", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

export default function SessionDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    getSession(id)
      .then((res) => setSession(res.data))
      .catch(() => setError("Session not found."))
      .finally(() => setLoading(false));
  }, [id]);

  const handleDelete = async () => {
    if (!confirm("Delete this session permanently?")) return;
    await deleteSession(id);
    navigate("/history");
  };

  // Reconstruct agent array from stored fields for AgentCard
  const buildAgents = (s) => [
    { agent_name: "MoodAgent", output: s.mood_output || "", tokens_used: 0 },
    { agent_name: "PlannerAgent", output: s.plan_output || "", tokens_used: 0 },
    { agent_name: "TutorAgent", output: s.tutor_output || "", tokens_used: 0 },
    { agent_name: "ProgressAgent", output: s.progress_output || "", tokens_used: 0 },
  ].filter((a) => a.output);

  return (
    <div className="min-h-screen bg-stone-950 text-stone-100">
      <Navbar />
      <main className="max-w-3xl mx-auto px-6 py-10">
        {loading && <div className="text-stone-500 animate-pulse text-sm">Loading session...</div>}
        {error && <div className="text-red-400">{error}</div>}

        {session && (
          <>
            {/* Header */}
            <div className="mb-8">
              <Link to="/history" className="text-stone-500 text-sm hover:text-stone-300 transition-colors mb-4 inline-block">
                ← Back to history
              </Link>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-black text-stone-100 leading-tight">
                    {session.exam_topic}
                  </h1>
                  <p className="text-stone-500 text-sm mt-1">{formatDate(session.created_at)}</p>
                </div>
                <button onClick={handleDelete}
                  className="px-3 py-1.5 text-sm text-stone-600 hover:text-red-400 border border-stone-800 hover:border-red-400/30 rounded-lg transition-all shrink-0">
                  Delete
                </button>
              </div>

              {/* Meta chips */}
              <div className="flex flex-wrap gap-2 mt-4">
                {session.load_decision && (
                  <span className={`text-xs font-bold px-2.5 py-1 rounded-full border uppercase tracking-wider ${LOAD_COLORS[session.load_decision]}`}>
                    {session.load_decision} load
                  </span>
                )}
                {session.hours_available && (
                  <span className="text-xs px-2.5 py-1 rounded-full bg-stone-800 text-stone-400">
                    ⏱ {session.hours_available}h available
                  </span>
                )}
                {session.total_tokens && (
                  <span className="text-xs px-2.5 py-1 rounded-full bg-stone-800 text-stone-400 font-mono">
                    {session.total_tokens.toLocaleString()} tokens
                  </span>
                )}
                {session.duration_seconds && (
                  <span className="text-xs px-2.5 py-1 rounded-full bg-stone-800 text-stone-400 font-mono">
                    {session.duration_seconds}s
                  </span>
                )}
              </div>

              {/* Mood */}
              <div className="mt-4 p-3 rounded-lg bg-stone-900 border border-stone-800">
                <span className="text-xs text-stone-500 font-bold uppercase tracking-wider">Mood</span>
                <p className="text-stone-300 text-sm mt-1">{session.mood_input}</p>
              </div>
            </div>

            {/* Agent outputs */}
            <div className="space-y-4">
              {buildAgents(session).map((agent, i) => (
                <AgentCard key={agent.agent_name} agent={agent} index={i} />
              ))}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
