import { useCallback, useState } from "react";
import { runGame } from "./api";
import type { BoardRow, GameResult, TurnEvent } from "./types";

export interface GameRunState {
  running: boolean;
  turns: TurnEvent[];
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
      setState({ running: true, turns: [], board: [], result: null, error: null });
      await runGame(args, {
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
