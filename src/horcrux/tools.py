"""Strands `@tool` functions.

Harry and Voldemort don't just emit text -- they act by calling real Python
functions that mutate the actual `GameState`. This is what makes the game
"real": the LLM's tool-call decision genuinely changes what happens next,
and the tool-call token overhead you see in the metrics is genuine tool-use
overhead from Bedrock, not something we typed in ourselves.

Rules follow the harryvoldemort_demo_aieng_fin engine: per-turn action
budgets, per-tool cooldowns and usage limits, protections, decoys and curses.
Every rule is enforced inside the tool itself, so every mode goes through
exactly the same checks.

Naive mode exposes all tools with long, verbose docstrings every turn
(Multiplier #3 -- Tool Schema Bloating). Dynamic Tool Injection mode
narrows the toolset down to only what's relevant this turn.

Note: docstrings are built as plain strings and assigned to `__doc__`
*before* wrapping with `strands.tool`, because the decorator reads the
docstring at decoration time to build the tool schema sent to Bedrock --
an f-string used directly as a docstring literal is not captured as
`__doc__` by Python, so it would silently produce an empty tool description.
"""

from __future__ import annotations

import random
from typing import Callable, Dict, List, Optional, Tuple

from strands import tool as _tool

from .belief import BeliefMap
from .game_state import GameState
from . import config


def _make_tool(func: Callable, doc: str):
    func.__doc__ = doc
    return _tool(func)


VERBOSE_SUFFIX = (
    "\n\nThis action may consume one of your limited actions this turn. Consider "
    "the full game history, your remaining action budget and every tool's "
    "cooldown before choosing this over the other available action types."
)


def ring_neighbours(location: str) -> List[str]:
    """The two locations either side of `location` on the board ring."""
    i = config.LOCATIONS.index(location)
    n = len(config.LOCATIONS)
    return [config.LOCATIONS[(i - 1) % n], config.LOCATIONS[(i + 1) % n]]


def _summary(actions: List[dict]) -> dict:
    names = [a["action"] for a in actions if a.get("signal") != "invalid"]
    return {"action": " → ".join(names) if names else "none", "steps": actions}


# ---------------------------------------------------------------------------
# Harry's tools
# ---------------------------------------------------------------------------
HARRY_TOOL_NAMES = list(config.HARRY_ACTIONS)


