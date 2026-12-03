"""Central configuration for the Horcrux Hunt: Token Wars game.

Every value here is either a real AWS resource identifier (model IDs, table
names, region) or a real published Bedrock on-demand price. Nothing about the
token counts or costs shown in the app is hardcoded -- those come back from
live Bedrock `usage` blocks on every call. This file only fixes *inputs*
(which models/tables/game constants to use), not outputs.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# AWS / Bedrock
# ---------------------------------------------------------------------------

AWS_REGION = os.environ.get("AWS_REGION", "us-west-2")

# Cross-region inference profile IDs -- confirmed available via
# `aws bedrock list-inference-profiles` in us-west-2 at build time.
MODEL_SONNET = os.environ.get("HORCRUX_MODEL_SONNET", "us.anthropic.claude-sonnet-4-5-20250929-v1:0")
MODEL_HAIKU = os.environ.get("HORCRUX_MODEL_HAIKU", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
MODEL_NOVA_LITE = os.environ.get("HORCRUX_MODEL_NOVA_LITE", "us.amazon.nova-lite-v1:0")
MODEL_NOVA_MICRO = os.environ.get("HORCRUX_MODEL_NOVA_MICRO", "us.amazon.nova-micro-v1:0")

# Published Bedrock on-demand pricing, USD per 1,000 tokens.
# Source: aws.amazon.com/bedrock/pricing (checked 2026-08). Verify before
# relying on these for a real budget -- prices change and vary by region.
PRICING_PER_1K = {
    MODEL_SONNET: {"input": 0.003, "output": 0.015},
    MODEL_HAIKU: {"input": 0.001, "output": 0.005},  # Claude Haiku 4.5
    MODEL_NOVA_LITE: {"input": 0.00006, "output": 0.00024},
    MODEL_NOVA_MICRO: {"input": 0.000035, "output": 0.00014},
}
# Bedrock prompt caching: cached-read tokens are billed at ~10% of the
# input rate; cache-write tokens are billed at the normal input rate.
CACHE_READ_DISCOUNT = 0.10

# Not every model on Bedrock supports prompt caching (e.g. the older Claude
# 3 Haiku snapshot used here does not, and asking for it throws
# AccessDeniedException). Only request it for models that actually accept
# the cachePoint field.
CACHE_CAPABLE_MODELS = {MODEL_SONNET}

# ---------------------------------------------------------------------------
# DynamoDB
# ---------------------------------------------------------------------------

TABLE_PREFIX = os.environ.get("HORCRUX_TABLE_PREFIX", "horcrux")
TABLE_GAME_STATE = f"{TABLE_PREFIX}_game_state"
TABLE_TOKEN_METRICS = f"{TABLE_PREFIX}_token_metrics"
TABLE_RUNS = f"{TABLE_PREFIX}_runs"

# ---------------------------------------------------------------------------
# Lambda
# ---------------------------------------------------------------------------

LAMBDA_FUNCTION_NAME = os.environ.get("HORCRUX_LAMBDA_NAME", "horcrux-turn-runner")

# ---------------------------------------------------------------------------
# Game world
# ---------------------------------------------------------------------------

LOCATIONS = [
    "Hogwarts",
    "Diagon Alley",
    "Azkaban",
    "Gringotts",
    "Forbidden Forest",
    "Little Hangleton",
    "Godric's Hollow",
    "Malfoy Manor",
    "Ministry of Magic",
    "Room of Requirement",
    "Shell Cottage",
    "Grimmauld Place",
    "Hogsmeade",
    "Forest of Dean",
    "Chamber of Secrets",
]

HORCRUX_NAMES = [
    "Tom Riddle's Diary",
    "Marvolo Gaunt's Ring",
    "Slytherin's Locket",
    "Hufflepuff's Cup",
    "Ravenclaw's Diadem",
    "Nagini",
    "Harry's Scar Fragment",
]

HARRY_ACTIONS = ["search", "destroy", "dumbledore", "hermione", "ron", "neville"]
VOLDEMORT_ACTIONS = ["relocate", "protect", "deploy_decoy", "snape", "bellatrix", "draco", "lucius"]

DEFAULT_MAX_TURNS = 8
# Range of the "Max turns" slider.
MIN_TURNS = 7        # one turn per Horcrux at the very least
MAX_TURNS_LIMIT = 40


def required_kills(max_turns: int, total: int = len(HORCRUX_NAMES)) -> int:
    """Horcruxes Harry must destroy to win: all of them, whatever the turn count."""
    return total

# ---------------------------------------------------------------------------
# Game rules (ported from the harryvoldemort_demo_aieng_fin GameConfig)
# ---------------------------------------------------------------------------
MAX_HORCRUXES_PER_LOCATION = 2
HARRY_ACTION_BUDGET = 2                 # actions per turn
VOLDEMORT_ACTION_BUDGET_EVEN = 2        # actions on even-numbered turns
VOLDEMORT_ACTION_BUDGET_ODD = 1         # actions on odd-numbered turns
MAX_ACTIVE_DECOYS = 2
MAX_TOTAL_DECOYS = 8
MAX_ACTIVE_CURSES = 2
CURSE_DURATION_TURNS = 3
MAX_TOTAL_RELOCATIONS = 4
MAX_PROTECTS = 3                        # per game; without a cap Voldemort can shield a found Horcrux forever
DECOY_DETECTION_PROBABILITY = 0.4
VOLDEMORT_TOOL_USAGE_LIMIT = 2          # per game, for snape/bellatrix/draco/lucius
MAX_INVALID_ACTIONS_PER_TURN = 2        # after this many invalid calls the rest of the turn is forfeited

# Turns a tool stays unavailable after use (decremented at the start of every turn).
HARRY_TOOL_COOLDOWNS = {"dumbledore": 3, "hermione": 1, "ron": 3, "neville": 3}
VOLDEMORT_TOOL_COOLDOWNS = {"snape": 4, "bellatrix": 3, "draco": 3, "lucius": 4}
HARRY_FREE_TOOLS = {"ron", "neville"}   # don't consume the action budget

# ---------------------------------------------------------------------------
# Optimization pattern flags -- map 1:1 to the blog's "optimization ladder"
# and the slide deck's numbered patterns.
# ---------------------------------------------------------------------------


@dataclass
class PatternFlags:
    """Which cost-optimization patterns are switched on for a game run."""

    tiered_routing: bool = False          # Pattern 1 / blog Fix 3
    constraint_pruning: bool = False      # blog Fix 1
    selective_context: bool = False       # Pattern 2
    belief_map: bool = False              # blog Fix 2 (+ Pattern 3 scratchpad)
    heuristic_voldemort: bool = False     # blog Fix 3: rule-based Voldemort; off = LLM Voldemort
    token_aware_prompt: bool = False      # Pattern 4
    prompt_caching: bool = False          # Pattern 5
    guardrails: bool = False              # Pattern 6
    semantic_compression: bool = False    # Advanced pattern
    dynamic_tool_injection: bool = False  # Advanced pattern

    def label(self) -> str:
        if not any(self.as_dict().values()):
            return "Naive (no optimizations)"
        on = [k for k, v in self.as_dict().items() if v]
        return ", ".join(on)

    def as_dict(self) -> dict:
        return {
            "tiered_routing": self.tiered_routing,
            "constraint_pruning": self.constraint_pruning,
            "selective_context": self.selective_context,
            "belief_map": self.belief_map,
            "heuristic_voldemort": self.heuristic_voldemort,
            "token_aware_prompt": self.token_aware_prompt,
            "prompt_caching": self.prompt_caching,
            "guardrails": self.guardrails,
            "semantic_compression": self.semantic_compression,
            "dynamic_tool_injection": self.dynamic_tool_injection,
        }

    @classmethod
    def naive(cls) -> "PatternFlags":
        return cls()

    @classmethod
    def all_on(cls) -> "PatternFlags":
        return cls(**{k: True for k in cls().as_dict()})


PATTERN_DESCRIPTIONS = {
    "tiered_routing": "Tiered Model Routing -- route intent/formatting to Nova Lite, "
    "keep Sonnet only for genuinely strategic turns.",
    "constraint_pruning": "Constraint Pruning -- compute the legal actions in code (free) "
    "and hand them to the LLM, instead of making it reason out the rules.",
    "selective_context": "Selective Context Passing -- send a sliding window of recent "
    "turns instead of the full conversation history.",
    "belief_map": "Bayesian Belief Map + Shared Scratchpad -- state and probabilities "
    "live in DynamoDB, not replayed as narrative text.",
    "heuristic_voldemort": "Heuristic Decision Trees -- Voldemort plays by if/then rules "
    "(zero LLM cost) whenever a rule applies; unticked, Voldemort is always an LLM.",
    "token_aware_prompt": "Token-Aware Prompting -- compact structured system prompts "
    "instead of prose paragraphs.",
    "prompt_caching": "Bedrock Prompt Caching -- cache the static system-prompt prefix "
    "so repeat turns re-read it at a 90% discount.",
    "guardrails": "Kill Switches & Guardrails -- per-call token caps and a session "
    "cost ceiling so a runaway game can't blow the budget.",
    "semantic_compression": "Semantic Compression -- progressively summarize older "
    "turns instead of keeping them verbatim.",
    "dynamic_tool_injection": "Dynamic Tool Injection -- only attach the tools that are "
    "legal this turn (off cooldown, budget left) instead of the full toolbox.",
}
