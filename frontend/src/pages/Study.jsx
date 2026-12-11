import { useRef, useState } from "react";
import Navbar from "../components/Navbar";
import AgentCard from "../components/AgentCard";
import { getApiErrorMessage, runSession } from "../api/client";

const STUDY_FIELD_LABELS = {
  exam_topic: "Exam topic",
  syllabus: "Syllabus topics",
  hours_available: "Hours available",
  mood_input: "Current mood",
  yesterday_input: "Previous study feedback",
};

const LOAD_COLORS = {
  light: "text-emerald-400 bg-emerald-400/10 border-emerald-400/30",
  medium: "text-amber-400 bg-amber-400/10 border-amber-400/30",
  heavy: "text-red-400 bg-red-400/10 border-red-400/30",
};

export default function Study() {
  const [form, setForm] = useState({
    exam_topic: "",
    syllabus: "",
    hours_available: "",
    mood_input: "",
    yesterday_input: "",
  });
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const submission = useRef({ pending: false, form: null, key: null });

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submission.current.pending) return;
    submission.current.pending = true;
    setError("");
    setResult(null);
    setLoading(true);
    try {
      if (submission.current.form !== form) {
        submission.current.key = crypto.randomUUID();
        submission.current.form = form;
      }
      const res = await runSession(form, submission.current.key);
      submission.current.key = null;
      submission.current.form = null;
      setResult(res.data);
    } catch (err) {
      setError(getApiErrorMessage(err, "Could not generate your study plan. Try again.", STUDY_FIELD_LABELS));
    } finally {
      submission.current.pending = false;
      setLoading(false);
    }
  };

  const handleReset = () => {
    setResult(null);
    setForm({ exam_topic: "", syllabus: "", hours_available: "", mood_input: "", yesterday_input: "" });
  };

  return (
    <div className="min-h-screen bg-stone-950 text-stone-100">
      <Navbar />

      <main className="max-w-3xl mx-auto px-6 py-10">
        {!result && !loading && (
          <>
            <div className="mb-8">
              <h1 className="text-3xl font-black tracking-tight text-stone-100">
                Let's plan your session 🐐
              </h1>
              <p className="text-stone-500 mt-2 text-sm">
                Tell us what you're studying and how you feel — we'll handle the rest.
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-5">
              {error && (
                <div role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-400 text-sm">
                  {error}
                </div>
              )}

              <div>
                <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-2">
                  What exam are you studying for?
                </label>
                <input
                  required value={form.exam_topic}
                  onChange={(e) => setForm({ ...form, exam_topic: e.target.value })}
                  className="w-full px-4 py-3 bg-stone-900 border border-stone-800 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600"
                  placeholder="e.g. Data Structures exam in 5 days"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-2">
                  Syllabus topics
                </label>
                <input
                  required value={form.syllabus}
                  onChange={(e) => setForm({ ...form, syllabus: e.target.value })}
                  className="w-full px-4 py-3 bg-stone-900 border border-stone-800 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600"
                  placeholder="e.g. Arrays, Stacks, Queues, Trees, Graphs"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-2">
                  Hours available today
                </label>
                <input
                  required inputMode="decimal" maxLength={16} value={form.hours_available}
                  onChange={(e) => setForm({ ...form, hours_available: e.target.value })}
                  className="w-full px-4 py-3 bg-stone-900 border border-stone-800 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600"
                  placeholder="e.g. 2.5 (up to 24)"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-2">
                  How are you feeling right now?
                </label>
                <textarea
                  required value={form.mood_input}
                  onChange={(e) => setForm({ ...form, mood_input: e.target.value })}
                  rows={3}
                  className="w-full px-4 py-3 bg-stone-900 border border-stone-800 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600 resize-none"
                  placeholder="Be honest — tired, anxious, burned out, motivated..."
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-2">
                  How did yesterday's studying go?{" "}
                  <span className="text-stone-600 normal-case font-normal">(optional)</span>
                </label>
                <input
                  value={form.yesterday_input}
                  onChange={(e) => setForm({ ...form, yesterday_input: e.target.value })}
                  className="w-full px-4 py-3 bg-stone-900 border border-stone-800 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600"
                  placeholder="Leave blank if this is your first session"
                />
              </div>

              <button
                type="submit"
                className="w-full py-4 bg-amber-400 text-stone-950 rounded-xl font-black text-base hover:bg-amber-300 transition-all hover:scale-[1.01] active:scale-[0.99]"
              >
                Build my study plan →
              </button>
            </form>
          </>
        )}

        {loading && (
          <div className="flex flex-col items-center justify-center py-32 gap-6">
            <div className="text-6xl animate-bounce">🐐</div>
            <div className="text-center">
              <p className="text-stone-100 font-bold text-lg">Running your study pipeline...</p>
              <p className="text-stone-500 text-sm mt-1">All 4 agents are working on your plan</p>
            </div>
            <div className="flex gap-2 mt-2">
              {["🧠 Mood", "📋 Plan", "📖 Tutor", "🚀 Progress"].map((label, i) => (
                <div key={label}
                  className="px-3 py-1.5 rounded-lg bg-stone-900 border border-stone-800 text-xs text-stone-400 animate-pulse"
                  style={{ animationDelay: `${i * 200}ms` }}>
                  {label}
                </div>
              ))}
            </div>
          </div>
        )}

        {result && (
          <div>
            {/* Session header */}
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-2xl font-black text-stone-100">Your study plan is ready</h2>
                <div className="flex items-center gap-3 mt-2">
                  <span className={`text-xs font-bold px-2.5 py-1 rounded-full border uppercase tracking-wider ${LOAD_COLORS[result.load_decision] || LOAD_COLORS.medium}`}>
                    {result.load_decision} load
                  </span>
                  <span className="text-stone-600 text-xs font-mono">
                    {result.total_tokens.toLocaleString()} tokens · {result.duration_seconds}s
                  </span>
                </div>
              </div>
              <button
                onClick={handleReset}
                className="px-4 py-2 text-sm text-stone-400 border border-stone-700 rounded-xl hover:text-stone-100 hover:border-stone-500 transition-all"
              >
                New session
              </button>
            </div>

            {/* Agent cards */}
            <div className="space-y-4">
              {result.agents.map((agent, i) => (
                <AgentCard key={agent.agent_name} agent={agent} index={i} />
              ))}
            </div>

            <div className="mt-6 text-center">
              <button
                onClick={handleReset}
                className="px-6 py-3 bg-amber-400 text-stone-950 rounded-xl font-black text-sm hover:bg-amber-300 transition-all"
              >
                Plan another session →
              </button>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
