"""Horcrux Hunt: Token Wars -- Streamlit console.

Run with:
    streamlit run app/streamlit_app.py

Real Bedrock calls, real DynamoDB storage, real token counts. Nothing in
the charts here is simulated -- every number comes back from an actual
AWS API response.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config, metrics_store, pricing  # noqa: E402
from horcrux.config import PATTERN_DESCRIPTIONS, PatternFlags  # noqa: E402
from horcrux.game_state import ensure_tables_exist  # noqa: E402
from horcrux.orchestrator import run_game  # noqa: E402

import ui_helpers as ui  # noqa: E402

st.set_page_config(page_title="Horcrux Hunt: Token Wars", layout="wide", page_icon="⚡")

# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

if "seed" not in st.session_state:
    st.session_state.seed = random.randint(1, 1_000_000)
if "naive_result" not in st.session_state:
    st.session_state.naive_result = None
if "optimized_results" not in st.session_state:
    st.session_state.optimized_results = []
if "tables_ready" not in st.session_state:
    st.session_state.tables_ready = False


def _aws_status() -> dict:
    status = {"credentials": False, "bedrock_access": False, "account": None, "error": None}
    try:
        import boto3

        sts = boto3.client("sts", region_name=config.AWS_REGION)
        ident = sts.get_caller_identity()
        status["credentials"] = True
        status["account"] = ident.get("Account")
    except Exception as exc:  # noqa: BLE001
        status["error"] = str(exc)
        return status
    try:
        import boto3

        bedrock = boto3.client("bedrock", region_name=config.AWS_REGION)
        bedrock.list_foundation_models(byProvider="anthropic")
        status["bedrock_access"] = True
    except Exception as exc:  # noqa: BLE001
        status["error"] = str(exc)
    return status


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("⚙️ Setup")
    aws = _aws_status()
    if aws["credentials"] and aws["bedrock_access"]:
        st.success(f"AWS OK -- account {aws['account']} in {config.AWS_REGION}")
    elif aws["credentials"]:
        st.warning(f"AWS credentials found, but Bedrock check failed: {aws['error']}")
    else:
        st.error(f"No AWS credentials detected: {aws['error']}")

    if st.button("Create / verify DynamoDB tables"):
        with st.spinner("Checking horcrux_* tables..."):
            created = ensure_tables_exist()
        st.session_state.tables_ready = True
        if created:
            st.success(f"Created: {', '.join(created)}")
        else:
            st.success("Tables already exist.")

    st.divider()
    st.subheader("Game settings")
    max_turns = st.slider("Max turns", min_value=3, max_value=20, value=config.DEFAULT_MAX_TURNS)
    col_a, col_b = st.columns([2, 1])
    with col_a:
        st.number_input("Seed (same seed = same Horcrux layout, for fair comparisons)", key="seed", step=1)
    with col_b:
        if st.button("🎲 Reroll"):
            st.session_state.seed = random.randint(1, 1_000_000)

    st.divider()
    st.caption(
        "Every game turn below makes real Amazon Bedrock InvokeModel calls "
        "through Strands Agents. Small models cost fractions of a cent per "
        "turn, but this is real spend on your AWS account, not a simulation."
    )

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("⚡ Horcrux Hunt: Token Wars")
st.caption(
    "Harry hunts Horcruxes across 15 locations. Voldemort protects them. "
    "Both are real Bedrock agents built with the Strands SDK. Play it naive "
    "first, then apply the AI Cost Optimization patterns one at a time and "
    "watch the real token/cost numbers move."
)

tab_naive, tab_optimize, tab_dashboard, tab_map = st.tabs(
    ["1) Naive Mode", "2) Optimize", "3) Dashboard", "How this maps to the talk"]
)

# ---------------------------------------------------------------------------
# Shared run helper
# ---------------------------------------------------------------------------


def _run_with_live_log(mode_label: str, patterns: PatternFlags, max_turns: int, seed: int):
    log_ph = st.empty()
    lines = []

    def progress_cb(update: dict):
        turn = update["turn"]
        h = update.get("harry")
        v = update.get("voldemort")
        chunk = [f"**Turn {turn}**"]
        if h:
            chunk.append(f"- 🧑‍🦱 Harry: `{h['action']}` -- {h['narration'][:220]}")
        if v:
            chunk.append(f"- 🐍 Voldemort: `{v['action']}` -- {v['narration'][:220]}")
        lines.append("\n".join(chunk))
        log_ph.markdown("\n\n".join(lines[-8:]))

    with st.spinner(f"Playing {mode_label} game against Bedrock..."):
        result = run_game(mode_label=mode_label, patterns=patterns, max_turns=max_turns, seed=seed, progress_cb=progress_cb)
    return result


def _summary_metrics(summary: dict, run_record: dict):
    cols = st.columns(5)
    cols[0].metric("Total tokens", f"{summary['total_tokens']:,}")
    cols[1].metric("Total cost", f"${summary['total_cost_usd']:.4f}")
    cols[2].metric("Real LLM calls", summary["num_llm_calls"])
    cols[3].metric("Heuristic (free) calls", summary["num_heuristic_calls"])
    cols[4].metric("Winner", run_record["status"].replace("_", " ").title())


# ---------------------------------------------------------------------------
# Tab 1: Naive mode
# ---------------------------------------------------------------------------

with tab_naive:
    st.subheader("Naive mode")
    st.markdown(
        "Both agents always call **Claude Sonnet**, replay the **full conversation "
        "history** every turn, get **verbose prompts and all 6 tools with long "
        "docstrings** regardless of relevance, no caching, no pruning, no "
        "heuristics. This is the expensive baseline from the slide deck."
    )
    est = pricing.estimate_game_cost(
        num_agents=2, turns=max_turns, avg_context_tokens=3000, model_id=config.MODEL_SONNET, queries_per_day=250
    )
    st.info(
        f"Rough pre-run estimate for a {max_turns}-turn naive game: "
        f"~{est['input_tokens']:,} input tokens, ~${est['cost_per_game']:.2f}. "
        "Actual numbers below come from real Bedrock responses."
    )
    confirm_naive = st.checkbox("I understand this makes real Bedrock API calls that incur real (small) AWS cost.", key="confirm_naive")
    if st.button("▶ Run naive game", disabled=not confirm_naive, type="primary"):
        result = _run_with_live_log("naive", PatternFlags.naive(), max_turns, st.session_state.seed)
        st.session_state.naive_result = result

    if st.session_state.naive_result:
        result = st.session_state.naive_result
        st.success(f"Game {result['state'].game_id} finished: {result['state'].status}")
        _summary_metrics(result["summary"], result["run_record"])
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(ui.token_flow_chart(result["summary"]["calls"], "Naive -- token flow by agent"), use_container_width=True)
        with c2:
            st.plotly_chart(ui.model_mix_chart(result["summary"]["calls"], "Naive -- tokens by model"), use_container_width=True)
        with st.expander("Raw per-call metrics"):
            st.dataframe(ui.calls_dataframe(result["summary"]["calls"]), use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 2: Optimize
# ---------------------------------------------------------------------------

with tab_optimize:
    st.subheader("Apply optimization patterns")
    if not st.session_state.naive_result:
        st.warning("Run the naive game first (same seed) so the comparison is apples-to-apples.")

    st.markdown("Turn patterns on one at a time, or combine several, then run again.")
    cols = st.columns(2)
    selected = {}
    keys = list(PATTERN_DESCRIPTIONS.keys())
    for i, key in enumerate(keys):
        col = cols[i % 2]
        selected[key] = col.checkbox(PATTERN_DESCRIPTIONS[key], key=f"pattern_{key}")

    b1, b2, b3 = st.columns(3)
    if b1.button("Select all patterns"):
        for key in keys:
            st.session_state[f"pattern_{key}"] = True
        st.rerun()
    if b2.button("Clear all"):
        for key in keys:
            st.session_state[f"pattern_{key}"] = False
        st.rerun()

    confirm_opt = st.checkbox("I understand this makes real Bedrock API calls that incur real (small) AWS cost.", key="confirm_opt")
    if b3.button("▶ Run optimized game", disabled=not confirm_opt, type="primary"):
        patterns = PatternFlags(**selected)
        result = _run_with_live_log(f"optimized: {patterns.label()}", patterns, max_turns, st.session_state.seed)
        st.session_state.optimized_results.append(result)

    if st.session_state.optimized_results:
        latest = st.session_state.optimized_results[-1]
        st.success(f"Game {latest['state'].game_id} finished: {latest['state'].status} -- patterns: {latest['run_record']['pattern_label']}")
        _summary_metrics(latest["summary"], latest["run_record"])

        if st.session_state.naive_result:
            naive_summary = st.session_state.naive_result["summary"]
            opt_summary = latest["summary"]
            st.plotly_chart(
                ui.comparison_chart(naive_summary, opt_summary, "Naive", latest["run_record"]["pattern_label"][:40]),
                use_container_width=True,
            )
            tok_reduction = (
                1 - (opt_summary["total_tokens"] / naive_summary["total_tokens"])
                if naive_summary["total_tokens"]
                else 0
            )
            cost_reduction = (
                1 - (opt_summary["total_cost_usd"] / naive_summary["total_cost_usd"])
                if naive_summary["total_cost_usd"]
                else 0
            )
            c1, c2 = st.columns(2)
            c1.metric("Token reduction vs. naive", f"{tok_reduction * 100:.1f}%")
            c2.metric("Cost reduction vs. naive", f"{cost_reduction * 100:.1f}%")

        with st.expander("Raw per-call metrics"):
            st.dataframe(ui.calls_dataframe(latest["summary"]["calls"]), use_container_width=True)

        st.markdown("#### Optimization progress this session")
        progress_rows = [
            {
                "run": r["run_record"]["run_id"],
                "patterns": r["run_record"]["pattern_label"],
                "total_tokens": r["summary"]["total_tokens"],
                "total_cost_usd": r["summary"]["total_cost_usd"],
            }
            for r in st.session_state.optimized_results
        ]
        st.dataframe(progress_rows, use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 3: Dashboard
# ---------------------------------------------------------------------------

with tab_dashboard:
    st.subheader("Observability for token costs")
    st.caption("Pulled live from the `horcrux_runs` DynamoDB table -- persists across sessions.")
    if st.button("🔄 Refresh dashboard"):
        st.rerun()
    runs = metrics_store.list_runs(limit=100)
    if not runs:
        st.info("No completed runs yet -- play a naive or optimized game first.")
    else:
        st.plotly_chart(ui.runs_trend_chart(runs), use_container_width=True)
        table_rows = [
            {
                "run_id": r.get("run_id"),
                "mode": r.get("mode_label"),
                "patterns": r.get("pattern_label"),
                "status": r.get("status"),
                "turns": r.get("turns_played"),
                "total_tokens": int(r.get("total_tokens", 0)),
                "total_cost_usd": float(r.get("total_cost_usd", 0)),
                "cache_hit_rate": float(r.get("cache_hit_rate", 0)),
                "llm_calls": int(r.get("num_llm_calls", 0)),
                "heuristic_calls": int(r.get("num_heuristic_calls", 0)),
            }
            for r in runs
        ]
        st.dataframe(table_rows, use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 4: mapping back to the talk
# ---------------------------------------------------------------------------

with tab_map:
    st.subheader("Where each toggle comes from")
    st.markdown(
        """
