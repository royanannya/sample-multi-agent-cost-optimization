"""Optimization patterns may change cost, never the rules of the game."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config
from horcrux.belief import BeliefMap
from horcrux.constraints import valid_actions_for_harry
from horcrux.game_state import GameState
from horcrux.tools import build_harry_tools, select_relevant_harry_tools


def _state(**changes):
    state = GameState.new_game("t", 20, seed=4)
    state.turn = 2
    state.begin_turn()
    for k, v in changes.items():
        setattr(state, k, v)
    return state


def _accepted(state, action, location):
    """Run one call on a copy of the state and report whether the rules allowed it."""
    copy = GameState.from_item(state.to_item())
    tools, box = build_harry_tools(copy, BeliefMap.uniform(config.LOCATIONS), verbose=False)
    fn = {t.tool_name: t for t in tools}[action]
    fn(location) if location else fn()
    return box["actions"][-1]["signal"] != "invalid"


SCENARIOS = [
    {},
    {"harry_cooldowns": {"dumbledore": 2, "ron": 1}},
    {"harry_budget": 0},
    {"harry_budget": 0, "harry_cooldowns": {"neville": 3}},
]


def test_pruned_list_is_exactly_the_legal_moves():
    for changes in SCENARIOS:
        state = _state(**changes)
        listed = {(a["action"], a["location"]) for a in valid_actions_for_harry(state)}
        for action in config.HARRY_ACTIONS:
            targets = [None] if action in ("hermione", "ron") else config.LOCATIONS
            for loc in targets:
                assert ((action, loc) in listed) == _accepted(state, action, loc), (changes, action, loc)


def test_injected_tools_are_exactly_the_legal_tools():
    for changes in SCENARIOS:
        state = _state(**changes)
        tools, _ = build_harry_tools(state, BeliefMap.uniform(config.LOCATIONS), verbose=False)
        injected = {t.tool_name for t in select_relevant_harry_tools(state, BeliefMap.uniform(config.LOCATIONS), tools)}
        legal = {a["action"] for a in valid_actions_for_harry(state)}
        assert injected == legal, changes


def test_both_system_prompts_state_the_same_caps():
    from horcrux import prompts

    for naive, compact in (
        (prompts.HARRY_SYSTEM_NAIVE, prompts.HARRY_SYSTEM_TOKEN_AWARE),
        (prompts.VOLDEMORT_SYSTEM_NAIVE, prompts.VOLDEMORT_SYSTEM_TOKEN_AWARE),
    ):
        for text in (naive, compact):
            assert "invalid" in text
    for text in (prompts.HARRY_SYSTEM_NAIVE, prompts.HARRY_SYSTEM_TOKEN_AWARE):
        assert "all 7" in text or "all seven" in text
        assert "cooldown 3" in text or "cooldown 3 turns" in text
    for text in (prompts.VOLDEMORT_SYSTEM_NAIVE, prompts.VOLDEMORT_SYSTEM_TOKEN_AWARE):
        assert "3 per game" in text or "3/game" in text
        assert "8 per" in text or "8/game" in text
