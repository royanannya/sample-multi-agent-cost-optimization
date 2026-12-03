import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config
from horcrux.belief import BeliefMap
from horcrux.game_state import GameState
from horcrux.heuristics import voldemort_decide


def _state(turn):
    state = GameState.new_game("test", max_turns=10, seed=7)
    state.turn = turn
    state.begin_turn()
    return state


def test_high_confidence_triggers_relocate_or_protect():
    state = _state(5)
    locations = list(state.belief.keys())
    belief = BeliefMap({loc: 0.01 for loc in locations})
    top_loc = locations[0]
    belief.beliefs[top_loc] = 1.0 - 0.01 * (len(locations) - 1)
    state.horcrux_locations[next(iter(state.horcrux_locations))] = top_loc
    plan = voldemort_decide(state, belief, rng=random.Random(1))
    assert plan is not None
    assert plan[0]["tool"] in {"relocate", "protect"}
    assert len(plan) <= state.voldemort_budget


def test_early_high_uncertainty_protects():
    state = _state(1)
    plan = voldemort_decide(state, BeliefMap.uniform(list(state.belief.keys())), rng=random.Random(1))
    assert plan is not None
    assert plan[0]["tool"] == "protect"
    assert state.horcruxes_at(plan[0]["args"]["location"])


def test_no_protect_once_the_cap_is_used():
    state = _state(1)
    state.total_protects = config.MAX_PROTECTS
    plan = voldemort_decide(state, BeliefMap.uniform(list(state.belief.keys())), rng=random.Random(1))
    assert not plan or all(step["tool"] != "protect" for step in plan)


def test_no_remaining_horcruxes_returns_none():
    state = _state(1)
    for h in state.destroyed:
        state.destroyed[h] = True
    assert voldemort_decide(state, BeliefMap.uniform(list(state.belief.keys()))) is None
