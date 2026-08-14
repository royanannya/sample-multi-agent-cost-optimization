"""Bayesian belief map -- blog Fix 2: "Replace Tokens with Math".

Instead of asking the LLM to re-read 50 turns of narrative signals to guess
"where is the Horcrux probably located?", we maintain real probabilities in
code and hand the model a 1-line summary. This is a genuine (if simplified)
Bayesian update, not a lookup table -- the numbers change based on real
search/attack signals recorded during the game.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from . import config

POSITIVE_MULTIPLIER = 3.0
NEGATIVE_MULTIPLIER = 0.1
DECOY_MULTIPLIER = 0.4


class BeliefMap:
    def __init__(self, beliefs: Dict[str, float]):
        self.beliefs = dict(beliefs)

    @classmethod
    def uniform(cls, locations: List[str]) -> "BeliefMap":
        n = len(locations)
        return cls({loc: 1.0 / n for loc in locations})

    def update_on_signal(self, location: str, signal: str) -> None:
        if location not in self.beliefs:
            return
        if signal == "positive":
            self.beliefs[location] *= POSITIVE_MULTIPLIER
        elif signal == "negative":
            self.beliefs[location] *= NEGATIVE_MULTIPLIER
        elif signal == "destroyed":
            self.beliefs[location] = 0.0
        elif signal == "decoy_revealed":
            self.beliefs[location] *= DECOY_MULTIPLIER
        self._normalize()

    def _normalize(self) -> None:
        total = sum(self.beliefs.values())
        if total <= 0:
            n = len(self.beliefs)
            self.beliefs = {loc: 1.0 / n for loc in self.beliefs}
            return
        self.beliefs = {loc: v / total for loc, v in self.beliefs.items()}

    def top_targets(self, n: int = 3) -> List[Tuple[str, float]]:
        return sorted(self.beliefs.items(), key=lambda x: -x[1])[:n]

    def entropy(self) -> float:
        """Shannon entropy of the belief distribution -- used by the
        heuristic decision tree to decide if Voldemort's move is 'obvious'
        (low entropy => Harry is confident) or genuinely uncertain."""
        import math

        h = 0.0
        for p in self.beliefs.values():
            if p > 0:
                h -= p * math.log2(p)
        return h

    def to_prompt_summary(self, n: int = 3) -> str:
        """~15-20 tokens instead of thousands of tokens of narrative history."""
        top = self.top_targets(n)
        parts = [f"{loc} (p={p:.2f})" for loc, p in top if p > 0]
        return "top_targets: " + ", ".join(parts) if parts else "top_targets: none confident"

    def as_dict(self) -> Dict[str, float]:
        return dict(self.beliefs)
