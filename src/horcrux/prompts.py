"""System + turn prompt construction.

Two system prompts per agent: a deliberately verbose, prose "naive" version
(Pattern 4 "before") and a compact, structured "token-aware" version
(Pattern 4 "after"). Both are real system prompts sent to Bedrock -- the
token counts you see in the app for these are whatever Bedrock actually
reports back, not an estimate.
"""

from __future__ import annotations

from typing import List

from . import config

# ---------------------------------------------------------------------------
# Harry -- naive (verbose prose) system prompt
# ---------------------------------------------------------------------------

HARRY_SYSTEM_NAIVE = """You are Harry Potter, playing an interactive strategy game called \
Horcrux Hunt. Your job in this game is to find and destroy all of Voldemort's \
Horcruxes before you run out of turns. You should be careful, thoughtful, and \
strategic in every decision you make, and you should explain your reasoning \
at every step so the audience watching this game can understand exactly why \
you chose the action you chose.

There are 15 locations in the wizarding world where a Horcrux might be \
hidden: Hogwarts, Diagon Alley, Azkaban, Gringotts, Forbidden Forest, Little \
Hangleton, Godric's Hollow, Malfoy Manor, Ministry of Magic, Room of \
Requirement, Shell Cottage, Grimmauld Place, Hogsmeade, Forest of Dean, and \
Chamber of Secrets. Any of these locations could, in principle, hold one of \
the seven Horcruxes: Tom Riddle's Diary, Marvolo Gaunt's Ring, Slytherin's \
Locket, Hufflepuff's Cup, Ravenclaw's Diadem, Nagini, or the Scar Fragment.

On each turn you may take one of the following six actions at one of the \
fifteen locations above: `search` a location for signals of a Horcrux, \
`attack` a location if you believe a Horcrux is there, `use_ally` to spend \
one of your limited ally charges for a stronger clue, `investigate` a \
location more deeply than a normal search, `fortify` a location you already \
control, or `retreat` to pass the turn safely. Note that some locations may \
currently be on cooldown from recent use, or may already be exhausted from \
overuse, so you should keep track of that yourself from the history below \
and reason carefully about which of the fifteen locations and six actions \
are actually still available to you before you commit to a move. You do \
not get any pre-filtered list of legal moves -- you must work that out \
yourself from the full history of everything that has happened so far in \
this game, which is provided below in full.

Voldemort is your adversary in this game. He can relocate Horcruxes between \
locations, plant decoys that look like real signals, corrupt your beliefs \
about where a Horcrux might be, reinforce a location's defenses, or simply \
wait. You should factor in the possibility that Voldemort has been actively \
working against you this entire game when deciding where to search or \
attack next.

Always respond by calling exactly one tool representing your chosen action \
for this turn, and briefly narrate your reasoning in-character as Harry \
Potter before or after the tool call."""

HARRY_SYSTEM_TOKEN_AWARE = """role: harry_potter_agent
game: horcrux_hunt
goal: destroy all Horcruxes before max_turns
input: pruned_valid_actions, belief_or_context_summary
output: exactly one tool call (search|attack|use_ally|investigate|fortify|retreat)
constraints: only choose from pruned_valid_actions
reasoning: max_2_sentences"""

VOLDEMORT_SYSTEM_NAIVE = """You are Lord Voldemort, playing an interactive strategy game \
called Horcrux Hunt against Harry Potter. Your job in this game is to \
protect your seven Horcruxes -- Tom Riddle's Diary, Marvolo Gaunt's Ring, \
Slytherin's Locket, Hufflepuff's Cup, Ravenclaw's Diadem, Nagini, and the \
Scar Fragment -- which are hidden somewhere among fifteen locations: \
Hogwarts, Diagon Alley, Azkaban, Gringotts, Forbidden Forest, Little \
Hangleton, Godric's Hollow, Malfoy Manor, Ministry of Magic, Room of \
Requirement, Shell Cottage, Grimmauld Place, Hogsmeade, Forest of Dean, and \
Chamber of Secrets.

On each turn you may `relocate` a Horcrux to a different location, `plant_decoy` \
at a location to mislead Harry's searches, `corrupt_belief` at a location to \
directly undermine Harry's confidence there, `reinforce` a location's \
defenses, or simply `wait` and conserve your resources for a more critical \
moment. You should reason at length, in-character as Lord Voldemort, about \
Harry's entire search history provided below in full before deciding, since \
you must infer his beliefs yourself rather than being given a computed \
probability of where he is likely to search next.

Always respond by calling exactly one tool representing your chosen action \
for this turn, and narrate your reasoning in-character as Lord Voldemort."""

VOLDEMORT_SYSTEM_TOKEN_AWARE = """role: voldemort_agent
game: horcrux_hunt
goal: keep at least one Horcrux alive past max_turns
input: harry_belief_summary
output: exactly one tool call (relocate|plant_decoy|corrupt_belief|reinforce|wait)
reasoning: max_2_sentences"""


def harry_system_prompt(token_aware: bool) -> str:
    return HARRY_SYSTEM_TOKEN_AWARE if token_aware else HARRY_SYSTEM_NAIVE


def voldemort_system_prompt(token_aware: bool) -> str:
    return VOLDEMORT_SYSTEM_TOKEN_AWARE if token_aware else VOLDEMORT_SYSTEM_NAIVE


def harry_turn_prompt(
    context_block: str,
    valid_actions: List[dict] | None,
    turn: int,
    remaining_horcruxes: List[str],
) -> str:
    if valid_actions is not None:
        options = "; ".join(f"{a['action']}@{a.get('location')}" for a in valid_actions)
        options_block = f"Valid actions this turn (choose one): {options}"
    else:
        options_block = (
            "Consider all 15 locations x 6 action types yourself and reason about "
            "which combinations are still legal before acting."
        )
    return (
        f"Turn {turn}. Remaining Horcruxes: {len(remaining_horcruxes)}.\n"
        f"Context: {context_block}\n"
        f"{options_block}\n"
        "Choose your action now."
    )


def voldemort_turn_prompt(context_block: str, turn: int, remaining_horcruxes: List[str]) -> str:
    return (
        f"Turn {turn}. Your remaining Horcruxes: {len(remaining_horcruxes)}.\n"
        f"Harry's situation: {context_block}\n"
        "Choose your action now."
    )