def build_harry_tools(
    state: GameState,
    belief: BeliefMap,
    verbose: bool,
    activity_cb=None,
) -> Tuple[List[Callable], dict]:
    result_box: dict = {"actions": []}
    suffix = VERBOSE_SUFFIX if verbose else ""
    rng = random.Random(f"{state.game_id}:{state.turn}")

    def _record(action: str, location, signal: str, detail: str) -> str:
        if activity_cb:
            activity_cb({"agent": "harry", "kind": "tool", "label": action, "location": location})
        result_box["actions"].append({"action": action, "location": location, "signal": signal})
        result_box["action"] = _summary(result_box["actions"])
        if signal != "invalid" and location:
            state.signals.append({"turn": state.turn, "location": location, "signal": signal, "actor": "harry"})
        state.log.append({"turn": state.turn, "actor": "harry", "action": action, "location": location, "detail": detail})
        return detail

    def _invalid(action: str, location, reason: str) -> str:
        n = state.invalid_this_turn.get("harry", 0) + 1
        state.invalid_this_turn["harry"] = n
        msg = f"Invalid move: {reason}"
        if n >= config.MAX_INVALID_ACTIONS_PER_TURN:
            state.harry_budget = 0
            msg += " Too many invalid moves: the rest of this turn is forfeited."
        return _record(action, location, "invalid", msg)

    def _precheck(action: str, location=None, needs_location: bool = False) -> Optional[str]:
        if action not in config.HARRY_FREE_TOOLS and state.harry_budget <= 0:
            return "no actions left this turn."
        left = state.harry_cooldowns.get(action, 0)
        if left > 0:
            return f"{action} is on cooldown for {left} more turn(s)."
        if needs_location and location not in config.LOCATIONS:
            return f"'{location}' is not a real location."
        return None

    def _spend(action: str) -> None:
        if action not in config.HARRY_FREE_TOOLS:
            state.harry_budget -= 1
        if action in config.HARRY_TOOL_COOLDOWNS:
            state.harry_cooldowns[action] = config.HARRY_TOOL_COOLDOWNS[action]

    def _destroy_one(location: str) -> str:
        h = state.horcruxes_at(location)[0]
        state.destroyed[h] = True
        return h

    def search(location: str) -> str:
        """Search a location. An unprotected Horcrux there is found and destroyed at once.
        Args:
            location: The name of the location to search.
        """
        err = _precheck("search", location, needs_location=True)
        if err:
            return _invalid("search", location, err)
        _spend("search")
        if location in state.curses:
            # Bellatrix's curse: a false negative, and the curse is used up.
            del state.curses[location]
            belief.update_on_signal(location, "negative")
            return _record("search", location, "negative", f"Nothing at {location}.")
        live = state.horcruxes_at(location)
        has_decoy = state.decoys.get(location, 0) > 0
        if live and location not in state.protected:
            h = _destroy_one(location)
            return _record("search", location, "destroyed", f"You found and destroyed {h} at {location}!")
        if live:
            if has_decoy and rng.random() < config.DECOY_DETECTION_PROBABILITY:
                belief.update_on_signal(location, "decoy_revealed")
                return _record("search", location, "decoy_detected", f"You detect a decoy signal at {location}.")
            belief.update_on_signal(location, "positive")
            return _record(
                "search", location, "positive",
                f"Strong Horcrux signal at {location}, but it is protected this turn. Come back next turn.",
            )
        if has_decoy:
            n = state.decoys.pop(location)
            belief.update_on_signal(location, "decoy_revealed")
            return _record("search", location, "auto_cleared", f"Only decoys at {location}; {n} cleared.")
        belief.update_on_signal(location, "negative")
        return _record("search", location, "negative", f"Nothing at {location}.")

    def destroy(location: str) -> str:
        """Try to destroy a Horcrux at a location where you got a positive signal.
        Fails if the location is protected; removes a decoy if it was one.
        Args:
            location: The name of the location to strike.
        """
        err = _precheck("destroy", location, needs_location=True)
        if err:
            return _invalid("destroy", location, err)
        _spend("destroy")
        if location in state.protected:
            belief.update_on_signal(location, "positive")
            return _record("destroy", location, "positive", f"{location} is protected this turn. The strike fails.")
        if state.horcruxes_at(location):
            h = _destroy_one(location)
            return _record("destroy", location, "destroyed", f"You destroyed {h} at {location}!")
        if state.decoys.get(location, 0) > 0:
            state.decoys[location] -= 1
            if state.decoys[location] <= 0:
                del state.decoys[location]
            belief.update_on_signal(location, "decoy_revealed")
            return _record("destroy", location, "decoy_revealed", f"It was a decoy at {location}.")
        belief.update_on_signal(location, "negative")
        return _record("destroy", location, "negative", f"Nothing to destroy at {location}.")

    def dumbledore(location: str) -> str:
        """Dumbledore scans a location and its two ring neighbours for any Horcrux.
        Args:
            location: Centre of the 3-location cluster.
        """
        err = _precheck("dumbledore", location, needs_location=True)
        if err:
            return _invalid("dumbledore", location, err)
        _spend("dumbledore")
        cluster = [location] + ring_neighbours(location)
        found = any(state.horcruxes_at(loc) for loc in cluster)
        if found:
            belief.boost(cluster)
        else:
            for loc in cluster:
                belief.update_on_signal(loc, "negative")
        return _record(
            "dumbledore", location, "cluster_hit" if found else "cluster_miss",
            f"Dumbledore's scan of {', '.join(cluster)}: {'a Horcrux is in this area' if found else 'no Horcrux here'}.",
        )

    def hermione() -> str:
        """Hermione deduces where Voldemort relocated a Horcrux last turn, if he did."""
        err = _precheck("hermione")
        if err:
            return _invalid("hermione", None, err)
        _spend("hermione")
        moves = [r for r in state.relocation_log if r["turn"] == state.turn - 1]
        if not moves:
            return _record("hermione", None, "neutral", "Hermione finds no relocation last turn.")
        dest = moves[-1]["target"]
        belief.update_on_signal(dest, "positive")
        belief.update_on_signal(dest, "positive")
        return _record("hermione", dest, "positive", f"Hermione deduces a Horcrux was moved to {dest}.")

    def ron() -> str:
        """Ron gives you one extra action this turn. Free: it doesn't use an action."""
        err = _precheck("ron")
        if err:
            return _invalid("ron", None, err)
        _spend("ron")
        state.harry_budget += 1
        return _record("ron", None, "neutral", f"Ron's boost: you now have {state.harry_budget} action(s) left this turn.")

    def neville(location: str) -> str:
        """Neville removes all decoys from a location. Free: it doesn't use an action.
        Args:
            location: The location to clear.
        """
        err = _precheck("neville", location, needs_location=True)
        if err:
            return _invalid("neville", location, err)
        _spend("neville")
        n = state.decoys.pop(location, 0)
        if n:
            belief.update_on_signal(location, "decoy_revealed")
            return _record("neville", location, "decoy_revealed", f"Neville cleared {n} decoy(s) at {location}.")
        return _record("neville", location, "neutral", f"Neville finds no decoys at {location}.")

    loc_arg = "\n\nArgs:\n    location: {}"
    tools = [
        _make_tool(search, "Search a location. An unprotected Horcrux there is found and destroyed at once. Uses 1 action." + loc_arg.format("The location to search.") + suffix),
        _make_tool(destroy, "Strike a location where you got a positive signal. Fails if protected; removes a decoy if it was one. Uses 1 action." + loc_arg.format("The location to strike.") + suffix),
        _make_tool(dumbledore, "Dumbledore scans a location and its two ring neighbours and says whether any Horcrux is there. Uses 1 action. Cooldown 3 turns." + loc_arg.format("Centre of the 3-location cluster.") + suffix),
        _make_tool(hermione, "Hermione reveals where Voldemort relocated a Horcrux last turn, if he did. Uses 1 action. Cooldown 1 turn." + suffix),
        _make_tool(ron, "Ron gives you one extra action this turn. Free. Cooldown 3 turns." + suffix),
        _make_tool(neville, "Neville removes all decoys from a location. Free. Cooldown 3 turns." + loc_arg.format("The location to clear.") + suffix),
    ]
    return tools, result_box


