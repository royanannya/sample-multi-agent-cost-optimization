"""Strands `@tool` functions.

Harry and Voldemort don't just emit text -- they act by calling real Python
functions that mutate the actual `GameState`. This is what makes the game
"real": the LLM's tool-call decision genuinely changes what happens next,
and the tool-call token overhead you see in the metrics is genuine tool-use
overhead from Bedrock, not something we typed in ourselves.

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

from typing import Callable, List, Optional, Tuple

from strands import tool as _tool

from .belief import BeliefMap
from .game_state import GameState
from . import config


def _make_tool(func: Callable, doc: str):
    func.__doc__ = doc
    return _tool(func)


VERBOSE_SUFFIX = (
    "\n\nThis action costs one turn. Consider the full game history before "
    "choosing this over the other available action types, and note that "
    "repeated use of the same location may trigger a cooldown period during "
    "which this location cannot be used again for several turns."
)


# ---------------------------------------------------------------------------
# Harry's tools
# ---------------------------------------------------------------------------


def build_harry_tools(state: GameState, belief: BeliefMap, verbose: bool) -> Tuple[List[Callable], dict]:
    result_box: dict = {}
    suffix = VERBOSE_SUFFIX if verbose else ""

    def _record(action: str, location, signal: str, detail: str) -> str:
        result_box["action"] = {"action": action, "location": location, "signal": signal}
        state.signals.append({"turn": state.turn, "location": location, "signal": signal, "actor": "harry"})
        state.log.append({"turn": state.turn, "actor": "harry", "action": action, "location": location, "detail": detail})
        return detail

    def _check_valid(location: str) -> Optional[str]:
        if location not in config.LOCATIONS:
            return f"Invalid move: '{location}' is not a real location. No turn effect."
        if state.cooldowns.get(location, 0) > 0:
            return f"Invalid move: {location} is on cooldown for {state.cooldowns[location]} more turn(s). Wasted turn, no signal gained."
        if state.usage_count.get(location, 0) >= config.MAX_USES_PER_LOCATION:
            return f"Invalid move: {location} is exhausted (used {config.MAX_USES_PER_LOCATION}+ times). Wasted turn."
        return None

    def search(location: str) -> str:
        """Search a location for signs of a Horcrux.

        Args:
            location: The name of the location to search.
        """
        invalid = _check_valid(location)
        if invalid:
            return _record("search", location, "invalid", invalid)
        state.usage_count[location] = state.usage_count.get(location, 0) + 1
        state.cooldowns[location] = config.COOLDOWN_TURNS_AFTER_ACTION
        found = state.horcruxes_at(location)
        if state.decoys.get(location) and not found:
            belief.update_on_signal(location, "positive")
            return _record("search", location, "positive", f"You sense a strong (possibly false) signal at {location}.")
        signal = "positive" if found else "negative"
        belief.update_on_signal(location, signal)
        detail = (
            f"Signal detected at {location}! Something Horcrux-like is here."
            if found
            else f"Nothing at {location}. This location feels clear."
        )
        return _record("search", location, signal, detail)

    def attack(location: str) -> str:
        """Attack a location you believe holds a Horcrux, attempting to destroy it.

        Args:
            location: The name of the location to attack.
        """
        invalid = _check_valid(location)
        if invalid:
            return _record("attack", location, "invalid", invalid)
        state.usage_count[location] = state.usage_count.get(location, 0) + 1
        state.cooldowns[location] = config.COOLDOWN_TURNS_AFTER_ACTION
        found = state.horcruxes_at(location)
        if found:
            for h in found:
                state.destroyed[h] = True
            belief.update_on_signal(location, "destroyed")
            return _record("attack", location, "destroyed", f"You destroyed {', '.join(found)} at {location}!")
        if state.decoys.get(location):
            state.decoys[location] = False
            belief.update_on_signal(location, "decoy_revealed")
            return _record("attack", location, "decoy_revealed", f"It was a decoy at {location}. Wasted turn.")
        belief.update_on_signal(location, "negative")
        return _record("attack", location, "negative", f"Nothing to destroy at {location}.")

    def use_ally(location: str) -> str:
        """Spend one ally charge for a stronger, more reliable clue about a location.

        Args:
            location: The location to get an ally's help investigating.
        """
        if state.ally_charges <= 0:
            return _record("use_ally", location, "no_charge", "No ally charges remaining.")
        invalid = _check_valid(location)
        if invalid:
            return _record("use_ally", location, "invalid", invalid)
        state.ally_charges -= 1
        found = state.horcruxes_at(location)
        signal = "positive" if found else "negative"
        belief.update_on_signal(location, signal)
        belief.update_on_signal(location, signal)  # allies are more reliable -> double update
        detail = f"Your ally confirms: {'likely here' if found else 'not here'} at {location}."
        return _record("use_ally", location, signal, detail)

    def investigate(location: str) -> str:
        """Investigate a location more deeply than a normal search.

        Args:
            location: The location to investigate.
        """
        found = state.horcruxes_at(location)
        signal = "positive" if found else "negative"
        belief.update_on_signal(location, signal)
        return _record("investigate", location, signal, f"You investigate {location} carefully.")

    def fortify(location: str) -> str:
        """Fortify a location you control, providing no direct benefit but signaling control.

        Args:
            location: The location to fortify.
        """
        return _record("fortify", location, "neutral", f"You fortify {location}.")

    def retreat() -> str:
        """Retreat and pass this turn safely, taking no risk."""
        return _record("retreat", None, "neutral", "You retreat and pass the turn.")

    tools = [
        _make_tool(search, "Search a location for signs of a Horcrux.\n\nArgs:\n    location: The name of the location to search." + suffix),
        _make_tool(attack, "Attack a location you believe holds a Horcrux, attempting to destroy it.\n\nArgs:\n    location: The name of the location to attack." + suffix),
        _make_tool(use_ally, "Spend one ally charge for a stronger, more reliable clue about a location.\n\nArgs:\n    location: The location to get an ally's help investigating." + suffix),
        _make_tool(investigate, "Investigate a location more deeply than a normal search.\n\nArgs:\n    location: The location to investigate." + suffix),
        _make_tool(fortify, "Fortify a location you control, providing no direct benefit but signaling control.\n\nArgs:\n    location: The location to fortify." + suffix),
        _make_tool(retreat, "Retreat and pass this turn safely, taking no risk." + suffix),
    ]
    return tools, result_box


HARRY_TOOL_NAMES = ["search", "attack", "use_ally", "investigate", "fortify", "retreat"]


def select_relevant_harry_tools(state: GameState, belief: BeliefMap, all_tools: list) -> list:
    """Dynamic Tool Injection: pick a small relevant subset instead of all six.

    Free heuristic classification (no LLM call): if belief is concentrated
    (low entropy) on a location with an undestroyed Horcrux, intent is
    "attack"; if ally charges remain and belief is spread out, intent is
    "investigate"; otherwise plain "search"/"retreat".
    """
    top_loc, top_p = belief.top_targets(1)[0] if belief.beliefs else (None, 0.0)
    by_name = dict(zip(HARRY_TOOL_NAMES, all_tools))

    if top_loc and top_p > 0.45 and state.horcruxes_at(top_loc):
        names = ["attack", "search"]
    elif belief.entropy() > 3.0 and state.ally_charges > 0:
        names = ["use_ally", "search", "investigate"]
    else:
        names = ["search", "retreat"]
    return [by_name[n] for n in names if n in by_name]


# ---------------------------------------------------------------------------
# Voldemort's tools
# ---------------------------------------------------------------------------

VOLDEMORT_TOOL_NAMES = ["relocate", "plant_decoy", "corrupt_belief", "reinforce", "wait"]


def build_voldemort_tools(state: GameState, belief: BeliefMap, verbose: bool) -> Tuple[List[Callable], dict]:
    result_box: dict = {}
    suffix = (
        "\n\nUse this ability sparingly -- it draws on your limited dark power "
        "reserves and repeated overuse across the game may become predictable "
        "to your opponent."
        if verbose
        else ""
    )

    def _record(action: str, target, detail: str) -> str:
        result_box["action"] = {"action": action, "target": target}
        state.log.append({"turn": state.turn, "actor": "voldemort", "action": action, "target": target, "detail": detail})
        return detail

    def relocate(horcrux: str, new_location: str) -> str:
        """Relocate a Horcrux to a different location.

        Args:
            horcrux: The name of the Horcrux to move.
            new_location: The location to move it to.
        """
        if horcrux in state.horcrux_locations and not state.destroyed.get(horcrux):
            state.horcrux_locations[horcrux] = new_location
            return _record("relocate", horcrux, f"You relocate {horcrux} to {new_location}.")
        return _record("relocate", horcrux, "That Horcrux is already destroyed or unknown.")

    def plant_decoy(location: str) -> str:
        """Plant a decoy at a location to mislead Harry's searches there.

        Args:
            location: The location to plant the decoy at.
        """
        state.decoys[location] = True
        return _record("plant_decoy", location, f"You plant a decoy signal at {location}.")

    def corrupt_belief(location: str) -> str:
        """Directly corrupt Harry's confidence about a location, weakening his belief there.

        Args:
            location: The location whose signal you want to corrupt.
        """
        belief.update_on_signal(location, "negative")
        return _record("corrupt_belief", location, f"You corrupt the signal at {location}, sowing doubt.")

    def reinforce(location: str) -> str:
        """Reinforce a location's defenses, making it costlier for Harry to act there.

        Args:
            location: The location to reinforce.
        """
        state.cooldowns[location] = state.cooldowns.get(location, 0) + config.COOLDOWN_TURNS_AFTER_ACTION
        return _record("reinforce", location, f"You reinforce {location}.")

    def wait() -> str:
        """Do nothing this turn, conserving resources."""
        return _record("wait", None, "You wait and watch.")

    tools = [
        _make_tool(relocate, "Relocate a Horcrux to a different location.\n\nArgs:\n    horcrux: The name of the Horcrux to move.\n    new_location: The location to move it to." + suffix),
        _make_tool(plant_decoy, "Plant a decoy at a location to mislead Harry's searches there.\n\nArgs:\n    location: The location to plant the decoy at." + suffix),
        _make_tool(corrupt_belief, "Directly corrupt Harry's confidence about a location.\n\nArgs:\n    location: The location whose signal you want to corrupt." + suffix),
        _make_tool(reinforce, "Reinforce a location's defenses, making it costlier for Harry to act there.\n\nArgs:\n    location: The location to reinforce." + suffix),
        _make_tool(wait, "Do nothing this turn, conserving resources." + suffix),
    ]
    return tools, result_box
