"""Pattern 1 -- Tiered Model Routing.

Naive mode always calls the biggest model (Sonnet) for every decision, no
matter how trivial. With routing enabled, the "decision_type" of the call
picks the cheapest model capable of doing that job:

    intent / formatting  -> Nova Lite
    routine tactical move -> Haiku
    genuinely strategic   -> Sonnet
"""

from __future__ import annotations

from . import config

DecisionType = str  # "intent" | "tactical" | "strategic"


def pick_model(decision_type: DecisionType, tiered_routing_enabled: bool) -> str:
    if not tiered_routing_enabled:
        return config.MODEL_SONNET
    if decision_type == "intent":
        return config.MODEL_NOVA_LITE
    if decision_type == "tactical":
        return config.MODEL_HAIKU
    return config.MODEL_SONNET
