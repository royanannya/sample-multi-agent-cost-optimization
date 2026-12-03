import { useEffect, useState } from "react";
import { fetchPatterns } from "../api";
import { ComparisonChart } from "../charts";
import CallsTable from "../components/CallsTable";
import AgentActivity from "../components/AgentActivity";
import LiveLog from "../components/LiveLog";
import SpectatorBoard from "../components/SpectatorBoard";
import SummaryMetrics from "../components/SummaryMetrics";
import type { GameResult, PatternInfo } from "../types";
import { useGameRun } from "../useGameRun";

interface Props {
  maxTurns: number;
  seed: number;
  naiveResult: GameResult | null;
}

export default function OptimizeTab({ maxTurns, seed, naiveResult }: Props) {
  const { state, start } = useGameRun();
  const [patterns, setPatterns] = useState<PatternInfo | null>(null);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [confirm, setConfirm] = useState(false);
  const [history, setHistory] = useState<GameResult[]>([]);

  useEffect(() => {
    fetchPatterns().then((p) => {
      setPatterns(p);
      setSelected(Object.fromEntries(p.keys.map((k) => [k, false])));
    });
  }, []);

  useEffect(() => {
    if (state.result) setHistory((h) => [...h, state.result!]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.result?.gameId]);

  const toggle = (k: string) => setSelected((s) => ({ ...s, [k]: !s[k] }));
  const setAll = (val: boolean) =>
    patterns && setSelected(Object.fromEntries(patterns.keys.map((k) => [k, val])));

  const run = async () => {
    const on = Object.entries(selected)
      .filter(([, v]) => v)
      .map(([k]) => k);
    const label = on.length ? on.join(", ") : "Naive (no optimizations)";
    await start({ modeLabel: `optimized: ${label}`, maxTurns, seed, patterns: selected });
  };

  return (
    <div>
      <h2>Apply optimization patterns</h2>
      {!naiveResult && (
        <div className="alert warn">
          Run the naive game first (same seed) so the comparison is apples-to-apples.
        </div>
      )}
      <p className="caption">Turn patterns on one at a time, or combine several, then run again.</p>

      {patterns && (
        <div className="patterns">
          {patterns.keys.map((k) => (
            <label className="pattern" key={k}>
              <input type="checkbox" checked={!!selected[k]} onChange={() => toggle(k)} />
              <span>{patterns.descriptions[k]}</span>
            </label>
          ))}
        </div>
      )}

      <div className="row wrap">
        <button onClick={() => setAll(true)}>Select all patterns</button>
        <button onClick={() => setAll(false)}>Clear all</button>
      </div>

      <div className="spacer" />
      <div className="checkbox-line">
        <input id="co" type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
        <label htmlFor="co" style={{ margin: 0 }}>
          I understand this makes real Bedrock API calls that incur real (small) AWS cost.
        </label>
      </div>
      <button className="primary" disabled={!confirm || state.running} onClick={run}>
        {state.running ? "Playing optimized game…" : "▶ Run optimized game"}
      </button>

      {state.error && <div className="alert error">{state.error}</div>}

      {(state.running || state.result) && (
        <>
          <div className="spacer" />
          <AgentActivity activity={state.activity} running={state.running} />
          <SpectatorBoard rows={state.board} />
          <LiveLog turns={state.turns} />
        </>
      )}

      {state.result && (
        <>
          <div className="alert success">
            Game {state.result.gameId} finished: {state.result.status} — patterns:{" "}
            {state.result.runRecord.pattern_label}
          </div>
          <SummaryMetrics summary={state.result.summary} runRecord={state.result.runRecord} />

          {naiveResult && (
            <>
              <ComparisonChart
                naive={naiveResult.summary}
                optimized={state.result.summary}
                naiveLabel="Naive"
                optimizedLabel={state.result.runRecord.pattern_label.slice(0, 40)}
              />
              <div className="metrics two">
                <div className="metric">
                  <div className="value">
                    {pct(1 - safeDiv(state.result.summary.total_tokens, naiveResult.summary.total_tokens))}
                  </div>
                  <div className="label">Token reduction vs. naive</div>
                </div>
                <div className="metric">
                  <div className="value">
                    {pct(1 - safeDiv(state.result.summary.total_cost_usd, naiveResult.summary.total_cost_usd))}
                  </div>
                  <div className="label">Cost reduction vs. naive</div>
                </div>
              </div>
            </>
          )}

          <div className="spacer" />
          <CallsTable calls={state.result.summary.calls} />
        </>
      )}

      {history.length > 0 && (
        <>
          <h3>Optimization progress this session</h3>
          <table>
            <thead>
              <tr>
                <th>run</th>
                <th>patterns</th>
                <th>total_tokens</th>
                <th>total_cost_usd</th>
              </tr>
            </thead>
            <tbody>
              {history.map((r) => (
                <tr key={r.gameId}>
                  <td>{r.runRecord.run_id}</td>
                  <td>{r.runRecord.pattern_label}</td>
                  <td>{r.summary.total_tokens.toLocaleString()}</td>
                  <td>${r.summary.total_cost_usd.toFixed(6)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

function safeDiv(a: number, b: number): number {
  return b ? a / b : 0;
}
function pct(x: number): string {
  return `${(x * 100).toFixed(1)}%`;
}
