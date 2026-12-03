import { useCallback, useState } from "react";
import { runGame } from "./api";
import type { ActivityEvent, BoardRow, GameResult, TurnEvent } from "./types";

export interface GameRunState {
  running: boolean;
  turns: TurnEvent[];
  activity: ActivityEvent[];
  board: BoardRow[];
  result: GameResult | null;
  error: string | null;
}

/**
 * Drives one streaming game run and accumulates turn events as they arrive
 * over SSE -- the React equivalent of Streamlit's live progress_cb log.
 */
export function useGameRun() {
  const [state, setState] = useState<GameRunState>({
    running: false,
    turns: [],
    activity: [],
    board: [],
    result: null,
    error: null,
  });

  const start = useCallback(
    async (args: {
      modeLabel: string;
      maxTurns: number;
      seed: number;
      patterns: Record<string, boolean>;
    }) => {
      setState({ running: true, turns: [], activity: [], board: [], result: null, error: null });
      await runGame(args, {
        // Keep only the current turn's actions so the panel resets each turn.
        onActivity: (ev) =>
          setState((s) => {
            const cur = s.activity.filter((a) => a.turn === ev.turn);
            // A tool is reported twice: when the model calls it (no location yet)
            // and when it runs (with location). Merge them into one step.
            const last = cur[cur.length - 1];
            if (
              last && ev.kind === "tool" && last.kind === "tool" &&
              last.agent === ev.agent && last.label === ev.label && !last.location
            ) {
              return { ...s, activity: [...cur.slice(0, -1), { ...last, ...ev }] };
            }
            return { ...s, activity: [...cur, ev] };
          }),
        onTurn: (turn) =>
          setState((s) => ({ ...s, turns: [...s.turns, turn], board: turn.board })),
        onDone: (done) =>
          setState((s) => ({
            ...s,
            running: false,
            result: {
              summary: done.summary,
              runRecord: done.run_record,
              status: done.status,
              gameId: done.game_id,
            },
          })),
        onError: (message) => setState((s) => ({ ...s, running: false, error: message })),
      });
    },
    []
  );

  return { state, start };
}