This app is a working build of **Horcrux Hunt**, the game from Anannya Roy
Chowdhury's *AI Cost Optimization [Tokenomics]* talk and her blog post
["My Multi-Agent AI Cost $1,847 in One Weekend"](https://dev.to/royanannya/my-multi-agent-ai-cost-1847-in-one-weekend-heres-the-fix-that-cut-it-82-3mi4).

| Toggle in this app | Source |
|---|---|
| Tiered Model Routing | Slide Pattern 1 / blog Fix 3 |
| Constraint Pruning | Blog Fix 1 -- "Bound the Problem" |
| Selective Context Passing | Slide Pattern 2 |
| Bayesian Belief Map + Shared Scratchpad | Blog Fix 2 + Slide Pattern 3 |
| Heuristic Decision Trees | Blog Fix 3 -- "Skip the LLM Call" |
| Token-Aware Prompting | Slide Pattern 4 |
| Bedrock Prompt Caching | Slide Pattern 5 |
| Kill Switches & Guardrails | Slide Pattern 6 |
| Semantic Compression | Slide's advanced pattern |
| Dynamic Tool Injection | Slide's advanced pattern |

The naive baseline mirrors the blog's numbers: full context replay, always
the biggest model, verbose tool schemas, no caching. Every number this app
shows you afterwards is a real Bedrock `usage` value, not a re-creation of
the blog's own measured numbers.
"""
    )
