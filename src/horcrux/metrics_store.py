"""Persist and read back real per-call token metrics.

Every row in `horcrux_token_metrics` corresponds to exactly one real Bedrock
call made through a Strands Agent. `record_call` is invoked right after that
call returns, using the token counts from `AgentResult.metrics.accumulated_usage`
-- never a synthetic or estimated value.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, asdict
from decimal import Decimal
from typing import Any, Dict, List, Optional

import boto3
from boto3.dynamodb.conditions import Key

from . import config, pricing


def _ddb_resource():
    return boto3.resource("dynamodb", region_name=config.AWS_REGION)


def _to_decimal(obj):
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _to_decimal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_decimal(v) for v in obj]
    return obj


@dataclass
class CallRecord:
    game_id: str
    seq: int
    turn: int
    agent: str  # "harry" | "voldemort" | "router"
    decision_type: str
    model_id: str
    used_llm: bool
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    total_tokens: int
    cost_usd: float
    latency_ms: float
    patterns: Dict[str, bool]
    timestamp: float


_SEQ_COUNTERS: Dict[str, int] = {}


def next_seq(game_id: str) -> int:
    _SEQ_COUNTERS[game_id] = _SEQ_COUNTERS.get(game_id, 0) + 1
    return _SEQ_COUNTERS[game_id]


def record_call(
    game_id: str,
    turn: int,
    agent: str,
    decision_type: str,
    model_id: str,
    used_llm: bool,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int,
    cache_write_tokens: int,
    latency_ms: float,
    patterns: Dict[str, bool],
) -> CallRecord:
    cost = pricing.call_cost(model_id, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens)
    record = CallRecord(
        game_id=game_id,
        seq=next_seq(game_id),
        turn=turn,
        agent=agent,
        decision_type=decision_type,
        model_id=model_id,
        used_llm=used_llm,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        total_tokens=input_tokens + output_tokens,
        cost_usd=cost.total_cost,
        latency_ms=latency_ms,
        patterns=patterns,
        timestamp=time.time(),
    )
    table = _ddb_resource().Table(config.TABLE_TOKEN_METRICS)
    table.put_item(Item=_to_decimal(asdict(record)))
    return record


def get_calls_for_game(game_id: str) -> List[dict]:
    table = _ddb_resource().Table(config.TABLE_TOKEN_METRICS)
    resp = table.query(KeyConditionExpression=Key("game_id").eq(game_id))
    items = resp.get("Items", [])
    while "LastEvaluatedKey" in resp:
        resp = table.query(
            KeyConditionExpression=Key("game_id").eq(game_id),
            ExclusiveStartKey=resp["LastEvaluatedKey"],
        )
        items.extend(resp.get("Items", []))
    return sorted(items, key=lambda i: int(i["seq"]))


def summarize_game(game_id: str) -> Dict[str, Any]:
    calls = get_calls_for_game(game_id)
    total_input = sum(int(c["input_tokens"]) for c in calls)
    total_output = sum(int(c["output_tokens"]) for c in calls)
    total_cache_read = sum(int(c["cache_read_tokens"]) for c in calls)
    total_cache_write = sum(int(c["cache_write_tokens"]) for c in calls)
    total_cost = float(sum(c["cost_usd"] for c in calls))
    llm_calls = [c for c in calls if c["used_llm"]]
    skipped_calls = [c for c in calls if not c["used_llm"]]
    return {
        "num_calls": len(calls),
        "num_llm_calls": len(llm_calls),
        "num_heuristic_calls": len(skipped_calls),
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
        "total_tokens": total_input + total_output,
        "total_cache_read_tokens": total_cache_read,
        "total_cache_write_tokens": total_cache_write,
        "cache_hit_rate": (total_cache_read / total_input) if total_input else 0.0,
        "total_cost_usd": round(total_cost, 6),
        "calls": calls,
    }


def save_run_summary(run: Dict[str, Any]) -> None:
    table = _ddb_resource().Table(config.TABLE_RUNS)
    table.put_item(Item=_to_decimal(run))


def list_runs(limit: int = 50) -> List[dict]:
    table = _ddb_resource().Table(config.TABLE_RUNS)
    resp = table.scan(Limit=limit)
    items = resp.get("Items", [])
    return sorted(items, key=lambda i: float(i.get("timestamp", 0)), reverse=True)
