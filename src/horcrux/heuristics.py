"""Heuristic decision trees -- blog Fix 3: "Skip the LLM Call".

Not every Voldemort move needs a foundation model. When the
`heuristic_voldemort` pattern is on, this module returns a list of concrete
tool calls (up to Voldemort's action budget) when a rule applies, or None when
the situation is genuinely ambiguous and should be escalated to an LLM call.
The orchestrator runs the returned calls through the same tool functions the
LLM uses, so every game rule is still enforced.
"""
from __future__ import annotations

import random
from typing import List, Optional

from . import config
from .belief import BeliefMap
from .game_state import GameState

THREAT_THRESHOLD = 0.2


def _safest_target(state: GameState, belief: BeliefMap, avoid: str) -> Optional[str]:
    options = [
        loc for loc in config.LOCATIONS
        if loc != avoid and state.live_count(loc) < config.MAX_HORCRUXES_PER_LOCATION
    ]
    return min(options, key=lambda l: belief.beliefs.get(l, 0.0)) if options else None


def voldemort_decide(state: GameState, belief: BeliefMap, rng: Optional[random.Random] = None) -> Optional[List[dict]]:
    if not state.remaining_horcruxes():
        return None
    budget = state.voldemort_budget
    plan: List[dict] = []
    ranked = belief.top_targets(len(config.LOCATIONS))

    # Rule 1: Harry is closing in on a real Horcrux -> move it, or shield it.
    for loc, p in ranked[:2]:
        if len(plan) >= budget or p < THREAT_THRESHOLD or not state.horcruxes_at(loc):
            continue
        movable = [h for h in state.horcruxes_at(loc) if h not in state.relocated]
        target = _safest_target(state, belief, loc)
        if movable and target and state.total_relocations < config.MAX_TOTAL_RELOCATIONS:
            plan.append({"tool": "relocate", "args": {"source_location": loc, "target_location": target}, "reason": "rule:harry_closing_in"})
        elif state.total_protects < config.MAX_PROTECTS:
            plan.append({"tool": "protect", "args": {"location": loc}, "reason": "rule:harry_closing_in"})

    # Rule 2: Harry is focused -> plant a decoy on his top empty guess.
    if len(plan) < budget and belief.entropy() < 2.5:
        can_decoy = (
            state.active_decoys() < config.MAX_ACTIVE_DECOYS
            and state.total_decoys_deployed < config.MAX_TOTAL_DECOYS
        )
        spot = next((l for l, _ in ranked if not state.horcruxes_at(l) and not state.decoys.get(l)), None)
        if can_decoy and spot:
            plan.append({"tool": "deploy_decoy", "args": {"location": spot}, "reason": "rule:harry_focused"})

    # Rule 3: early game, Harry knows nothing -> shield the Horcrux he rates highest.
    if not plan and state.turn < max(2, state.max_turns // 4) and belief.entropy() > 3.0:
        spot = next((l for l, _ in ranked if state.horcruxes_at(l)), None)
        if spot and state.total_protects < config.MAX_PROTECTS:
            plan.append({"tool": "protect", "args": {"location": spot}, "reason": "rule:early_uncertainty"})

    return plan or None
