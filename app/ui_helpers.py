"""Chart builders for the Streamlit UI. All inputs are real numbers pulled
out of DynamoDB (per-call token metrics) -- these functions only format and
plot, they never invent data.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go

from horcrux import config


def calls_dataframe(calls: List[dict]) -> pd.DataFrame:
    if not calls:
        return pd.DataFrame(
            columns=[
                "turn", "agent", "decision_type", "model_id", "used_llm",
                "input_tokens", "output_tokens", "cache_read_tokens",
                "cache_write_tokens", "total_tokens", "cost_usd", "latency_ms",
            ]
        )
    df = pd.DataFrame(calls)
    for col in ["turn", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "total_tokens"]:
        if col in df.columns:
            df[col] = df[col].astype(int)
    if "cost_usd" in df.columns:
        df["cost_usd"] = df["cost_usd"].astype(float)
    return df


def token_flow_chart(calls: List[dict], title: str) -> go.Figure:
    """Mirrors the slide's 'Token Flow Tracing' input/output breakdown, but
    built entirely from real recorded calls for this run."""
    df = calls_dataframe(calls)
    if df.empty:
        return go.Figure()

    by_agent = df.groupby("agent")[["input_tokens", "output_tokens", "cache_read_tokens"]].sum().reset_index()

    fig = go.Figure()
    fig.add_bar(name="Input tokens", x=by_agent["agent"], y=by_agent["input_tokens"], marker_color="#c0392b")
    fig.add_bar(name="Output tokens", x=by_agent["agent"], y=by_agent["output_tokens"], marker_color="#16a085")
    fig.add_bar(name="Cache-read tokens (90% cheaper)", x=by_agent["agent"], y=by_agent["cache_read_tokens"], marker_color="#2980b9")
    fig.update_layout(
        barmode="stack",
        title=title,
        template="plotly_dark",
        yaxis_title="tokens",
        height=380,
    )
    return fig


def model_mix_chart(calls: List[dict], title: str) -> go.Figure:
    df = calls_dataframe(calls)
    if df.empty:
        return go.Figure()
    by_model = df.groupby("model_id")["total_tokens"].sum().reset_index()
    fig = go.Figure(data=[go.Pie(labels=by_model["model_id"], values=by_model["total_tokens"], hole=0.45)])
    fig.update_layout(title=title, template="plotly_dark", height=380)
    return fig


def comparison_chart(naive_summary: Dict[str, Any], optimized_summary: Dict[str, Any], naive_label: str, optimized_label: str) -> go.Figure:
    categories = ["Total tokens", "Total cost (USD x 1000)", "LLM calls"]
    naive_vals = [
        naive_summary.get("total_tokens", 0),
        naive_summary.get("total_cost_usd", 0) * 1000,
        naive_summary.get("num_llm_calls", 0),
    ]
    opt_vals = [
        optimized_summary.get("total_tokens", 0),
        optimized_summary.get("total_cost_usd", 0) * 1000,
        optimized_summary.get("num_llm_calls", 0),
    ]
    fig = go.Figure()
    fig.add_bar(name=naive_label, x=categories, y=naive_vals, marker_color="#c0392b")
    fig.add_bar(name=optimized_label, x=categories, y=opt_vals, marker_color="#27ae60")
    fig.update_layout(barmode="group", template="plotly_dark", height=420, title="Naive vs. optimized -- real measured totals")
    return fig


def runs_trend_chart(runs: List[dict]) -> go.Figure:
    if not runs:
        return go.Figure()
    df = pd.DataFrame(runs)
    df = df.sort_values("timestamp")
    df["label"] = df.apply(lambda r: f"{r.get('pattern_label', '')[:24]} (#{str(r.get('run_id', ''))[:6]})", axis=1)
    fig = go.Figure()
    fig.add_bar(name="Cost (USD)", x=df["label"], y=df["total_cost_usd"].astype(float), marker_color="#f39c12")
    fig.update_layout(template="plotly_dark", height=420, title="Cost per run, in order played", xaxis_tickangle=-30)
    return fig


def spectator_board_df(state) -> pd.DataFrame:
    """God's-eye view of the board for spectators -- the agents never see
    this; it's built purely from live GameState (real Horcrux positions,
    decoys, protections, curses, destroyed flags), not from any LLM output.

    `state` is a horcrux.game_state.GameState instance.
    """
    # locations Harry acted on this turn (most recent entries in the log)
    last_turn = state.turn
    harry_here = {
        l.get("location")
        for l in state.log
        if l.get("actor") == "harry" and l.get("turn") == last_turn and l.get("location")
    }

    rows = []
    for loc in _ordered_locations(state):
        live_horcruxes = [
            h for h, l in state.horcrux_locations.items() if l == loc and not state.destroyed.get(h)
        ]
        dead_here = [
            h for h, l in state.horcrux_locations.items() if l == loc and state.destroyed.get(h)
        ]
        markers = []
        if live_horcruxes:
            markers.append(f"🔮 x{len(live_horcruxes)}")
        if dead_here:
            markers.append(f"💥 x{len(dead_here)}")
        if state.decoys.get(loc):
            markers.append(f"🎭 decoy x{state.decoys[loc]}")
        if loc in state.protected:
            markers.append("🛡 protected")
        if loc in state.curses:
            markers.append(f"☠ cursed (until t{state.curses[loc]})")
        if loc in harry_here:
            markers.append("🔦 Harry here")
        rows.append(
            {
                "Location": loc,
                "Contents": " ".join(markers) if markers else "—",
                "Horcruxes (real)": ", ".join(live_horcruxes) if live_horcruxes else "",
            }
        )
    return pd.DataFrame(rows)


def _ordered_locations(state) -> list:
    # stable, readable order: locations that currently hold a live Horcrux
    # first, then the rest alphabetically.
    all_locs = sorted(config.LOCATIONS)
    with_horcrux = [
        loc
        for loc in all_locs
        if any(l == loc and not state.destroyed.get(h) for h, l in state.horcrux_locations.items())
    ]
    rest = [loc for loc in all_locs if loc not in with_horcrux]
    return with_horcrux + rest
