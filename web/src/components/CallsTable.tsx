import { useState } from "react";
import type { CallRow } from "../types";

export default function CallsTable({ calls }: { calls: CallRow[] }) {
  const [open, setOpen] = useState(false);
  if (!calls.length) return null;
  return (
    <div>
      <button onClick={() => setOpen((v) => !v)}>
        {open ? "▾" : "▸"} Raw per-call metrics ({calls.length})
      </button>
      {open && (
        <div style={{ overflowX: "auto", marginTop: 8 }}>
          <table>
            <thead>
              <tr>
                <th>Turn</th>
                <th>Agent</th>
                <th>Decision</th>
                <th>Model</th>
                <th>LLM?</th>
                <th>In</th>
                <th>Out</th>
                <th>Cache rd</th>
                <th>Total</th>
                <th>Cost $</th>
                <th>ms</th>
              </tr>
            </thead>
            <tbody>
              {calls.map((c, i) => (
                <tr key={i}>
                  <td>{c.turn}</td>
                  <td>{c.agent}</td>
                  <td>{c.decision_type}</td>
                  <td>{c.model_id}</td>
                  <td>{c.used_llm ? "yes" : "no"}</td>
                  <td>{c.input_tokens}</td>
                  <td>{c.output_tokens}</td>
                  <td>{c.cache_read_tokens}</td>
                  <td>{c.total_tokens}</td>
                  <td>{c.cost_usd.toFixed(6)}</td>
                  <td>{c.latency_ms.toFixed(0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
