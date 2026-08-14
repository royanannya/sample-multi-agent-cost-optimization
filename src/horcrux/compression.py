"""Advanced pattern -- Semantic Compression / Selective Context Passing.

Two related, independently-useful helpers:

* `sliding_window`      -- Pattern 2 (Selective Context Passing): keep only
  the last k turns verbatim instead of the full history.
* `progressive_summary` -- Advanced pattern (Semantic Compression): turns
  older than the window are collapsed into a short, deterministic summary
  string instead of being dropped or kept verbatim. This is template-based
  (not an extra LLM call) so it stays free, matching the "compressed vs
  verbatim" split shown on the slide.
"""

from __future__ import annotations

from typing import Dict, List

WINDOW_SIZE = 4


def sliding_window(history: List[Dict[str, str]], k: int = WINDOW_SIZE) -> List[Dict[str, str]]:
    if k <= 0:
        return []
    return history[-k:]


def progressive_summary(history: List[Dict[str, str]], k: int = WINDOW_SIZE) -> str:
    """Compress everything older than the last k entries into one line per
    signal type, roughly a 10:1 reduction vs. keeping every turn verbatim."""
    if len(history) <= k:
        return ""
    older = history[: len(history) - k]
    counts: Dict[str, int] = {}
    last_locations: Dict[str, str] = {}
    for entry in older:
        signal = entry.get("signal", "unknown")
        counts[signal] = counts.get(signal, 0) + 1
        loc = entry.get("location")
        if loc:
            last_locations[signal] = loc
    parts = []
    for signal, count in counts.items():
        loc = last_locations.get(signal, "various")
        parts.append(f"{signal}x{count}(last:{loc})")
    return "history_summary[" + ", ".join(parts) + "]"


def build_context_block(history: List[Dict[str, str]], use_compression: bool, use_window: bool) -> str:
    if use_compression:
        summary = progressive_summary(history)
        recent = sliding_window(history, WINDOW_SIZE)
        recent_str = "; ".join(f"{e.get('signal')}@{e.get('location')}" for e in recent)
        return f"{summary} recent: {recent_str}".strip()
    if use_window:
        recent = sliding_window(history, WINDOW_SIZE)
        return "; ".join(f"{e.get('signal')}@{e.get('location')}" for e in recent)
    # naive: full verbatim replay of every turn so far
    return "; ".join(f"turn {e.get('turn')}: {e.get('signal')}@{e.get('location')}" for e in history)
