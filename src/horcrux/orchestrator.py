"""Turn/game orchestration -- wires config, state, belief, tools and prompts
together and makes the real Bedrock calls through Strands `Agent`s.

This is the module that a Lambda invocation (see `lambda_handler.py`) or a
local/Streamlit run calls into. Every `agent(...)` call below is a genuine
network call to Amazon Bedrock; the token counts recorded afterwards come
straight from `result.metrics.accumulated_usage`.
"""

from __future__ import annotations

import time
from typing import Callable, Dict, List, Optional

from strands import Agent
from strands.models import BedrockModel

from . import config, constraints, guardrails, heuristics, metrics_store, model_router, prompts
from .belief import BeliefMap
from .compression import build_context_block
from .config import PatternFlags
from .game_state import GameState
from .tools import (
    build_harry_tools,
    build_voldemort_tools,
    recent_positive_locations,
    select_relevant_harry_tools,
)

ProgressCallback = Optional[Callable[[dict], None]]
ActivityCallback = Optional[Callable[[dict], None]]


def _emit(cb: ActivityCallback, agent: str, kind: str, label: str, **extra) -> None:
    """Send a live activity event (thinking, tool call, ...) to the UI, if listening."""
    if cb:
        cb({"agent": agent, "kind": kind, "label": label, **extra})


def _tool_watcher(cb: ActivityCallback, agent: str):
    """Strands callback_handler that reports each tool call once, as it starts."""
    seen: set = set()

    def handler(**kwargs) -> None:
        tool = kwargs.get("current_tool_use") or {}
        tid, name = tool.get("toolUseId"), tool.get("name")
        if tid and name and tid not in seen:
            seen.add(tid)
            _emit(cb, agent, "tool", name)

    return handler


def _bedrock_model(model_id: str, cache_prompt: bool, max_tokens: Optional[int] = None) -> BedrockModel:
    kwargs = {"model_id": model_id, "temperature": 0.4}
    if cache_prompt and model_id in config.CACHE_CAPABLE_MODELS:
        kwargs["cache_prompt"] = "default"
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    return BedrockModel(**kwargs)


def _usage_from_result(result) -> dict:
    usage = dict(result.metrics.accumulated_usage)
    return {
        "input_tokens": int(usage.get("inputTokens", 0)),
        "output_tokens": int(usage.get("outputTokens", 0)),
        "cache_read_tokens": int(usage.get("cacheReadInputTokens", 0)),
        "cache_write_tokens": int(usage.get("cacheWriteInputTokens", 0)),
    }


def _classify_intent(belief: BeliefMap, cache_prompt: bool) -> str:
    """Pattern 1, stage 1: a cheap Nova Lite call that only decides
    EXPLORE vs ENGAGE. Real Bedrock call, tiny prompt, tiny model."""
    model = _bedrock_model(config.MODEL_NOVA_LITE, cache_prompt=False, max_tokens=10)
    agent = Agent(
        model=model,
        system_prompt="Classify the situation. Reply with exactly one word: EXPLORE or ENGAGE.",
    )
    t0 = time.perf_counter()
    result = agent(belief.to_prompt_summary())
    latency_ms = (time.perf_counter() - t0) * 1000
    text = str(result).strip().upper()
    label = "ENGAGE" if "ENGAGE" in text else "EXPLORE"
    return label, _usage_from_result(result), latency_ms


def _narrative_history_block(state: GameState, agent_name: str) -> str:
    """Naive mode's context: every signal from every turn, spelled out --
    this is the text that keeps growing turn over turn and re-costs tokens
    every single call."""
    lines = [
        f"turn {s['turn']}: {s['signal']} @ {s['location']}"
        for s in state.signals
    ]
    if not lines:
        return "No history yet -- this is the first turn."
    return "Full history so far -- " + "; ".join(lines)


