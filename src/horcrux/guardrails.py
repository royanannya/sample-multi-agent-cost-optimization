"""Pattern 6 -- Kill Switches & Guardrails.

Cheap, deterministic checks that stop a runaway session before it burns
more real Bedrock spend than the demo intends. Mirrors the
`guardrails_config.json` example in the slide deck.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from . import config
from .game_state import GameState


@dataclass
class GuardrailConfig:
    max_tokens_per_turn: int = 4096
    # A runaway guard, not a game rule: it must never cut a legitimate game short.
    max_turns_per_conversation: int = config.MAX_TURNS_LIMIT
    cost_ceiling_per_session_usd: float = 0.50
    retry_limit: int = 2
    loop_window: int = 3  # detect A -> B -> A within this many recent actions


class GuardrailTripped(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def check_turn_tokens(cfg: GuardrailConfig, tokens_this_turn: int) -> None:
    if tokens_this_turn > cfg.max_tokens_per_turn:
        raise GuardrailTripped(
            f"turn used {tokens_this_turn} tokens > max_tokens_per_turn={cfg.max_tokens_per_turn}"
        )


def check_turn_limit(cfg: GuardrailConfig, state: GameState) -> None:
    if state.turn > cfg.max_turns_per_conversation:
        raise GuardrailTripped(
            f"turn {state.turn} > max_turns_per_conversation={cfg.max_turns_per_conversation}"
        )


def check_cost_ceiling(cfg: GuardrailConfig, total_cost_so_far: float) -> None:
    if total_cost_so_far > cfg.cost_ceiling_per_session_usd:
        raise GuardrailTripped(
            f"session cost ${total_cost_so_far:.4f} exceeded ceiling ${cfg.cost_ceiling_per_session_usd:.2f}"
        )


def detect_loop(recent_actions: List[str], window: int = 3) -> bool:
    """Detects an A -> B -> A -> B ... oscillation in the last `window`*2
    actions of a single agent's action log."""
    if len(recent_actions) < window * 2:
        return False
    tail = recent_actions[-window * 2 :]
    a_positions = tail[0::2]
    b_positions = tail[1::2]
    return len(set(a_positions)) == 1 and len(set(b_positions)) == 1 and a_positions[0] != b_positions[0]
