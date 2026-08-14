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


def test_cooldown_excludes_location():
    state = GameState.new_game("test", max_turns=5, seed=1)
    loc = config.LOCATIONS[0]
    state.cooldowns[loc] = 2
    valid = valid_locations_for_harry(state)
    assert loc not in valid


def test_exhausted_location_excluded():
    state = GameState.new_game("test", max_turns=5, seed=1)
    loc = config.LOCATIONS[1]
    state.usage_count[loc] = config.MAX_USES_PER_LOCATION
    valid = valid_locations_for_harry(state)
    assert loc not in valid
