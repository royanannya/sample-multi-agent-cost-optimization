import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux.belief import BeliefMap
from horcrux.game_state import GameState
from horcrux.heuristics import voldemort_decide


def test_high_confidence_triggers_relocate_or_decoy():
    state = GameState.new_game("test", max_turns=10, seed=7)
    state.turn = 5
    locations = list(state.belief.keys())
    belief = BeliefMap({loc: 0.01 for loc in locations})
    top_loc = locations[0]
    belief.beliefs[top_loc] = 1.0 - 0.01 * (len(locations) - 1)
    action = voldemort_decide(state, belief, rng=random.Random(1))
    assert action is not None
    assert action["action"] in {"relocate", "plant_decoy"}


def test_early_high_uncertainty_waits():
    state = GameState.new_game("test", max_turns=10, seed=7)
    state.turn = 1
    locations = list(state.belief.keys())
    belief = BeliefMap.uniform(locations)
    action = voldemort_decide(state, belief, rng=random.Random(1))
    assert action is not None
    assert action["action"] == "wait"


def test_no_remaining_horcruxes_returns_none():
    state = GameState.new_game("test", max_turns=10, seed=7)
    for h in state.destroyed:
        state.destroyed[h] = True
    belief = BeliefMap.uniform(list(state.belief.keys()))
    assert voldemort_decide(state, belief) is None