def harry_turn(
    state: GameState,
    belief: BeliefMap,
    patterns: PatternFlags,
    activity_cb: ActivityCallback = None,
) -> dict:
    verbose_tools = not patterns.token_aware_prompt
    all_tools, result_box = build_harry_tools(state, belief, verbose=verbose_tools, activity_cb=activity_cb)
    tools = (
        select_relevant_harry_tools(state, belief, all_tools)
        if patterns.dynamic_tool_injection
        else all_tools
    )

    valid_actions = constraints.valid_actions_for_harry(state) if patterns.constraint_pruning else None

    if patterns.belief_map:
        leads = recent_positive_locations(state)
        context_block = belief.to_prompt_summary() + (f"; protected_positive_at: {', '.join(leads)}" if leads else "")
    elif patterns.selective_context or patterns.semantic_compression:
        context_block = build_context_block(
            state.signals, use_compression=patterns.semantic_compression, use_window=patterns.selective_context
        )
    else:
        context_block = _narrative_history_block(state, "harry")

    calls_made = []

    decision_type = "strategic"
    if patterns.tiered_routing:
        _emit(activity_cb, "harry", "routing", "Classifying intent", model_id=config.MODEL_NOVA_LITE)
        intent, usage, latency = _classify_intent(belief, patterns.prompt_caching)
        calls_made.append(("intent", config.MODEL_NOVA_LITE, True, usage, latency))
        decision_type = "strategic" if intent == "ENGAGE" else "tactical"

    model_id = model_router.pick_model(decision_type, patterns.tiered_routing)
    max_tokens = 1024 if patterns.guardrails else 4096
    model = _bedrock_model(model_id, cache_prompt=patterns.prompt_caching, max_tokens=max_tokens)

    system_prompt = prompts.harry_system_prompt(patterns.token_aware_prompt)
    turn_prompt = prompts.harry_turn_prompt(
        context_block, valid_actions, state.turn, state.remaining_horcruxes(), state.kills_needed(),
        budget=state.harry_budget, cooldowns=state.harry_cooldowns,
    )

    use_replay = not (patterns.belief_map or patterns.selective_context or patterns.semantic_compression)
    messages_in = state.harry_history if use_replay else []

    agent = Agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        messages=list(messages_in),
        callback_handler=_tool_watcher(activity_cb, "harry") if activity_cb else None,
    )
    _emit(activity_cb, "harry", "thinking", "Thinking", model_id=model_id)
    t0 = time.perf_counter()
    result = agent(turn_prompt)
    latency_ms = (time.perf_counter() - t0) * 1000
    usage = _usage_from_result(result)
    calls_made.append((decision_type, model_id, True, usage, latency_ms))

    if use_replay:
        state.harry_history = list(agent.messages)

    for dtype, mid, used_llm, u, lat in calls_made:
        metrics_store.record_call(
            game_id=state.game_id,
            turn=state.turn,
            agent="harry",
            decision_type=dtype,
            model_id=mid,
            used_llm=used_llm,
            input_tokens=u["input_tokens"],
            output_tokens=u["output_tokens"],
            cache_read_tokens=u["cache_read_tokens"],
            cache_write_tokens=u["cache_write_tokens"],
            latency_ms=lat,
            patterns=patterns.as_dict(),
        )

    return {"agent": "harry", "action": result_box.get("action"), "narration": str(result).strip(), "calls": calls_made}


def voldemort_turn(state: GameState, belief: BeliefMap, patterns: PatternFlags, activity_cb: ActivityCallback = None) -> dict:
    verbose_tools = not patterns.token_aware_prompt
    all_tools, result_box = build_voldemort_tools(state, belief, verbose=verbose_tools, activity_cb=activity_cb)

    calls_made = []
    if patterns.heuristic_voldemort:
        plan = heuristics.voldemort_decide(state, belief)
        if plan is not None:
            by_name = {t.tool_name: t for t in all_tools}
            for step in plan:
                by_name[step["tool"]](**step["args"])
            metrics_store.record_call(
                game_id=state.game_id,
                turn=state.turn,
                agent="voldemort",
                decision_type="heuristic",
                model_id="heuristic-rule",
                used_llm=False,
                input_tokens=0,
                output_tokens=0,
                cache_read_tokens=0,
                cache_write_tokens=0,
                latency_ms=0.0,
                patterns=patterns.as_dict(),
            )
            reasons = ", ".join(dict.fromkeys(step["reason"] for step in plan))
            return {"agent": "voldemort", "action": result_box.get("action"), "narration": f"(heuristic: {reasons})", "calls": []}

    if patterns.belief_map:
        context_block = belief.to_prompt_summary()
    elif patterns.selective_context or patterns.semantic_compression:
        context_block = build_context_block(
            state.signals, use_compression=patterns.semantic_compression, use_window=patterns.selective_context
        )
    else:
        context_block = _narrative_history_block(state, "voldemort")

    decision_type = "tactical" if patterns.tiered_routing else "strategic"
    model_id = model_router.pick_model(decision_type, patterns.tiered_routing)
    model = _bedrock_model(model_id, cache_prompt=patterns.prompt_caching, max_tokens=1024 if patterns.guardrails else 4096)

    system_prompt = prompts.voldemort_system_prompt(patterns.token_aware_prompt)
    turn_prompt = prompts.voldemort_turn_prompt(
        context_block, state.turn, state.remaining_horcruxes(), state.kills_needed(),
        board=_voldemort_board(state),
    )

    use_replay = not (patterns.belief_map or patterns.selective_context or patterns.semantic_compression)
    messages_in = state.voldemort_history if use_replay else []

    agent = Agent(
        model=model,
        tools=all_tools,
        system_prompt=system_prompt,
        messages=list(messages_in),
        callback_handler=_tool_watcher(activity_cb, "voldemort") if activity_cb else None,
    )
    _emit(activity_cb, "voldemort", "thinking", "Thinking", model_id=model_id)
    t0 = time.perf_counter()
    result = agent(turn_prompt)
    latency_ms = (time.perf_counter() - t0) * 1000
    usage = _usage_from_result(result)
    calls_made.append((decision_type, model_id, True, usage, latency_ms))

    if use_replay:
        state.voldemort_history = list(agent.messages)

    for dtype, mid, used_llm, u, lat in calls_made:
        metrics_store.record_call(
            game_id=state.game_id,
            turn=state.turn,
            agent="voldemort",
            decision_type=dtype,
            model_id=mid,
            used_llm=used_llm,
            input_tokens=u["input_tokens"],
            output_tokens=u["output_tokens"],
            cache_read_tokens=u["cache_read_tokens"],
            cache_write_tokens=u["cache_write_tokens"],
            latency_ms=lat,
            patterns=patterns.as_dict(),
        )

    return {"agent": "voldemort", "action": result_box.get("action"), "narration": str(result).strip(), "calls": calls_made}


