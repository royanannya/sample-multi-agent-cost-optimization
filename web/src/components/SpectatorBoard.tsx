import type { BoardRow } from "../types";

export default function SpectatorBoard({ rows }: { rows: BoardRow[] }) {
  if (!rows.length) return null;
  return (
    <div>
      <h3>👁️ Spectator board (the agents cannot see this)</h3>
      <table className="board-table">
        <thead>
          <tr>
            <th>Location</th>
            <th>Contents</th>
            <th>Horcruxes (real)</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.location}>
              <td>{r.location}</td>
              <td>{r.contents}</td>
              <td>{r.horcruxes}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
