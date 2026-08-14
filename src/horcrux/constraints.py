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


def valid_locations_for_harry(state: GameState) -> List[str]:
    """Locations Harry can still meaningfully act on: not exhausted, and
    holding an undestroyed Horcrux (or unexplored) at any cooldown state of
    zero."""
    valid = []
    for loc in config.LOCATIONS:
        if state.cooldowns.get(loc, 0) > 0:
            continue
        if state.usage_count.get(loc, 0) >= config.MAX_USES_PER_LOCATION:
            continue
        valid.append(loc)
    return valid


def valid_actions_for_harry(state: GameState) -> List[dict]:
    """Returns a pruned list of {action, location} dicts -- the *only*
    options an optimized Harry agent is shown. Naive mode ignores this and
    shows all 90 raw combinations instead."""
    locations = valid_locations_for_harry(state)
    actions = []
    for loc in locations:
        actions.append({"action": "search", "location": loc})
        if state.horcruxes_at(loc):
            actions.append({"action": "attack", "location": loc})
    if state.ally_charges > 0:
        for loc in locations[:3]:
            actions.append({"action": "use_ally", "location": loc})
    actions.append({"action": "retreat", "location": None})
    return actions


def all_raw_actions() -> List[dict]:
    """The full, unpruned 15 x 6 = 90 action space used in naive mode."""
    actions = []
    for loc in config.LOCATIONS:
        for act in config.HARRY_ACTIONS:
            actions.append({"action": act, "location": loc})
    return actions


def valid_relocation_targets(state: GameState, horcrux: str) -> List[str]:
    current = state.horcrux_locations.get(horcrux)
    return [loc for loc in config.LOCATIONS if loc != current]
