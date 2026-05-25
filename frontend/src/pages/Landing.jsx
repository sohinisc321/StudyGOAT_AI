import { Link } from "react-router-dom";

export default function Landing() {
  return (
    <div className="min-h-screen bg-stone-950 text-stone-100 flex flex-col">
      {/* Subtle grid background */}
      <div className="fixed inset-0 opacity-[0.03]"
        style={{backgroundImage: "linear-gradient(#d6d3d1 1px, transparent 1px), linear-gradient(90deg, #d6d3d1 1px, transparent 1px)", backgroundSize: "40px 40px"}} />

      <nav className="relative z-10 max-w-5xl mx-auto w-full px-6 h-16 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-2xl">🐐</span>
          <span className="font-black text-amber-400 tracking-tighter text-xl">StudyGOAT</span>
        </div>
        <div className="flex gap-3">
          <Link to="/login" className="px-4 py-2 text-sm text-stone-400 hover:text-stone-100 transition-colors">
            Sign in
          </Link>
          <Link to="/register" className="px-4 py-2 text-sm bg-amber-400 text-stone-950 rounded-lg font-bold hover:bg-amber-300 transition-colors">
            Get started
          </Link>
        </div>
      </nav>

      <main className="relative z-10 flex-1 flex flex-col items-center justify-center px-6 text-center">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-amber-400/30 bg-amber-400/5 text-amber-400 text-xs font-mono mb-8">
          <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
          Powered by Gemini 2.5 Flash · 4-Agent Pipeline
        </div>

        <h1 className="text-6xl sm:text-8xl font-black tracking-tighter mb-6 leading-none">
          Study like the<br />
          <span className="text-amber-400">G.O.A.T.</span>
        </h1>

        <p className="text-stone-400 text-lg max-w-lg mb-10 leading-relaxed">
          A mood-aware AI study assistant that builds your daily plan, teaches you, and adapts day by day — even on your worst days.
        </p>

        <Link to="/register"
          className="px-8 py-4 bg-amber-400 text-stone-950 rounded-xl font-black text-lg hover:bg-amber-300 transition-all hover:scale-105 active:scale-95">
          Start studying →
        </Link>

        <div className="mt-20 grid grid-cols-2 sm:grid-cols-4 gap-4 max-w-2xl w-full">
          {[
            { emoji: "🧠", label: "Mood-aware", desc: "Adapts to how you feel" },
            { emoji: "📋", label: "Smart plans", desc: "Realistic daily schedules" },
            { emoji: "📖", label: "Tutoring", desc: "Explains + quizzes you" },
            { emoji: "🚀", label: "Progress", desc: "Adapts day by day" },
          ].map((f) => (
            <div key={f.label} className="p-4 rounded-xl border border-stone-800 bg-stone-900/50 text-left">
              <div className="text-2xl mb-2">{f.emoji}</div>
              <div className="font-bold text-sm text-stone-100">{f.label}</div>
              <div className="text-xs text-stone-500 mt-0.5">{f.desc}</div>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}