def recent_positive_locations(state: GameState, turns: int = 3) -> List[str]:
    """Locations where Harry got a positive (protected) signal recently and hasn't destroyed since."""
    out: List[str] = []
    for s in reversed(state.signals):
        if s.get("actor") != "harry" or s["turn"] < state.turn - turns:
            continue
        if s["signal"] == "positive" and s["location"] not in out:
            out.append(s["location"])
    return out


def select_relevant_harry_tools(state: GameState, belief: BeliefMap, all_tools: list) -> list:
    """Dynamic Tool Injection: attach only the tools Harry can legally call this turn.

    Tools on cooldown, and tools that cost an action once the budget is spent,
    are left out of the request, so their schemas cost no tokens. Every tool
    that is legal stays available, so the game plays by the same rules as
    naive mode, which always attaches the full toolbox.
    """
    def usable(name: str) -> bool:
        if state.harry_cooldowns.get(name, 0) > 0:
            return False
        return name in config.HARRY_FREE_TOOLS or state.harry_budget > 0

    return [t for t in all_tools if usable(t.tool_name)]


# ---------------------------------------------------------------------------
# Voldemort's tools
# ---------------------------------------------------------------------------
VOLDEMORT_TOOL_NAMES = list(config.VOLDEMORT_ACTIONS)


