import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config, constraints
from horcrux.belief import BeliefMap
from horcrux.game_state import GameState
from horcrux.tools import build_harry_tools


def _fresh(seed=1, turns=40):
    state = GameState.new_game("t", turns, seed=seed)
    state.turn = 1
    state.begin_turn()
    return state, BeliefMap.uniform(list(state.belief.keys()))


def _tools(state, belief):
    tools, box = build_harry_tools(state, belief, verbose=False)
    return {t.tool_name: t for t in tools}, box


def test_all_horcruxes_required_at_any_turn_count():
    for turns in range(config.MIN_TURNS, config.MAX_TURNS_LIMIT + 1):
        assert config.required_kills(turns) == len(config.HORCRUX_NAMES)


def test_goal_met_only_when_all_destroyed():
    state, _ = _fresh(turns=8)
    assert state.kills_needed() == 7
    names = list(state.destroyed)
    for h in names[:-1]:
        state.destroyed[h] = True
    assert not state.goal_met() and state.kills_needed() == 1
    state.destroyed[names[-1]] = True
    assert state.goal_met()
