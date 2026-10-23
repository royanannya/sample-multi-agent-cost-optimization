import Plot from "react-plotly.js";
import type { CallRow, DashboardRun, GameSummary } from "./types";

// These mirror app/ui_helpers.py one-for-one. They only format and plot the
// real numbers returned by the API; they never invent data.

const DARK = {
  template: "plotly_dark",
  paper_bgcolor: "#161a23",
  plot_bgcolor: "#161a23",
  font: { color: "#e6e6e6" },
  margin: { t: 48, r: 16, b: 48, l: 56 },
} as const;

function groupSum(
  calls: CallRow[],
  key: "agent" | "model_id",
  fields: (keyof CallRow)[]
): Record<string, Record<string, number>> {
  const out: Record<string, Record<string, number>> = {};
  for (const c of calls) {
    const k = String(c[key]);
    out[k] ??= Object.fromEntries(fields.map((f) => [f, 0]));
    for (const f of fields) out[k][f] += Number(c[f] ?? 0);
  }
  return out;
}

export function TokenFlowChart({ calls, title }: { calls: CallRow[]; title: string }) {
  if (!calls.length) return null;
  const grouped = groupSum(calls, "agent", [
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
  ]);
  const agents = Object.keys(grouped);
  return (
    <Plot
      data={[
        { type: "bar", name: "Input tokens", x: agents, y: agents.map((a) => grouped[a].input_tokens), marker: { color: "#c0392b" } },
        { type: "bar", name: "Output tokens", x: agents, y: agents.map((a) => grouped[a].output_tokens), marker: { color: "#16a085" } },
        { type: "bar", name: "Cache-read tokens (90% cheaper)", x: agents, y: agents.map((a) => grouped[a].cache_read_tokens), marker: { color: "#2980b9" } },
      ]}
      layout={{ ...DARK, barmode: "stack", title, yaxis: { title: "tokens" }, height: 380 }}
      useResizeHandler
      style={{ width: "100%", height: "380px" }}
    />
  );
}

export function ModelMixChart({ calls, title }: { calls: CallRow[]; title: string }) {
  if (!calls.length) return null;
  const grouped = groupSum(calls, "model_id", ["total_tokens"]);
  const models = Object.keys(grouped);
  return (
    <Plot
      data={[
        {
          type: "pie",
          labels: models,
          values: models.map((m) => grouped[m].total_tokens),
          hole: 0.45,
        },
      ]}
      layout={{ ...DARK, title, height: 380 }}
      useResizeHandler
      style={{ width: "100%", height: "380px" }}
    />
  );
}

export function ComparisonChart({
  naive,
  optimized,
  naiveLabel,
  optimizedLabel,
}: {
  naive: GameSummary;
  optimized: GameSummary;
  naiveLabel: string;
  optimizedLabel: string;
}) {
  const categories = ["Total tokens", "Total cost (USD x 1000)", "LLM calls"];
  const naiveVals = [naive.total_tokens, naive.total_cost_usd * 1000, naive.num_llm_calls];
  const optVals = [optimized.total_tokens, optimized.total_cost_usd * 1000, optimized.num_llm_calls];
  return (
    <Plot
      data={[
        { type: "bar", name: naiveLabel, x: categories, y: naiveVals, marker: { color: "#c0392b" } },
        { type: "bar", name: optimizedLabel, x: categories, y: optVals, marker: { color: "#27ae60" } },
      ]}
      layout={{ ...DARK, barmode: "group", height: 420, title: "Naive vs. optimized -- real measured totals" }}
      useResizeHandler
      style={{ width: "100%", height: "420px" }}
    />
  );
}

export function RunsTrendChart({ runs }: { runs: DashboardRun[] }) {
  if (!runs.length) return null;
  const ordered = [...runs].sort((a, b) => a.timestamp - b.timestamp);
  const labels = ordered.map(
    (r) => `${(r.pattern_label ?? "").slice(0, 24)} (#${String(r.run_id ?? "").slice(0, 6)})`
  );
  return (
    <Plot
      data={[
        {
          type: "bar",
          name: "Cost (USD)",
          x: labels,
          y: ordered.map((r) => r.total_cost_usd),
          marker: { color: "#f39c12" },
        },
      ]}
      layout={{ ...DARK, height: 420, title: "Cost per run, in order played", xaxis: { tickangle: -30 } }}
      useResizeHandler
      style={{ width: "100%", height: "420px" }}
    />
  );
}