def _voldemort_board(state: GameState) -> str:
    """What Voldemort knows that Harry doesn't: his own pieces and remaining resources."""
    spots: Dict[str, List[str]] = {}
    for h in state.remaining_horcruxes():
        loc = state.horcrux_locations[h]
        spots.setdefault(loc, []).append(h + (" (moved)" if h in state.relocated else ""))
    horcruxes = "; ".join(f"{loc}: {', '.join(hs)}" for loc, hs in spots.items())
    usage = ", ".join(
        f"{t} {state.voldemort_tool_usage.get(t, 0)}/{config.VOLDEMORT_TOOL_USAGE_LIMIT}"
        + (f" cd{state.voldemort_cooldowns[t]}" if state.voldemort_cooldowns.get(t) else "")
        for t in config.VOLDEMORT_TOOL_COOLDOWNS
    )
    return (
        f"actions_left={state.voldemort_budget}; horcruxes=[{horcruxes}]; "
        f"decoys={dict(state.decoys) or 'none'} ({state.total_decoys_deployed}/{config.MAX_TOTAL_DECOYS} used); "
        f"curses={dict(state.curses) or 'none'}; relocations={state.total_relocations}/{config.MAX_TOTAL_RELOCATIONS}; "
        f"protects={state.total_protects}/{config.MAX_PROTECTS}; "
        f"followers: {usage}"
    )


def run_game(
    mode_label: str,
    patterns: PatternFlags,
    max_turns: int = config.DEFAULT_MAX_TURNS,
    seed: Optional[int] = None,
    progress_cb: ProgressCallback = None,
    activity_cb: ActivityCallback = None,
) -> dict:
    state = GameState.new_game(mode_label=mode_label, max_turns=max_turns, seed=seed)
    return _play_game(state, mode_label, patterns, max_turns, progress_cb, activity_cb)


def _play_game(
    state: GameState,
    mode_label: str,
    patterns: PatternFlags,
    max_turns: int,
    progress_cb: ProgressCallback,
    activity_cb: ActivityCallback,
) -> dict:
    belief = BeliefMap.uniform(list(state.belief.keys()))
    gcfg = guardrails.GuardrailConfig()
    turns_log = []
    turn_cost_running = 0.0

    for turn in range(1, max_turns + 1):
        state.turn = turn
        state.begin_turn()
        if turn > 1:
            belief.drift()
        if state.goal_met():
            state.status = "harry_won"
            break

        harry_result = harry_turn(state, belief, patterns, activity_cb)

        state.end_harry_phase()
        if state.goal_met():
            state.status = "harry_won"
            state.belief = belief.as_dict()
            state.save()
            turns_log.append({"turn": turn, "harry": harry_result, "voldemort": None})
            if progress_cb:
                progress_cb({"turn": turn, "harry": harry_result, "voldemort": None, "state": state})
            break

        voldemort_result = voldemort_turn(state, belief, patterns, activity_cb)
        turns_log.append({"turn": turn, "harry": harry_result, "voldemort": voldemort_result})
        state.belief = belief.as_dict()

        if progress_cb:
            progress_cb({"turn": turn, "harry": harry_result, "voldemort": voldemort_result, "state": state})

        if patterns.guardrails:
            summary_so_far = metrics_store.summarize_game(state.game_id)
            turn_cost_running = summary_so_far["total_cost_usd"]
            try:
                guardrails.check_cost_ceiling(gcfg, turn_cost_running)
                guardrails.check_turn_limit(gcfg, state)
            except guardrails.GuardrailTripped as exc:
                state.status = "aborted"
                state.abort_reason = str(exc)
                state.save()
                break

        state.save()

        if state.goal_met():
            state.status = "harry_won"
            break

    if state.status == "in_progress":
        state.status = "voldemort_won"
    state.save()

    summary = metrics_store.summarize_game(state.game_id)
    run_record = {
        "run_id": state.game_id,
        "mode_label": mode_label,
        "patterns": patterns.as_dict(),
        "pattern_label": patterns.label(),
        "status": state.status,
        "turns_played": state.turn,
        "remaining_horcruxes": len(state.remaining_horcruxes()),
        "timestamp": time.time(),
        **{k: v for k, v in summary.items() if k != "calls"},
    }
    metrics_store.save_run_summary(run_record)

    return {
        "state": state,
        "turns_log": turns_log,
        "summary": summary,
        "run_record": run_record,
    }
