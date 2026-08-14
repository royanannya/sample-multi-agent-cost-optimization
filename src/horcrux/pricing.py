"""Turn real Bedrock `usage` blocks into real dollar figures.

Every function here takes token counts that came back from an actual
Bedrock InvokeModel/Converse response (via the Strands Agent's
`metrics.accumulated_usage`) and multiplies them by the published rate for
that specific model. No cost number in this app is a guess -- the tokens are
real, only the *price per token* is a config constant that can go stale if
AWS changes pricing.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import config


@dataclass
class CallCost:
    model_id: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def rates(self) -> dict:
        return config.PRICING_PER_1K.get(
            self.model_id, {"input": 0.003, "output": 0.015}
        )

    @property
    def fresh_input_tokens(self) -> int:
        return max(self.input_tokens - self.cache_read_tokens, 0)

    @property
    def input_cost(self) -> float:
        rate = self.rates["input"]
        fresh_cost = (self.fresh_input_tokens / 1000.0) * rate
        cache_read_cost = (self.cache_read_tokens / 1000.0) * rate * config.CACHE_READ_DISCOUNT
        cache_write_cost = (self.cache_write_tokens / 1000.0) * rate
        return fresh_cost + cache_read_cost + cache_write_cost

    @property
    def output_cost(self) -> float:
        return (self.output_tokens / 1000.0) * self.rates["output"]

    @property
    def total_cost(self) -> float:
        return round(self.input_cost + self.output_cost, 8)


def call_cost(
    model_id: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> CallCost:
    return CallCost(
        model_id=model_id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
    )


def estimate_game_cost(
    num_agents: int,
    turns: int,
    avg_context_tokens: int,
    model_id: str,
    queries_per_day: int = 1,
) -> dict:
    """Slide-10-style back-of-envelope estimate, used for the pre-run warning
    in the UI (before any real call is made) -- NOT used for the metrics
    shown after a run, which come from real usage.
    """
    rates = config.PRICING_PER_1K.get(model_id, {"input": 0.003, "output": 0.015})
    input_tokens = num_agents * turns * avg_context_tokens
    output_tokens = int(input_tokens * 0.2)
    per_query = (input_tokens / 1000.0) * rates["input"] + (output_tokens / 1000.0) * rates["output"]
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_per_game": round(per_query, 4),
        "cost_per_day": round(per_query * queries_per_day, 2),
        "cost_per_month": round(per_query * queries_per_day * 30, 2),
    }
