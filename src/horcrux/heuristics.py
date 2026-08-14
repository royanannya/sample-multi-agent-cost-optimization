"""Heuristic decision trees -- blog Fix 3: "Skip the LLM Call".

Not every Voldemort move needs a foundation model. Roughly 60% of situations
in the blog's own measurements had an obvious optimal move. This module
returns a concrete action dict when a rule applies, or None when the
situation is genuinely ambiguous and should be escalated to an LLM call.
"""

from __future__ import annotations

import random
from typing import Optional

from .belief import BeliefMap
from .game_state import GameState


def voldemort_decide(state: GameState, belief: BeliefMap, rng: Optional[random.Random] = None) -> Optional[dict]:
    rng = rng or random.Random()
    remaining = state.remaining_horcruxes()
    if not remaining:
        return None

    top_loc, top_p = belief.top_targets(1)[0] if belief.beliefs else (None, 0.0)

    # Rule 1: Harry is one confident guess away from a real Horcrux -> relocate it.
    if top_loc and top_p > 0.45:
        threatened = [h for h in state.horcruxes_at(top_loc) if not state.destroyed.get(h)]
        if threatened:
            return {"action": "relocate", "horcrux": threatened[0], "reason": "rule:harry_adjacent"}

    # Rule 2: Harry is confident (low entropy) but not yet at 0.45 -> plant a decoy nearby.
    if belief.entropy() < 1.5 and top_loc and not state.decoys.get(top_loc):
        return {"action": "plant_decoy", "location": top_loc, "reason": "rule:high_confidence"}

    # Rule 3: early game, high uncertainty -> do nothing, save budget.
    if state.turn < max(2, state.max_turns // 4) and belief.entropy() > 3.0:
        return {"action": "wait", "reason": "rule:early_uncertainty"}

    # Otherwise: genuinely ambiguous -> escalate to the LLM.
    return None
