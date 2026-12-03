import { useEffect, useState } from "react";
import { TokenFlowChart, ModelMixChart } from "../charts";
import CallsTable from "../components/CallsTable";
import AgentActivity from "../components/AgentActivity";
import LiveLog from "../components/LiveLog";
import SpectatorBoard from "../components/SpectatorBoard";
import SummaryMetrics from "../components/SummaryMetrics";
import type { GameResult } from "../types";
import { useGameRun } from "../useGameRun";

interface Props {
  maxTurns: number;
  seed: number;
  onResult: (r: GameResult) => void;
}

export default function NaiveTab({ maxTurns, seed, onResult }: Props) {
  const { state, start } = useGameRun();
  const [confirm, setConfirm] = useState(false);

  const run = async () => {
    await start({ modeLabel: "naive", maxTurns, seed, patterns: {} });
  };

  // Lift the final result up so the Optimize tab can compare against it.
  useEffect(() => {
    if (state.result) onResult(state.result);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.result?.gameId]);

  return (
    <div>
      <h2>Naive mode</h2>
      <p className="caption">
        Both agents always call Claude Sonnet, replay the full conversation
        history every turn, get verbose prompts and all 6 tools with long
        docstrings regardless of relevance, no caching, no pruning, no
        heuristics. This is the expensive baseline from the slide deck.
      </p>

      <div className="checkbox-line">
        <input id="cn" type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
        <label htmlFor="cn" style={{ margin: 0 }}>
          I understand this makes real Bedrock API calls that incur real (small) AWS cost.
        </label>
      </div>
      <button className="primary" disabled={!confirm || state.running} onClick={run}>
        {state.running ? "Playing naive game…" : "▶ Run naive game"}
      </button>

      {state.error && <div className="alert error">{state.error}</div>}

      {/* Spectator board updates live; the turn-by-turn moves are held back
          and shown in one shot once the game finishes. */}
      {(state.running || state.result) && (
        <>
          <div className="spacer" />
          <AgentActivity activity={state.activity} running={state.running} />
          <SpectatorBoard rows={state.board} />
        </>
      )}

      {state.result && <LiveLog turns={state.turns} />}

      {state.result && (
        <>
          <div className="alert success">
            Game {state.result.gameId} finished: {state.result.status}
          </div>
          <SummaryMetrics summary={state.result.summary} runRecord={state.result.runRecord} />
          <div className="charts">
            <TokenFlowChart calls={state.result.summary.calls} title="Naive — token flow by agent" />
            <ModelMixChart calls={state.result.summary.calls} title="Naive — tokens by model" />
          </div>
          <div className="spacer" />
          <CallsTable calls={state.result.summary.calls} />
        </>
      )}
    </div>
  );
}
