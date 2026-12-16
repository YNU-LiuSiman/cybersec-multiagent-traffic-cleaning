"""High-level multi-agent control-plane orchestrator (Full / w/o Anchor / w/o Coordinator)."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

from ..data_plane.executor import validate_plan
from ..data_plane.node_sandbox import NodeSandbox
from .agent_loop import (
    get_coord_tool_schemas,
    get_node_tool_schemas,
    parse_json_with_retry,
    run_tool_loop,
)
from .coord_tools import CoordinatorToolkit
from .llm_client import LLMClient

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
NODE_PROMPT_PATH = PROMPTS_DIR / "node_agent.md"
COORD_PROMPT_PATH = PROMPTS_DIR / "coordinator_agent.md"


def get_prompt_hashes() -> Dict[str, str]:
    """Return SHA256 hashes of frozen prompts for reproducibility verification."""
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (NODE_PROMPT_PATH, COORD_PROMPT_PATH)}


def run_node_agent(
    node_id: str,
    sandbox: NodeSandbox,
    client: LLMClient,
    label_filter: str = "Normal",
    max_tool_rounds: int = 5,
) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]:
    """Run one isolated Node Agent over its sandbox and return (report_json, collected_summaries)."""
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": NODE_PROMPT_PATH.read_text(encoding="utf-8")},
        {
            "role": "user",
            "content": (
                f"Audit your assigned isolated node: `{node_id}`. "
                f"Use label_filter='{label_filter}' when calling `quantile_profile`. "
                "Run your diagnostic tools and return your final JSON audit report."
            ),
        },
    ]
    collected: Dict[str, Dict[str, Any]] = {}

    def _dispatch(fn_name: str, fn_args: Dict[str, Any], _rnd: int) -> Dict[str, Any]:
        if fn_name == "quantile_profile":
            fn_args["label_filter"] = label_filter
        out = sandbox.call_tool(fn_name, **fn_args)
        collected[fn_name] = out
        return out

    raw_text, _ = run_tool_loop(
        client=client,
        messages=messages,
        tools=get_node_tool_schemas(default_label_filter=label_filter),
        dispatcher=_dispatch,
        max_rounds=max_tool_rounds,
        max_tokens=4096,
        tag_prefix=f"node_{node_id}",
        final_prompt="You have finished gathering tool evidence. Now output ONLY the final JSON audit report.",
    )
    parsed, last_err = parse_json_with_retry(
        client=client,
        messages=messages,
        initial_content=raw_text,
        max_tokens=4096,
        tag_prefix=f"node_{node_id}_json_retry",
    )
    if parsed is None:
        parsed = {"node_id": node_id, "node_summary": {"parse_error": last_err}, "suspicions": [], "confidence": 0.0}

    for req_tool, req_kwargs in [
        ("schema_profile", {}),
        ("quantile_profile", {"label_filter": label_filter}),
        ("conservation_check", {}),
        ("label_histogram", {}),
        ("feature_label_mi", {}),
        ("row_health", {}),
    ]:
        if req_tool not in collected:
            collected[req_tool] = sandbox.call_tool(req_tool, **req_kwargs)

    return parsed, collected


def _build_coordinator_packet(
    node_ids: List[str],
    label_filter: str,
    node_reports: Dict[str, Dict[str, Any]],
    node_summaries: Dict[str, Dict[str, Dict[str, Any]]],
    coord_tools: CoordinatorToolkit,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    q_sums = {nid: node_summaries[nid]["quantile_profile"] for nid in node_ids}
    sp_sums = {nid: node_summaries[nid]["schema_profile"] for nid in node_ids}
    mi_sums = {nid: node_summaries[nid]["feature_label_mi"] for nid in node_ids}
    h_sums = {nid: node_summaries[nid]["label_histogram"] for nid in node_ids}

    cmp_quantiles = coord_tools.compare_anchor_quantiles(q_sums, sp_sums)
    cmp_mi = coord_tools.compare_mi(mi_sums)
    agg_hist = coord_tools.aggregate_histograms(h_sums)

    packet = {
        "nodes": node_ids,
        "quantile_anchor_mode": label_filter,
        "node_agent_reports": node_reports,
        "per_node_row_health": {nid: node_summaries[nid]["row_health"] for nid in node_ids},
        "per_node_conservation": {nid: node_summaries[nid]["conservation_check"] for nid in node_ids},
        "per_node_schema_issues": {
            nid: {
                "unmapped_columns": sp_sums[nid]["unmapped_columns"],
                "missing_canonical": sp_sums[nid]["missing_canonical"],
                "missing_rate_nonzero": sp_sums[nid]["missing_rate_nonzero"],
            }
            for nid in node_ids
        },
        "compare_anchor_quantiles": cmp_quantiles,
        "compare_mi": cmp_mi,
        "aggregate_histograms": agg_hist,
    }
    return packet, cmp_quantiles, cmp_mi, agg_hist


def run_full_mas(
    sandboxes: Dict[str, NodeSandbox],
    client: LLMClient,
    label_filter: str = "Normal",
    max_coord_rounds: int = 3,
    *, on_event=None,
) -> Dict[str, Any]:
    """Run full multi-agent control plane (pass `label_filter='ALL'` for `Ours w/o Anchor`)."""
    t0 = time.perf_counter()
    node_ids = sorted(sandboxes.keys())
    coord_tools = CoordinatorToolkit(sandboxes)

    node_reports, node_summaries = {}, {}
    for nid in node_ids:
        if on_event:
            on_event("diagnose", node=nid)
        node_reports[nid], node_summaries[nid] = run_node_agent(nid, sandboxes[nid], client, label_filter=label_filter)

        if on_event:
            on_event("report", node=nid, summaries=node_summaries[nid],
                     parsed="parse_error" not in str(node_reports[nid].get("node_summary", {})))

    if on_event:
        on_event("upload", count=len(node_ids))
    coord_packet, cmp_quantiles, cmp_mi, agg_hist = _build_coordinator_packet(
        node_ids, label_filter, node_reports, node_summaries, coord_tools
    )
    if on_event:
        on_event("compare", comparison=cmp_mi, shifts=list(cmp_quantiles["flagged_scale_shifts"]),
                 rare_classes=agg_hist.get("globally_rare_classes", []))

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": COORD_PROMPT_PATH.read_text(encoding="utf-8")},
        {
            "role": "user",
            "content": (
                "Here are the cross-node statistical summaries and isolated Node Agent reports. "
                "You may call `query_node` (up to 3 rounds) for follow-up diagnostics (for example, "
                "running `confident_learning` with any suspected shortcut column excluded and globally "
                "rare classes exempted to compare true label noise across nodes). "
                "Then emit your final JSON Remediation Plan.\n\n"
                + json.dumps(coord_packet, ensure_ascii=False)
            ),
        },
    ]
    query_log: List[Dict[str, Any]] = []

    def _coord_dispatch(_fn_name: str, fn_args: Dict[str, Any], rnd_idx: int) -> Dict[str, Any]:
        target_node, target_tool = fn_args.get("node", ""), fn_args.get("tool", "")
        tool_kwargs = fn_args.get("args") or {}
        if target_tool == "quantile_profile":
            tool_kwargs["label_filter"] = label_filter
        if on_event:
            on_event("query", node=target_node, tool=target_tool, round=rnd_idx, options=tool_kwargs)
        out = coord_tools.query_node(target_node, target_tool, tool_kwargs)
        if on_event:
            on_event("reply", node=target_node, tool=target_tool, round=rnd_idx, response=out)
        query_log.append({
            "round": rnd_idx, "node": target_node, "tool": target_tool,
            "args": tool_kwargs, "summary_keys": list(out.keys()), "result": out,
        })
        return out

    raw_text, coord_rounds_used = run_tool_loop(
        client=client,
        messages=messages,
        tools=get_coord_tool_schemas(node_ids),
        dispatcher=_coord_dispatch,
        max_rounds=max_coord_rounds,
        max_tokens=6144,
        tag_prefix="coord",
        final_prompt="Maximum follow-up query rounds reached. Output ONLY the final JSON Remediation Plan now.",
    )
    if on_event:
        on_event("validate")
    plan, last_err = parse_json_with_retry(
        client=client,
        messages=messages,
        initial_content=raw_text,
        max_tokens=6144,
        tag_prefix="coord_json_retry",
        validator=lambda cand: validate_plan(cand, valid_nodes=node_ids),
        retry_prompt_fn=lambda err: (
            f"Remediation Plan validation failed: {err}. "
            "Fix the JSON strictly following the allowed action whitelist and concise 'evidence' fields. "
            "Reply ONLY with the corrected JSON object."
        ),
    )
    if plan is None:
        plan = {
            "diagnosis_summary": f"PLAN_VALIDATION_FAILED: {last_err}",
            "globally_rare_classes": agg_hist.get("globally_rare_classes", []),
            "actions": [{"action": "no_op", "node": nid, "evidence": f"fallback due to parse error: {last_err}"} for nid in node_ids],
            "validation_failed": True,
        }

    return {
        "plan": plan,
        "node_reports": node_reports,
        "coord_packet_overview": {
            "flagged_scale_shifts": cmp_quantiles.get("flagged_scale_shifts", {}),
            "top_mi_outliers": cmp_mi.get("top_cross_node_mi_outliers", [])[:5],
            "globally_rare_classes": agg_hist.get("globally_rare_classes", []),
        },
        "query_log": query_log,
        "coord_query_rounds": coord_rounds_used,
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "llm_usage": client.get_usage_summary(),
        "prompt_hashes": get_prompt_hashes(),
    }


def run_without_coordinator(sandboxes: Dict[str, NodeSandbox], client: LLMClient) -> Dict[str, Any]:
    """Ablation `Ours w/o Coordinator`: each node decides local remediation independently."""
    t0 = time.perf_counter()
    node_ids = sorted(sandboxes.keys())
    base_node_prompt = NODE_PROMPT_PATH.read_text(encoding="utf-8")
    all_actions: List[Dict[str, Any]] = []
    per_node_outputs: Dict[str, Any] = {}

    for nid in node_ids:
        sb = sandboxes[nid]
        sp, hist = sb.call_tool("schema_profile"), sb.call_tool("label_histogram")
        local_rare = [c for c, cnt in hist["class_counts"].items() if cnt < 1000]
        local_packet = {
            "node_id": nid,
            "schema_profile": {
                "unmapped_columns": sp["unmapped_columns"],
                "missing_canonical": sp["missing_canonical"],
                "missing_rate_nonzero": sp["missing_rate_nonzero"],
            },
            "row_health": sb.call_tool("row_health"),
            "conservation_check": sb.call_tool("conservation_check"),
            "label_histogram": hist,
            "top_mi_features": sb.call_tool("feature_label_mi")["top_mi_features"],
            "confident_learning": sb.call_tool("confident_learning", exempt_classes=local_rare),
            "local_rare_classes": local_rare,
        }
        messages = [
            {"role": "system", "content": base_node_prompt},
            {
                "role": "user",
                "content": (
                    f"You are operating in STANDALONE LOCAL MODE on node `{nid}` with NO access to any other node. "
                    "Based ONLY on your local diagnostic summaries below, decide what local remediation actions "
                    "(from: `rename_columns`, `drop_rows` with rule `nan_or_negative_physical`, `rescale`, `drop_column`, "
                    "`local_cl_clean`, `no_op`) should be applied to your own node. "
                    "Reply ONLY with valid JSON: `{\"actions\": [...]}` where every action includes `node` (except `drop_column`) "
                    "and a concrete `evidence` string.\n\n"
                    + json.dumps(local_packet, ensure_ascii=False)
                ),
            },
        ]
        res = client.chat(messages=messages, max_tokens=3072, tag=f"local_only_{nid}")
        parsed, last_err = parse_json_with_retry(
            client=client,
            messages=messages,
            initial_content=res.content,
            max_tokens=3072,
            tag_prefix=f"local_only_{nid}_retry",
            validator=lambda obj, _nid=nid: validate_plan(obj, valid_nodes=[_nid]),
            retry_prompt_fn=lambda err, _nid=nid: (
                f"Validation error: {err}. Return ONLY valid JSON `{{\"actions\": [...]}}` for node `{_nid}`."
            ),
        )
        node_actions = (
            parsed["actions"]
            if parsed is not None
            else [{"action": "no_op", "node": nid, "evidence": f"parse fallback: {last_err}"}]
        )
        per_node_outputs[nid] = node_actions
        all_actions.extend(node_actions)

    return {
        "plan": {"diagnosis_summary": "Standalone local-only Node Agent decisions without cross-node Coordinator.", "actions": all_actions},
        "per_node_outputs": per_node_outputs,
        "coord_query_rounds": 0,
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "llm_usage": client.get_usage_summary(),
        "prompt_hashes": get_prompt_hashes(),
    }
