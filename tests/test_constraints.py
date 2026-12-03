import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config
from horcrux.constraints import all_raw_actions, valid_actions_for_harry, valid_locations_for_harry
from horcrux.game_state import GameState


def test_raw_action_space_is_90():
    actions = all_raw_actions()
    assert len(actions) == len(config.LOCATIONS) * len(config.HARRY_ACTIONS)
    assert len(actions) == 90


def test_pruning_shrinks_action_space():
    state = GameState.new_game("test", max_turns=5, seed=42)
    pruned = valid_actions_for_harry(state)
    assert len(pruned) < len(all_raw_actions())


def test_tool_on_cooldown_is_not_offered():
    state = GameState.new_game("test", max_turns=5, seed=1)
    assert any(a["action"] == "dumbledore" for a in valid_actions_for_harry(state))
    state.harry_cooldowns["dumbledore"] = 2
    assert not any(a["action"] == "dumbledore" for a in valid_actions_for_harry(state))


def test_every_location_stays_legal():
    state = GameState.new_game("test", max_turns=5, seed=1)
    state.turn = 3
    state.signals.append({"turn": 2, "location": config.LOCATIONS[1], "signal": "negative", "actor": "harry"})
    assert valid_locations_for_harry(state) == config.LOCATIONS


def test_spent_budget_leaves_only_free_tools():
    state = GameState.new_game("test", max_turns=5, seed=1)
    state.harry_budget = 0
    assert {a["action"] for a in valid_actions_for_harry(state)} == config.HARRY_FREE_TOOLS


def test_pruning_does_not_leak_horcrux_positions():
    state = GameState.new_game("test", max_turns=5, seed=1)
    destroy_targets = {a["location"] for a in valid_actions_for_harry(state) if a["action"] == "destroy"}
    assert destroy_targets == set(config.LOCATIONS)
