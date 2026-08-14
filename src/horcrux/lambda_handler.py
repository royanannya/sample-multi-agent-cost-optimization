"""AWS Lambda entry point.

Deployed via `infra/template.yaml`. Streamlit (or any other caller) invokes
this function synchronously with a JSON payload describing which game to
run; the function runs the whole game loop against real Bedrock + DynamoDB
and returns the summary. Kept as a thin wrapper so the same orchestrator
code path also runs in-process for fast local development (see
`app/streamlit_app.py`'s "local" run mode).
"""

from __future__ import annotations

import json

from . import config
from .config import PatternFlags
from .game_state import ensure_tables_exist
from .orchestrator import run_game


def handler(event, context=None):
    ensure_tables_exist()

    body = event.get("body", event) if isinstance(event, dict) else {}
    if isinstance(body, str):
        body = json.loads(body)

    mode_label = body.get("mode_label", "naive")
    max_turns = int(body.get("max_turns", config.DEFAULT_MAX_TURNS))
    seed = body.get("seed")
    pattern_dict = body.get("patterns", {})
    patterns = PatternFlags(**{k: bool(v) for k, v in pattern_dict.items() if k in PatternFlags().as_dict()})

    result = run_game(mode_label=mode_label, patterns=patterns, max_turns=max_turns, seed=seed)

    response_body = {
        "game_id": result["state"].game_id,
        "status": result["state"].status,
        "turns_played": result["state"].turn,
        "summary": {k: v for k, v in result["summary"].items() if k != "calls"},
        "run_record": result["run_record"],
    }
    return {"statusCode": 200, "body": json.dumps(response_body, default=str)}
