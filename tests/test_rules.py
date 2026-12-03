"""Game rules ported from harryvoldemort_demo_aieng_fin."""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config
from horcrux.belief import BeliefMap
from horcrux.game_state import GameState
from horcrux.tools import build_harry_tools, build_voldemort_tools, ring_neighbours


def _game(seed=1, turn=1):
    state = GameState.new_game("t", 40, seed=seed)
    state.turn = turn
    state.begin_turn()
    belief = BeliefMap.uniform(list(state.belief.keys()))
    h, hbox = build_harry_tools(state, belief, verbose=False)
    v, vbox = build_voldemort_tools(state, belief, verbose=False)
    return state, belief, {t.tool_name: t for t in h}, {t.tool_name: t for t in v}, hbox, vbox


def _occupied(state):
    return next(iter(state.horcrux_locations.values()))


def _empty(state, skip=()):
    return next(l for l in config.LOCATIONS if not state.horcruxes_at(l) and l not in skip)


def test_placement_caps_two_per_location():
    for seed in range(30):
        s = GameState.new_game("t", 40, seed=seed)
        assert max(Counter(s.horcrux_locations.values()).values()) <= config.MAX_HORCRUXES_PER_LOCATION


def test_budgets_harry_two_voldemort_alternates():
    state, *_ = _game(turn=1)
    assert state.harry_budget == 2 and state.voldemort_budget == 1
    state.turn = 2
    state.begin_turn()
    assert state.voldemort_budget == 2


def test_search_auto_destroys_unprotected_and_budget_runs_out():
    state, _, H, _, box, _ = _game()
    loc = _occupied(state)
    H["search"](loc)
    assert box["actions"][-1]["signal"] == "destroyed" and state.kills() == 1
    H["search"](_empty(state))
    assert state.harry_budget == 0
    assert "no actions left" in H["search"](loc)


def test_protection_blocks_search_and_destroy_then_expires():
    state, _, H, V, box, _ = _game()
    loc = _occupied(state)
    V["protect"](loc)
    H["search"](loc)
    assert box["actions"][-1]["signal"] in {"positive", "decoy_detected"} and state.kills() == 0
    H["destroy"](loc)
    assert box["actions"][-1]["signal"] == "positive" and state.kills() == 0
    state.end_harry_phase()
    assert loc not in state.protected


def test_curse_gives_false_negative_once():
    state, _, H, V, box, _ = _game()
    loc = _occupied(state)
    V["bellatrix"](loc)
    H["search"](loc)
    assert box["actions"][-1]["signal"] == "negative" and state.kills() == 0
    assert loc not in state.curses
    H["search"](loc)
    assert box["actions"][-1]["signal"] == "destroyed"


def test_curse_expires_after_three_turns():
    state, _, _, V, _, _ = _game(turn=2)
    V["bellatrix"](config.LOCATIONS[0])
    for t in (3, 4):
        state.turn = t
        state.begin_turn()
        assert config.LOCATIONS[0] in state.curses
    state.turn = 5
    state.begin_turn()
    assert config.LOCATIONS[0] not in state.curses


def test_decoy_only_location_is_auto_cleared_and_decoy_caps():
    state, _, H, V, box, vbox = _game(turn=2)
    a, b = _empty(state), _empty(state, skip=[_empty(state)])
    V["deploy_decoy"](a)
    V["deploy_decoy"](b)
    assert state.active_decoys() == 2
    state.turn = 4
    state.begin_turn()
    assert "already on the board" in V["deploy_decoy"](config.LOCATIONS[0])
    H["search"](a)
    assert box["actions"][-1]["signal"] == "auto_cleared" and a not in state.decoys


def test_relocate_rules():
    state, _, _, V, _, vbox = _game(turn=2)
    src = _occupied(state)
    dst = _empty(state)
    V["relocate"](src, dst)
    assert state.horcruxes_at(dst) and state.total_relocations == 1
    assert state.relocation_log[-1]["target"] == dst
    # the moved Horcrux can't move again
    state.turn = 4
    state.begin_turn()
    if len(state.horcruxes_at(dst)) == 1 and not state.horcruxes_at(src):
        assert "already been moved" in V["relocate"](dst, src)


def test_relocate_respects_location_cap():
    state, _, _, V, _, _ = _game(turn=2)
    full = next(l for l, n in Counter(state.horcrux_locations.values()).items() if n == 2) if 2 in Counter(state.horcrux_locations.values()).values() else None
    if full is None:
        return
    src = next(l for l in state.horcrux_locations.values() if l != full)
    assert "already holds" in V["relocate"](src, full)


def test_follower_usage_limit_and_cooldown():
    state, _, _, V, _, _ = _game(turn=2)
    V["snape"]()
    assert state.voldemort_cooldowns["snape"] == 4
    assert "cooldown" in V["snape"]()
    state.voldemort_cooldowns.clear()
    state.voldemort_budget = 2
    V["snape"]()
    state.voldemort_cooldowns.clear()
    assert "exhausted" in V["snape"]()


def test_draco_and_lucius():
    state, _, _, V, _, _ = _game(turn=2)
    a = _empty(state)
    b = _empty(state, skip=[a])
    V["draco"](a, b)
    assert state.decoys == {a: 1, b: 1} and state.total_decoys_deployed == 2
    occ = sorted(set(state.horcrux_locations.values()))
    assert "can only protect" in V["lucius"](occ[0], a)


def test_ron_is_free_and_adds_an_action():
    state, _, H, _, _, _ = _game()
    H["ron"]()
    assert state.harry_budget == 3 and state.harry_cooldowns["ron"] == 3
    assert "cooldown" in H["ron"]()


def test_neville_is_free_and_clears_decoys():
    state, _, H, V, _, _ = _game(turn=2)
    a = _empty(state)
    V["deploy_decoy"](a)
    H["neville"](a)
    assert a not in state.decoys and state.harry_budget == 2


def test_dumbledore_scans_cluster():
    state, belief, H, _, box, _ = _game()
    loc = _occupied(state)
    H["dumbledore"](loc)
    assert box["actions"][-1]["signal"] == "cluster_hit"
    assert state.harry_cooldowns["dumbledore"] == 3
    assert set(ring_neighbours(loc)) <= set(config.LOCATIONS)


def test_hermione_reveals_last_turns_relocation():
    state, _, _, V, _, _ = _game(turn=2)
    src, dst = _occupied(state), _empty(state)
    V["relocate"](src, dst)
    state.turn = 3
    state.begin_turn()
    belief = BeliefMap.uniform(list(state.belief.keys()))
    h, box = build_harry_tools(state, belief, verbose=False)
    H = {t.tool_name: t for t in h}
    H["hermione"]()
    assert box["actions"][-1]["location"] == dst


def test_too_many_invalid_moves_forfeit_the_turn():
    state, _, H, _, _, _ = _game()
    H["search"]("Atlantis")
    assert state.harry_budget == 2
    out = H["search"]("Narnia")
    assert "forfeited" in out and state.harry_budget == 0
