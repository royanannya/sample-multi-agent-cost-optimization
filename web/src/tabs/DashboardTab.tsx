import { useCallback, useEffect, useState } from "react";
import { fetchRuns } from "../api";
import { RunsTrendChart } from "../charts";
import type { DashboardRun } from "../types";

export default function DashboardTab() {
  const [runs, setRuns] = useState<DashboardRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    setError(null);
    fetchRuns(100)
      .then(setRuns)
      .catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <div>
      <h2>Observability for token costs</h2>
      <p className="caption">
        Pulled live from the <code>horcrux_runs</code> DynamoDB table — persists across sessions.
      </p>
      <button onClick={refresh}>🔄 Refresh dashboard</button>

      {error && <div className="alert error">{error}</div>}

      {runs == null ? (
        <div className="alert info">Loading…</div>
      ) : runs.length === 0 ? (
        <div className="alert info">No completed runs yet — play a naive or optimized game first.</div>
      ) : (
        <>
          <RunsTrendChart runs={runs} />
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>run_id</th>
                  <th>mode</th>
                  <th>patterns</th>
                  <th>status</th>
                  <th>turns</th>
                  <th>total_tokens</th>
                  <th>total_cost_usd</th>
                  <th>cache_hit_rate</th>
                  <th>llm_calls</th>
                  <th>heuristic_calls</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.run_id}>
                    <td>{r.run_id}</td>
                    <td>{r.mode_label}</td>
                    <td>{r.pattern_label}</td>
                    <td>{r.status}</td>
                    <td>{r.turns_played}</td>
                    <td>{r.total_tokens.toLocaleString()}</td>
                    <td>${r.total_cost_usd.toFixed(6)}</td>
                    <td>{(r.cache_hit_rate * 100).toFixed(1)}%</td>
                    <td>{r.num_llm_calls}</td>
                    <td>{r.num_heuristic_calls}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
