import type { ActivityEvent } from "../types";

const AGENTS = [
  { key: "harry", icon: "🦉", name: "Harry" },
  { key: "voldemort", icon: "🐍", name: "Voldemort" },
] as const;

interface Action {
  icon: string;
  caption: string;
  fx: string; // CSS animation class for the prop
  burst?: string; // comic-book word
  bolt?: boolean;
  above?: boolean; // prop floats above the head instead of in front
}

// Every step the backend can report, keyed by tool name or event kind.
const ACTIONS: Record<string, Action> = {
  thinking: { icon: "🧠", caption: "Thinking", fx: "fx-focus", above: true },
  routing: { icon: "🧭", caption: "Choosing a model", fx: "fx-spin", above: true },
  // Harry
  search: { icon: "🔍", caption: "Searching", fx: "fx-sweep", burst: "SEARCH!" },
  destroy: { icon: "⚡", caption: "Destroying", fx: "fx-bolt", burst: "POW!", bolt: true },
  dumbledore: { icon: "🔭", caption: "Dumbledore's scan", fx: "fx-sweep", burst: "SCAN!" },
  hermione: { icon: "📚", caption: "Hermione's analysis", fx: "fx-focus", above: true },
  ron: { icon: "💪", caption: "Ron's boost", fx: "fx-pop", burst: "BOOST!" },
  neville: { icon: "🗡️", caption: "Neville clears decoys", fx: "fx-pulse", burst: "SLASH!" },
  // Voldemort
  relocate: { icon: "🌀", caption: "Moving a Horcrux", fx: "fx-swirl", burst: "WHOOSH!" },
  protect: { icon: "🛡️", caption: "Protecting", fx: "fx-pulse", burst: "CLANG!" },
  deploy_decoy: { icon: "🎭", caption: "Planting a decoy", fx: "fx-pop", burst: "POOF!" },
  snape: { icon: "🧪", caption: "Snape spies", fx: "fx-focus", above: true },
  bellatrix: { icon: "☠️", caption: "Bellatrix curses", fx: "fx-bolt", burst: "ZAP!", bolt: true },
  draco: { icon: "🎭", caption: "Draco: double decoy", fx: "fx-pop", burst: "POOF POOF!" },
  lucius: { icon: "🛡️", caption: "Lucius: double shield", fx: "fx-pulse", burst: "CLANG!" },
};

function actionFor(e?: ActivityEvent): Action | undefined {
  if (!e) return undefined;
  return ACTIONS[e.kind === "tool" ? e.label : e.kind] ?? {
    icon: "✨",
    caption: e.label,
    fx: "fx-pop",
  };
}

/** Cartoon wizard. Harry: red robe, glasses, scar. Voldemort: green robe, bald. */
function Figure({ who }: { who: "harry" | "voldemort" }) {
  const harry = who === "harry";
  const robe = harry ? "#c0392b" : "#1e8449";
  const robeDark = harry ? "#922b21" : "#145a32";
  return (
    <svg className="figure" viewBox="0 0 100 140" width="110" height="154">
      <ellipse cx="50" cy="136" rx="26" ry="4" fill="rgba(0,0,0,.35)" />
      <g className="body">
        <path d="M30 140 L36 62 Q50 54 64 62 L70 140 Z" fill={robe} />
        <path d="M50 58 L50 140" stroke={robeDark} strokeWidth="2" />
        <g className="head">
          <circle cx="50" cy="40" r="16" fill={harry ? "#f5cba7" : "#e8f0e0"} />
          {harry ? (
            <>
              <path d="M34 36 Q40 20 52 24 Q64 22 66 36 Q56 28 34 36Z" fill="#2c1b10" />
              <circle cx="44" cy="41" r="4.5" fill="none" stroke="#222" strokeWidth="1.5" />
              <circle cx="57" cy="41" r="4.5" fill="none" stroke="#222" strokeWidth="1.5" />
              <path d="M49 41 h3" stroke="#222" strokeWidth="1.5" />
              <path d="M53 29 l3 4 l-3 1" stroke="#c0392b" strokeWidth="1.2" fill="none" />
              <path d="M44 50 Q50 54 56 50" stroke="#8a4b2d" strokeWidth="1.5" fill="none" />
            </>
          ) : (
            <>
              <path d="M49 44 l-1.5 4 h3z" fill="#9aa58f" />
              <path d="M42 40 l5 1.5 M58 40 l-5 1.5" stroke="#b01e1e" strokeWidth="2.2" />
              <path d="M44 52 Q50 50 56 52" stroke="#555" strokeWidth="1.5" fill="none" />
            </>
          )}
        </g>
        {/* Wand arm, rotates from the shoulder */}
        <g className="arm" style={{ transformOrigin: "62px 66px" }}>
          <path d="M62 66 L82 74" stroke={robeDark} strokeWidth="7" strokeLinecap="round" />
          <circle cx="83" cy="75" r="3.5" fill={harry ? "#f5cba7" : "#e8f0e0"} />
          <path d="M84 75 L98 66" stroke="#6e4a2a" strokeWidth="2.5" strokeLinecap="round" />
        </g>
      </g>
    </svg>
  );
}

function Fighter({ who, name, icon, event, active }: {
  who: "harry" | "voldemort";
  name: string;
  icon: string;
  event?: ActivityEvent;
  active: boolean;
}) {
  const action = actionFor(event);
  // `key` changes with every new event so the CSS animations restart.
  const key = event ? `${event.turn}-${event.kind}-${event.label}-${active}` : "idle";
  return (
    <div className={`fighter ${who} ${active && action ? "doing" : ""}`}>
      <div className="stage">
        {active && action && (
          <div key={key}>
            <div className={`fx ${action.fx} ${action.above ? "above" : "front"}`}>{action.icon}</div>
            {action.bolt && <div className="bolt" />}
            {action.burst && <div className="burst">{action.burst}</div>}
          </div>
        )}
        <div key={`f-${key}`} className={`pose ${active && action ? `pose-${action.fx}` : ""}`}>
          <Figure who={who} />
        </div>
      </div>
      <div className={`action-line ${active && action ? "live" : ""}`}>
        {action ? (
          <>
            <span className="act-name">{action.caption}</span>
            {event?.location && <span className="act-loc">📍 {event.location}</span>}
          </>
        ) : (
          <span className="act-name">Ready</span>
        )}
      </div>
      <div className="name-tag">
        <span className="avatar">{icon}</span>
        <strong>{name}</strong>
      </div>
    </div>
  );
}

export default function AgentActivity({
  activity,
  running,
}: {
  activity: ActivityEvent[];
  running: boolean;
}) {
  if (!running && !activity.length) return null;
  const last = activity[activity.length - 1];
  const turn = last?.turn;
  return (
    <div>
      <h3>🎬 Agent activity{turn ? ` — turn ${turn}` : ""}</h3>
      <div className="arena">
        {AGENTS.map((a) => {
          const ev = [...activity].reverse().find((e) => e.agent === a.key);
          return (
            <Fighter
              key={a.key}
              who={a.key}
              name={a.name}
              icon={a.icon}
              event={ev}
              active={running && last?.agent === a.key} />
          );
        })}
      </div>
    </div>
  );
}
