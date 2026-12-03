import { useEffect, useState } from "react";
import { createTables, fetchAwsStatus } from "../api";
import { HORCRUX_COUNT, MAX_TURNS_LIMIT, MIN_TURNS } from "../goal";
import type { AwsStatus } from "../types";

interface Props {
  maxTurns: number;
  setMaxTurns: (n: number) => void;
  seed: number;
  setSeed: (n: number) => void;
}

export default function Sidebar({ maxTurns, setMaxTurns, seed, setSeed }: Props) {
  const [aws, setAws] = useState<AwsStatus | null>(null);
  const [tableMsg, setTableMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchAwsStatus()
      .then(setAws)
      .catch((e) => setAws({ credentials: false, bedrock_access: false, account: null, region: "?", error: String(e) }));
  }, []);

  const onTables = async () => {
    setBusy(true);
    setTableMsg(null);
    try {
      const { created } = await createTables();
      setTableMsg(created.length ? `Created: ${created.join(", ")}` : "Tables already exist.");
    } catch (e) {
      setTableMsg(`Failed: ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <aside className="sidebar">
      <h2>⚙️ Setup</h2>
      {aws == null ? (
        <div className="alert info">Checking AWS…</div>
      ) : aws.credentials && aws.bedrock_access ? (
        <div className="alert success">AWS OK — account {aws.account} in {aws.region}</div>
      ) : aws.credentials ? (
        <div className="alert warn">AWS credentials found, but Bedrock check failed: {aws.error}</div>
      ) : (
        <div className="alert error">No AWS credentials detected: {aws.error}</div>
      )}

      <button onClick={onTables} disabled={busy}>
        {busy ? "Checking…" : "Create / verify DynamoDB tables"}
      </button>
      {tableMsg && <div className="alert info">{tableMsg}</div>}

      <hr className="divider" />
      <h3>Game settings</h3>

      <label htmlFor="maxturns">Max turns: {maxTurns}</label>
      <input
        id="maxturns"
        type="range"
        min={MIN_TURNS}
        max={MAX_TURNS_LIMIT}
        value={maxTurns}
        onChange={(e) => setMaxTurns(Number(e.target.value))}
        style={{ width: "100%" }}
      />

      <div className="caption">
        Harry wins by destroying all {HORCRUX_COUNT} Horcruxes.
      </div>
      <div className="spacer" />
      <label htmlFor="seed">Seed (same seed = same Horcrux layout)</label>
      <div className="row">
        <input
          id="seed"
          type="number"
          value={seed}
          onChange={(e) => setSeed(Number(e.target.value))}
        />
        <button onClick={() => setSeed(Math.floor(Math.random() * 1_000_000) + 1)} title="Reroll">
          🎲
        </button>
      </div>

      <hr className="divider" />
      <p className="caption">
        Every game turn makes real Amazon Bedrock InvokeModel calls through
        Strands Agents. Small models cost fractions of a cent per turn, but
        this is real spend on your AWS account, not a simulation.
      </p>
    </aside>
  );
}
