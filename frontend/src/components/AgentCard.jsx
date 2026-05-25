const AGENT_CONFIG = {
  MoodAgent: {
    emoji: "🧠",
    label: "Mood Check",
    color: "border-violet-500/40 bg-violet-500/5",
    badge: "text-violet-400 bg-violet-500/10",
  },
  PlannerAgent: {
    emoji: "📋",
    label: "Today's Plan",
    color: "border-amber-500/40 bg-amber-500/5",
    badge: "text-amber-400 bg-amber-500/10",
  },
  TutorAgent: {
    emoji: "📖",
    label: "Tutor Session",
    color: "border-emerald-500/40 bg-emerald-500/5",
    badge: "text-emerald-400 bg-emerald-500/10",
  },
  ProgressAgent: {
    emoji: "🚀",
    label: "Tomorrow's Plan",
    color: "border-sky-500/40 bg-sky-500/5",
    badge: "text-sky-400 bg-sky-500/10",
  },
};

// Renders markdown-like bold text (**word**) as actual bold
function FormattedText({ text }) {
  if (!text) return null;
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {parts.map((part, i) =>
        part.startsWith("**") && part.endsWith("**") ? (
          <strong key={i} className="font-semibold text-stone-100">
            {part.slice(2, -2)}
          </strong>
        ) : (
          <span key={i}>{part}</span>
        )
      )}
    </>
  );
}

export default function AgentCard({ agent, index }) {
  const config = AGENT_CONFIG[agent.agent_name] || {
    emoji: "🤖", label: agent.agent_name,
    color: "border-stone-700 bg-stone-800/30",
    badge: "text-stone-400 bg-stone-700",
  };

  const lines = agent.output.split("\n").filter((l) => l.trim());

  return (
    <div
      className={`border rounded-xl p-5 ${config.color} animate-fadeIn`}
      style={{ animationDelay: `${index * 120}ms`, animationFillMode: "both" }}
    >
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <span className="text-xl">{config.emoji}</span>
          <span className={`text-xs font-bold px-2 py-0.5 rounded-full uppercase tracking-wider ${config.badge}`}>
            {config.label}
          </span>
        </div>
        <span className="text-xs text-stone-600 font-mono">
          {agent.tokens_used.toLocaleString()} tokens
        </span>
      </div>

      <div className="space-y-1.5 text-sm text-stone-300 leading-relaxed font-mono">
        {lines.map((line, i) => {
          if (line.startsWith("### ")) {
            return (
              <p key={i} className="text-stone-100 font-bold text-base mt-3 mb-1 font-sans">
                {line.replace("### ", "")}
              </p>
            );
          }
          if (line.startsWith("## ")) {
            return (
              <p key={i} className="text-stone-100 font-black text-lg mt-4 mb-1 font-sans">
                {line.replace("## ", "")}
              </p>
            );
          }
          if (line.match(/^\d+\./)) {
            return (
              <p key={i} className="pl-4 text-stone-300">
                <FormattedText text={line} />
              </p>
            );
          }
          if (line.startsWith("*   ") || line.startsWith("-   ") || line.startsWith("* ")) {
            return (
              <p key={i} className="pl-4 flex gap-2">
                <span className="text-stone-600 mt-0.5">•</span>
                <FormattedText text={line.replace(/^\*\s+|^-\s+/, "")} />
              </p>
            );
          }
          if (line === "---") {
            return <hr key={i} className="border-stone-700 my-3" />;
          }
          return (
            <p key={i}>
              <FormattedText text={line} />
            </p>
          );
        })}
      </div>
    </div>
  );
}
