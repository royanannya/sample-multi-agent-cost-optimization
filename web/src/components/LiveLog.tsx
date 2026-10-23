import type { TurnEvent } from "../types";

function actionText(action: unknown): string {
  if (action == null) return "—";
  if (typeof action === "string") return action;
  if (typeof action === "object") {
    const a = action as Record<string, unknown>;
    if (typeof a.action === "string") return a.action;
    return JSON.stringify(action);
  }
  return String(action);
}

export default function LiveLog({ turns }: { turns: TurnEvent[] }) {
  if (!turns.length) return null;
  return (
    <div>
      <h3>📜 Live moves</h3>
      <div className="log">
        {turns.map((t) => (
          <div className="turn" key={t.turn}>
            <div className="turn-head">Turn {t.turn}</div>
            {t.harry && (
              <div className="move">
                🧑‍🦱 Harry: <code>{actionText(t.harry.action)}</code> — {t.harry.narration}
              </div>
            )}
            {t.voldemort && (
              <div className="move">
                🐍 Voldemort: <code>{actionText(t.voldemort.action)}</code> — {t.voldemort.narration}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
