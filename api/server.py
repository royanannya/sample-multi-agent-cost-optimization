"""FastAPI wrapper around the Horcrux Hunt orchestrator.

The React frontend cannot call ``run_game()`` in-process the way the old
Streamlit app did, so this thin HTTP layer exposes the same operations over
JSON / Server-Sent Events. Every endpoint drives the *real* orchestrator,
which makes real Amazon Bedrock + DynamoDB calls -- nothing here is faked,
exactly like the Streamlit build.

Run it with:

    make api            # uvicorn api.server:app --reload --port 8000

Endpoints
---------
GET  /api/aws-status            -> credentials + Bedrock reachability
POST /api/tables                -> create / verify the horcrux_* DynamoDB tables
GET  /api/patterns              -> optimization pattern keys + descriptions
GET  /api/runs?limit=100        -> dashboard rows from horcrux_runs
POST /api/run                   -> stream a full game as SSE turn events
"""

from __future__ import annotations

import json
import queue
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

# Make the in-repo ``horcrux`` package importable (mirrors streamlit_app.py).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config, metrics_store  # noqa: E402
from horcrux.config import PATTERN_DESCRIPTIONS, PatternFlags  # noqa: E402
from horcrux.game_state import GameState, ensure_tables_exist  # noqa: E402
from horcrux.orchestrator import run_game  # noqa: E402

app = FastAPI(title="Horcrux Hunt: Token Wars API")

# The Vite dev server runs on a different origin (5173) than this API (8000).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Serialization helpers -- turn GameState into the same shapes the Streamlit
# UI derived from ui_helpers.spectator_board_df / calls_dataframe.
# ---------------------------------------------------------------------------


def _ordered_locations(state: GameState) -> List[str]:
    all_locs = sorted(config.LOCATIONS)
    with_horcrux = [
        loc
        for loc in all_locs
        if any(l == loc and not state.destroyed.get(h) for h, l in state.horcrux_locations.items())
    ]
    rest = [loc for loc in all_locs if loc not in with_horcrux]
    return with_horcrux + rest


def _spectator_board(state: GameState) -> List[Dict[str, Any]]:
    """God's-eye board rows -- same god's-eye view the Streamlit spectator
    table showed, built purely from live GameState (never LLM output)."""
    last_turn = state.turn
    harry_here = {
        l.get("location")
        for l in state.log
        if l.get("actor") == "harry" and l.get("turn") == last_turn and l.get("location")
    }

    rows: List[Dict[str, Any]] = []
    for loc in _ordered_locations(state):
        live = [h for h, l in state.horcrux_locations.items() if l == loc and not state.destroyed.get(h)]
        dead = [h for h, l in state.horcrux_locations.items() if l == loc and state.destroyed.get(h)]
        markers: List[str] = []
        if live:
            markers.append(f"🔮 x{len(live)}")
        if dead:
            markers.append(f"💥 x{len(dead)}")
        if state.decoys.get(loc):
            markers.append(f"🎭 decoy x{state.decoys[loc]}")
        if loc in state.protected:
            markers.append("🛡 protected")
        if loc in state.curses:
            markers.append(f"☠ cursed (until t{state.curses[loc]})")
        if loc in harry_here:
            markers.append("🔦 Harry here")
        rows.append(
            {
                "location": loc,
                "contents": " ".join(markers) if markers else "—",
                "horcruxes": ", ".join(live),
            }
        )
    return rows


def _call_rows(calls: List[dict]) -> List[Dict[str, Any]]:
    """Flatten the DynamoDB per-call metric items into JSON-safe rows."""
    rows: List[Dict[str, Any]] = []
    for c in calls:
        rows.append(
            {
                "turn": int(c.get("turn", 0)),
                "agent": c.get("agent"),
                "decision_type": c.get("decision_type"),
                "model_id": c.get("model_id"),
                "used_llm": bool(c.get("used_llm")),
                "input_tokens": int(c.get("input_tokens", 0)),
                "output_tokens": int(c.get("output_tokens", 0)),
                "cache_read_tokens": int(c.get("cache_read_tokens", 0)),
                "cache_write_tokens": int(c.get("cache_write_tokens", 0)),
                "total_tokens": int(c.get("total_tokens", 0)),
                "cost_usd": float(c.get("cost_usd", 0)),
                "latency_ms": float(c.get("latency_ms", 0)),
            }
        )
    return rows


def _summary_payload(summary: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in summary.items() if k != "calls"}
    out["calls"] = _call_rows(summary.get("calls", []))
    # Make every number JSON-native (summarize_game may hand back Decimals).
    out["total_tokens"] = int(out.get("total_tokens", 0))
    out["total_cost_usd"] = float(out.get("total_cost_usd", 0))
    out["num_llm_calls"] = int(out.get("num_llm_calls", 0))
    out["num_heuristic_calls"] = int(out.get("num_heuristic_calls", 0))
    out["cache_hit_rate"] = float(out.get("cache_hit_rate", 0))
    return out


def _run_record_payload(run_record: Dict[str, Any]) -> Dict[str, Any]:
    r = dict(run_record)
    r["total_tokens"] = int(r.get("total_tokens", 0))
    r["total_cost_usd"] = float(r.get("total_cost_usd", 0))
    r["num_llm_calls"] = int(r.get("num_llm_calls", 0))
    r["num_heuristic_calls"] = int(r.get("num_heuristic_calls", 0))
    r["cache_hit_rate"] = float(r.get("cache_hit_rate", 0))
    return r