def build_voldemort_tools(
    state: GameState, belief: BeliefMap, verbose: bool, activity_cb=None
) -> Tuple[List[Callable], dict]:
    result_box: dict = {"actions": []}
    suffix = (
        "\n\nUse this ability carefully -- it uses one of your limited actions this "
        "turn and repeated overuse may become predictable to your opponent."
        if verbose
        else ""
    )

    def _record(action: str, location, detail: str, signal: str = "ok") -> str:
        if activity_cb:
            activity_cb({"agent": "voldemort", "kind": "tool", "label": action, "location": location})
        result_box["actions"].append({"action": action, "location": location, "signal": signal})
        result_box["action"] = _summary(result_box["actions"])
        state.log.append({"turn": state.turn, "actor": "voldemort", "action": action, "target": location, "detail": detail})
        return detail

    def _invalid(action: str, location, reason: str) -> str:
        n = state.invalid_this_turn.get("voldemort", 0) + 1
        state.invalid_this_turn["voldemort"] = n
        msg = f"Invalid move: {reason}"
        if n >= config.MAX_INVALID_ACTIONS_PER_TURN:
            state.voldemort_budget = 0
            msg += " Too many invalid moves: the rest of this turn is forfeited."
        return _record(action, location, msg, signal="invalid")

    def _precheck(action: str, *locations) -> Optional[str]:
        if state.voldemort_budget <= 0:
            return "no actions left this turn."
        if action in config.VOLDEMORT_TOOL_COOLDOWNS:
            used = state.voldemort_tool_usage.get(action, 0)
            if used >= config.VOLDEMORT_TOOL_USAGE_LIMIT:
                return f"{action} is exhausted ({used}/{config.VOLDEMORT_TOOL_USAGE_LIMIT} uses)."
            left = state.voldemort_cooldowns.get(action, 0)
            if left > 0:
                return f"{action} is on cooldown for {left} more turn(s)."
        for loc in locations:
            if loc not in config.LOCATIONS:
                return f"'{loc}' is not a real location."
        if len(locations) == 2 and locations[0] == locations[1]:
            return f"{action} needs two different locations."
        return None

    def _spend(action: str) -> None:
        state.voldemort_budget -= 1
        if action in config.VOLDEMORT_TOOL_COOLDOWNS:
            state.voldemort_cooldowns[action] = config.VOLDEMORT_TOOL_COOLDOWNS[action]
            state.voldemort_tool_usage[action] = state.voldemort_tool_usage.get(action, 0) + 1

    def relocate(source_location: str, target_location: str) -> str:
        """Move a Horcrux from one location to another.
        Args:
            source_location: Where the Horcrux is now.
            target_location: Where to move it.
        """
        err = _precheck("relocate", source_location, target_location)
        if not err and state.total_relocations >= config.MAX_TOTAL_RELOCATIONS:
            err = f"all {config.MAX_TOTAL_RELOCATIONS} relocations are used up."
        movable = [h for h in state.horcruxes_at(source_location) if h not in state.relocated] if not err else []
        if not err and not movable:
            err = f"no Horcrux at {source_location} that hasn't already been moved."
        if not err and state.live_count(target_location) >= config.MAX_HORCRUXES_PER_LOCATION:
            err = f"{target_location} already holds {config.MAX_HORCRUXES_PER_LOCATION} Horcruxes."
        if err:
            return _invalid("relocate", target_location, err)
        _spend("relocate")
        h = movable[0]
        state.horcrux_locations[h] = target_location
        state.relocated.append(h)
        state.total_relocations += 1
        state.relocation_log.append({"turn": state.turn, "horcrux": h, "source": source_location, "target": target_location})
        return _record("relocate", target_location, f"You moved {h} from {source_location} to {target_location}.")

    def protect(location: str) -> str:
        """Shield a location so Harry can't destroy a Horcrux there during his next turn.
        Args:
            location: The location to protect.
        """
        err = _precheck("protect", location)
        if not err and state.total_protects >= config.MAX_PROTECTS:
            err = f"all {config.MAX_PROTECTS} protections for this game are used."
        if err:
            return _invalid("protect", location, err)
        _spend("protect")
        state.total_protects += 1
        if location not in state.protected:
            state.protected.append(location)
        return _record("protect", location, f"{location} is protected for Harry's next turn.")

    def deploy_decoy(location: str) -> str:
        """Place a decoy at a location to mislead Harry's searches.
        Args:
            location: The location for the decoy.
        """
        err = _precheck("deploy_decoy", location)
        if not err and state.active_decoys() >= config.MAX_ACTIVE_DECOYS:
            err = f"{config.MAX_ACTIVE_DECOYS} decoys are already on the board."
        if not err and state.total_decoys_deployed >= config.MAX_TOTAL_DECOYS:
            err = f"all {config.MAX_TOTAL_DECOYS} decoys for this game are used."
        if err:
            return _invalid("deploy_decoy", location, err)
        _spend("deploy_decoy")
        state.decoys[location] = state.decoys.get(location, 0) + 1
        state.total_decoys_deployed += 1
        return _record("deploy_decoy", location, f"A decoy now glows at {location}.")

    def snape() -> str:
        """Snape reveals Harry's most likely next target(s)."""
        err = _precheck("snape")
        if err:
            return _invalid("snape", None, err)
        _spend("snape")
        top = belief.top_targets(1)[0][1]
        targets = sorted(loc for loc, p in belief.beliefs.items() if p == top)
        return _record("snape", targets[0], f"Snape reports Harry's top target(s): {', '.join(targets)} (p={top:.2f}).")

    def bellatrix(location: str) -> str:
        """Bellatrix curses a location: Harry's next search there returns a false negative.
        Args:
            location: The location to curse.
        """
        err = _precheck("bellatrix", location)
        if not err and len(state.curses) >= config.MAX_ACTIVE_CURSES:
            err = f"{config.MAX_ACTIVE_CURSES} curses are already active."
        if err:
            return _invalid("bellatrix", location, err)
        _spend("bellatrix")
        state.curses[location] = state.turn + config.CURSE_DURATION_TURNS
        return _record("bellatrix", location, f"Bellatrix curses {location} until turn {state.curses[location]}.")

    def draco(location1: str, location2: str) -> str:
        """Draco places decoys at two locations in one action.
        Args:
            location1: First decoy location.
            location2: Second decoy location.
        """
        err = _precheck("draco", location1, location2)
        if not err and (state.decoys.get(location1) or state.decoys.get(location2)):
            err = "Draco can't place a decoy where one already is."
        if not err and state.active_decoys() + 2 > config.MAX_ACTIVE_DECOYS:
            err = f"two more decoys would exceed the {config.MAX_ACTIVE_DECOYS} active-decoy cap."
        if not err and state.total_decoys_deployed + 2 > config.MAX_TOTAL_DECOYS:
            err = f"two more decoys would exceed the {config.MAX_TOTAL_DECOYS} per-game cap."
        if err:
            return _invalid("draco", location1, err)
        _spend("draco")
        for loc in (location1, location2):
            state.decoys[loc] = state.decoys.get(loc, 0) + 1
        state.total_decoys_deployed += 2
        return _record("draco", f"{location1} & {location2}", f"Draco plants decoys at {location1} and {location2}.")

    def lucius(location1: str, location2: str) -> str:
        """Lucius protects two Horcrux locations in one action.
        Args:
            location1: First location (must hold a Horcrux).
            location2: Second location (must hold a Horcrux).
        """
        err = _precheck("lucius", location1, location2)
        if not err:
            empty = [l for l in (location1, location2) if not state.horcruxes_at(l)]
            if empty:
                err = f"Lucius can only protect locations holding a Horcrux ({', '.join(empty)} doesn't)."
        if err:
            return _invalid("lucius", location1, err)
        _spend("lucius")
        for loc in (location1, location2):
            if loc not in state.protected:
                state.protected.append(loc)
        return _record("lucius", f"{location1} & {location2}", f"Lucius protects {location1} and {location2}.")

    one = "\n\nArgs:\n    location: {}"
    two = "\n\nArgs:\n    location1: {}\n    location2: {}"
    tools = [
        _make_tool(relocate, f"Move a Horcrux to another location. Each Horcrux moves at most once; {config.MAX_TOTAL_RELOCATIONS} moves per game; max {config.MAX_HORCRUXES_PER_LOCATION} Horcruxes per location.\n\nArgs:\n    source_location: Where the Horcrux is now.\n    target_location: Where to move it." + suffix),
        _make_tool(protect, f"Shield a location so Harry can't destroy a Horcrux there during his next turn. {config.MAX_PROTECTS} per game." + one.format("The location to protect.") + suffix),
        _make_tool(deploy_decoy, f"Place a decoy to fake a Horcrux signal. Max {config.MAX_ACTIVE_DECOYS} active, {config.MAX_TOTAL_DECOYS} per game." + one.format("The location for the decoy.") + suffix),
        _make_tool(snape, "Snape reveals Harry's most likely next target. Cooldown 4, 2 uses per game." + suffix),
        _make_tool(bellatrix, f"Curse a location for {config.CURSE_DURATION_TURNS} turns: Harry's next search there returns a false negative. Max {config.MAX_ACTIVE_CURSES} active. Cooldown 3, 2 uses per game." + one.format("The location to curse.") + suffix),
        _make_tool(draco, "Place decoys at two locations in one action. Cooldown 3, 2 uses per game." + two.format("First decoy location.", "Second decoy location.") + suffix),
        _make_tool(lucius, "Protect two Horcrux locations in one action. Cooldown 4, 2 uses per game." + two.format("First location (must hold a Horcrux).", "Second location (must hold a Horcrux).") + suffix),
    ]
    return tools, result_box
