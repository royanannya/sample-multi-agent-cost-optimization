"""Chart builders for the Streamlit UI. All inputs are real numbers pulled
out of DynamoDB (per-call token metrics) -- these functions only format and
plot, they never invent data.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go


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