# ---------------------------------------------------------------------------
# Simple JSON endpoints
# ---------------------------------------------------------------------------


@app.get("/api/aws-status")
def aws_status() -> Dict[str, Any]:
    status: Dict[str, Any] = {
        "credentials": False,
        "bedrock_access": False,
        "account": None,
        "region": config.AWS_REGION,
        "error": None,
    }
    try:
        import boto3

        sts = boto3.client("sts", region_name=config.AWS_REGION)
        ident = sts.get_caller_identity()
        status["credentials"] = True
        status["account"] = ident.get("Account")
    except Exception as exc:  # noqa: BLE001
        status["error"] = str(exc)
        return status
    try:
        import boto3

        bedrock = boto3.client("bedrock", region_name=config.AWS_REGION)
        bedrock.list_foundation_models(byProvider="anthropic")
        status["bedrock_access"] = True
    except Exception as exc:  # noqa: BLE001
        status["error"] = str(exc)
    return status


@app.post("/api/tables")
def create_tables() -> Dict[str, Any]:
    created = ensure_tables_exist()
    return {"created": created}


@app.get("/api/patterns")
def patterns() -> Dict[str, Any]:
    # Preserve the declaration order of PatternFlags so the UI lists them in
    # the same "optimization ladder" order the blog/slides use.
    keys = list(PatternFlags().as_dict().keys())
    return {"keys": keys, "descriptions": {k: PATTERN_DESCRIPTIONS[k] for k in keys}}


@app.get("/api/runs")
def runs(limit: int = 100) -> Dict[str, Any]:
    rows = metrics_store.list_runs(limit=limit)
    out: List[Dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "run_id": r.get("run_id"),
                "mode_label": r.get("mode_label"),
                "pattern_label": r.get("pattern_label"),
                "status": r.get("status"),
                "turns_played": int(r.get("turns_played", 0)),
                "total_tokens": int(r.get("total_tokens", 0)),
                "total_cost_usd": float(r.get("total_cost_usd", 0)),
                "cache_hit_rate": float(r.get("cache_hit_rate", 0)),
                "num_llm_calls": int(r.get("num_llm_calls", 0)),
                "num_heuristic_calls": int(r.get("num_heuristic_calls", 0)),
                "timestamp": float(r.get("timestamp", 0)),
            }
        )
    return {"runs": out}


# ---------------------------------------------------------------------------
# Streaming game run (Server-Sent Events)
# ---------------------------------------------------------------------------


class RunRequest(BaseModel):
    mode_label: str = "naive"
    max_turns: int = Field(config.DEFAULT_MAX_TURNS, ge=config.MIN_TURNS, le=config.MAX_TURNS_LIMIT)
    seed: Optional[int] = None
    patterns: Dict[str, bool] = {}


def _sse(event: str, data: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@app.post("/api/run")
def run(req: RunRequest) -> StreamingResponse:
    """Run a full game and stream each turn as it happens.

    ``run_game`` is synchronous and blocking, so we run it on a worker
    thread and pump its ``progress_cb`` turns through a queue into the SSE
    response. This mirrors the Streamlit live-log, where each turn appeared
    the moment Bedrock returned it.
    """
    flags = PatternFlags(
        **{k: bool(v) for k, v in req.patterns.items() if k in PatternFlags().as_dict()}
    )

    events: "queue.Queue[tuple[str, Dict[str, Any]]]" = queue.Queue()
    _DONE = object()

    current_turn = {"n": 1}

    def progress_cb(update: dict) -> None:
        state: GameState = update["state"]
        current_turn["n"] = update["turn"] + 1
        events.put(
            (
                "turn",
                {
                    "turn": update["turn"],
                    "harry": update.get("harry")
                    and {
                        "action": update["harry"].get("action"),
                        "narration": update["harry"].get("narration", ""),
                    },
                    "voldemort": update.get("voldemort")
                    and {
                        "action": update["voldemort"].get("action"),
                        "narration": update["voldemort"].get("narration", ""),
                    },
                    "board": _spectator_board(state),
                    "status": state.status,
                },
            )
        )

    def activity_cb(update: dict) -> None:
        events.put(("activity", {"turn": current_turn["n"], **update}))

    result_holder: Dict[str, Any] = {}

    def worker() -> None:
        try:
            ensure_tables_exist()
            result = run_game(
                mode_label=req.mode_label,
                patterns=flags,
                max_turns=req.max_turns,
                seed=req.seed,
                progress_cb=progress_cb,
                activity_cb=activity_cb,
            )
            result_holder["result"] = result
        except Exception as exc:  # noqa: BLE001
            result_holder["error"] = str(exc)
        finally:
            events.put((_DONE, {}))  # type: ignore[arg-type]

    def stream():
        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        while True:
            event, data = events.get()
            if event is _DONE:
                break
            yield _sse(event, data)

        thread.join()
        if "error" in result_holder:
            yield _sse("error", {"message": result_holder["error"]})
            return

        result = result_holder["result"]
        state: GameState = result["state"]
        yield _sse(
            "done",
            {
                "game_id": state.game_id,
                "status": state.status,
                "turns_played": state.turn,
                "summary": _summary_payload(result["summary"]),
                "run_record": _run_record_payload(result["run_record"]),
            },
        )

    return StreamingResponse(stream(), media_type="text/event-stream")
