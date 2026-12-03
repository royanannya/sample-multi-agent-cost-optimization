import type {
  ActivityEvent,
  AwsStatus,
  DashboardRun,
  DoneEvent,
  PatternInfo,
  TurnEvent,
} from "./types";

export async function fetchAwsStatus(): Promise<AwsStatus> {
  const res = await fetch("/api/aws-status");
  if (!res.ok) throw new Error(`aws-status failed: ${res.status}`);
  return res.json();
}

export async function createTables(): Promise<{ created: string[] }> {
  const res = await fetch("/api/tables", { method: "POST" });
  if (!res.ok) throw new Error(`tables failed: ${res.status}`);
  return res.json();
}

export async function fetchPatterns(): Promise<PatternInfo> {
  const res = await fetch("/api/patterns");
  if (!res.ok) throw new Error(`patterns failed: ${res.status}`);
  return res.json();
}

export async function fetchRuns(limit = 100): Promise<DashboardRun[]> {
  const res = await fetch(`/api/runs?limit=${limit}`);
  if (!res.ok) throw new Error(`runs failed: ${res.status}`);
  const data = await res.json();
  return data.runs as DashboardRun[];
}

export interface RunGameArgs {
  modeLabel: string;
  maxTurns: number;
  seed: number;
  patterns: Record<string, boolean>;
}

export interface RunGameHandlers {
  onTurn: (turn: TurnEvent) => void;
  onActivity?: (event: ActivityEvent) => void;
  onDone: (done: DoneEvent) => void;
  onError: (message: string) => void;
}

/**
 * POST /api/run returns a text/event-stream (SSE). We read it with fetch +
 * a streaming reader rather than EventSource, because EventSource can't do
 * POST bodies. The server emits `turn` events live, then one `done` (or
 * `error`) event at the end -- mirroring the old Streamlit live log.
 */
export async function runGame(
  args: RunGameArgs,
  handlers: RunGameHandlers
): Promise<void> {
  const res = await fetch("/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode_label: args.modeLabel,
      max_turns: args.maxTurns,
      seed: args.seed,
      patterns: args.patterns,
    }),
  });

  if (!res.ok || !res.body) {
    handlers.onError(`run failed: ${res.status}`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatch = (raw: string) => {
    const lines = raw.split("\n");
    let event = "message";
    let dataStr = "";
    for (const line of lines) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
    }
    if (!dataStr) return;
    const data = JSON.parse(dataStr);
    if (event === "turn") handlers.onTurn(data as TurnEvent);
    else if (event === "activity") handlers.onActivity?.(data as ActivityEvent);
    else if (event === "done") handlers.onDone(data as DoneEvent);
    else if (event === "error") handlers.onError(data.message ?? "unknown error");
  };

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    // SSE frames are separated by a blank line.
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      if (frame.trim()) dispatch(frame);
    }
  }
  if (buffer.trim()) dispatch(buffer);
}
