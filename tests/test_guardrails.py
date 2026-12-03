import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux.guardrails import GuardrailConfig, GuardrailTripped, check_cost_ceiling, check_turn_limit, detect_loop
from horcrux.game_state import GameState


def test_cost_ceiling_trips():
    cfg = GuardrailConfig(cost_ceiling_per_session_usd=0.10)
    with pytest.raises(GuardrailTripped):
        check_cost_ceiling(cfg, 0.20)


def test_cost_ceiling_ok():
    cfg = GuardrailConfig(cost_ceiling_per_session_usd=0.10)
    check_cost_ceiling(cfg, 0.05)  # should not raise


def test_turn_limit_trips():
    cfg = GuardrailConfig(max_turns_per_conversation=5)
    state = GameState.new_game("test", max_turns=10, seed=1)
    state.turn = 6
    with pytest.raises(GuardrailTripped):
        check_turn_limit(cfg, state)


def test_default_turn_cap_never_cuts_a_full_game_short():
    cfg = GuardrailConfig()
    state = GameState.new_game("test", max_turns=40, seed=1)
    state.turn = 40
    check_turn_limit(cfg, state)  # should not raise


def test_detect_loop_true_for_oscillation():
    actions = ["search", "attack", "search", "attack", "search", "attack"]
    assert detect_loop(actions, window=3) is True


def test_detect_loop_false_for_varied_actions():
    actions = ["search", "attack", "use_ally", "investigate", "fortify", "retreat"]
    assert detect_loop(actions, window=3) is False
