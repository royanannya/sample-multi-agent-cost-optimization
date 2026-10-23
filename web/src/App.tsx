import { useState } from "react";
import Sidebar from "./components/Sidebar";
import DashboardTab from "./tabs/DashboardTab";
import NaiveTab from "./tabs/NaiveTab";
import OptimizeTab from "./tabs/OptimizeTab";
import type { GameResult } from "./types";

type TabKey = "naive" | "optimize" | "dashboard";

export default function App() {
  const [tab, setTab] = useState<TabKey>("naive");
  const [maxTurns, setMaxTurns] = useState(8);
  const [seed, setSeed] = useState(() => Math.floor(Math.random() * 1_000_000) + 1);
  const [naiveResult, setNaiveResult] = useState<GameResult | null>(null);

  return (
    <div className="layout">
      <Sidebar maxTurns={maxTurns} setMaxTurns={setMaxTurns} seed={seed} setSeed={setSeed} />
      <main className="main">
        <h1>⚡ Horcrux Hunt: Token Wars</h1>
        <p className="caption">
          Harry hunts Horcruxes across 15 locations. Voldemort protects them. Both are
          real Bedrock agents built with the Strands SDK. Play it naive first, then apply
          the AI Cost Optimization patterns one at a time and watch the real token/cost
          numbers move.
        </p>

        <div className="tabs">
          <button className={`tab ${tab === "naive" ? "active" : ""}`} onClick={() => setTab("naive")}>
            1) Naive Mode
          </button>
          <button className={`tab ${tab === "optimize" ? "active" : ""}`} onClick={() => setTab("optimize")}>
            2) Optimize
          </button>
          <button className={`tab ${tab === "dashboard" ? "active" : ""}`} onClick={() => setTab("dashboard")}>
            3) Dashboard
          </button>
        </div>

        {/* Keep tabs mounted so an in-flight game run isn't lost on tab switch. */}
        <div style={{ display: tab === "naive" ? "block" : "none" }}>
          <NaiveTab maxTurns={maxTurns} seed={seed} onResult={setNaiveResult} />
        </div>
        <div style={{ display: tab === "optimize" ? "block" : "none" }}>
          <OptimizeTab maxTurns={maxTurns} seed={seed} naiveResult={naiveResult} />
        </div>
        <div style={{ display: tab === "dashboard" ? "block" : "none" }}>
          <DashboardTab />
        </div>
      </main>
    </div>
  );
}
