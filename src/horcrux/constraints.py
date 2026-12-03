"""Constraint pruning -- blog Fix 1: "Bound the Problem".

A 0.2ms Python function that rejects invalid actions before the LLM ever
sees them. Without this (naive mode), the model is handed all 15 locations x
6 action types (90 combinations) and has to reason in text about which ones
are even legal. With it, the action space handed to the model shrinks to
whatever is actually valid this turn.
"""

from __future__ import annotations

from typing import List

from . import config
from .game_state import GameState


LOCATION_TOOLS = ("search", "destroy", "dumbledore", "neville")


def valid_locations_for_harry(state: GameState) -> List[str]:
    """Every location is always a legal target; the rules restrict tools, not places."""
    return list(config.LOCATIONS)


def valid_actions_for_harry(state: GameState) -> List[dict]:
    """Every action that is legal for Harry right now -- the same set the tools
    accept in every mode. Pruning removes only what the rules forbid: tools on
    cooldown, and tools that cost an action once the action budget is spent.
    Naive mode skips this and leaves the model to work it out from the rules."""
    def usable(tool: str) -> bool:
        if state.harry_cooldowns.get(tool, 0) > 0:
            return False
        return tool in config.HARRY_FREE_TOOLS or state.harry_budget > 0

    actions: List[dict] = []
    for tool in LOCATION_TOOLS:
        if usable(tool):
            actions.extend({"action": tool, "location": loc} for loc in valid_locations_for_harry(state))
    for tool in ("hermione", "ron"):
        if usable(tool):
            actions.append({"action": tool, "location": None})
    return actions


def all_raw_actions() -> List[dict]:
    """The full, unpruned 15 x 6 = 90 action space used in naive mode."""
    actions = []
    for loc in config.LOCATIONS:
        for act in config.HARRY_ACTIONS:
            actions.append({"action": act, "location": loc})
    return actions
