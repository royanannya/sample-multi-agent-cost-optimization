import type { GameSummary, RunRecord } from "../types";

function titleCase(s: string): string {
  return s
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function SummaryMetrics({
  summary,
  runRecord,
}: {
  summary: GameSummary;
  runRecord: RunRecord;
}) {
  return (
    <div className="metrics">
      <div className="metric">
        <div className="value">{summary.total_tokens.toLocaleString()}</div>
        <div className="label">Total tokens</div>
      </div>
      <div className="metric">
        <div className="value">${summary.total_cost_usd.toFixed(4)}</div>
        <div className="label">Total cost</div>
      </div>
      <div className="metric">
        <div className="value">{summary.num_llm_calls}</div>
        <div className="label">Real LLM calls</div>
      </div>
      <div className="metric">
        <div className="value">{summary.num_heuristic_calls}</div>
        <div className="label">Heuristic (free) calls</div>
      </div>
      <div className="metric">
        <div className="value">{titleCase(runRecord.status)}</div>
        <div className="label">Winner</div>
      </div>
    </div>
  );
}
