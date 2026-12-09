"""Shared OpenAI tool-schema registry and agent execution loop helpers.

Keeping tool schemas and the generic tool-call / JSON-retry loop here keeps `agents.py`
focused purely on the high-level multi-agent orchestration logic.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional, Tuple

from .llm_client import LLMClient, extract_json_object
from .tools_node import NodeSandbox


def get_node_tool_schemas(default_label_filter: str = "Normal") -> List[Dict[str, Any]]:
    """Build OpenAI function-calling schemas for the 7 isolated node diagnostic tools."""
    return [
        {
            "type": "function",
            "function": {
                "name": "schema_profile",
                "description": "Inspect node columns, dtypes, missing rates, unmapped columns, and missing canonical columns.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "quantile_profile",
                "description": f"Compute numeric feature quantiles (default label_filter='{default_label_filter}').",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "label_filter": {
                            "type": "string",
                            "description": "Class filter for anchor quantiles (e.g. 'Normal' or 'ALL').",
                        }
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "conservation_check",
                "description": "Check physical flow conservation laws (bytes vs pkts*mean, load vs bytes*8/dur).",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "label_histogram",
                "description": "Compute local class counts, fractions, and binary attack rate.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "feature_label_mi",
                "description": "Compute normalized mutual information between each numeric feature and the target label.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "row_health",
                "description": "Inspect counts of NaN rows, negative physical quantities, and infra-repaired header/Inf rows.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "confident_learning",
                "description": "Run local 3-fold CV Confident Learning label noise audit (flagged indices stay strictly local).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "exempt_classes": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Classes exempted from flagging.",
                        },
                        "exclude_cols": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Columns to exclude during CV (e.g. suspected shortcut columns).",
                        },
                    },
                },
            },
        },
    ]


def get_coord_tool_schemas(node_ids: List[str]) -> List[Dict[str, Any]]:
    """Build the OpenAI function-calling schema for Coordinator's `query_node` tool."""
    return [
        {
            "type": "function",
            "function": {
                "name": "query_node",
                "description": (
                    "Dispatch a read-only diagnostic tool call to one isolated node and receive its "
                    "whitelisted statistical summary (zero raw rows). Ideal for running "
                    "confident_learning with exclude_cols (suspected shortcut) and exempt_classes (globally rare classes)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "node": {
                            "type": "string",
                            "enum": node_ids,
                            "description": "Target node identifier.",
                        },
                        "tool": {
                            "type": "string",
                            "enum": list(NodeSandbox.ALLOWED_TOOLS),
                            "description": "Whitelisted node diagnostic tool name.",
                        },
                        "args": {
                            "type": "object",
                            "description": "Optional keyword arguments for the node tool (e.g. exempt_classes, exclude_cols, label_filter).",
                        },
                    },
                    "required": ["node", "tool"],
                },
            },
        }
    ]


def safe_parse_args(raw_args: Any) -> Dict[str, Any]:
    """Safely parse tool-call JSON arguments without crashing on malformed strings."""
    if not raw_args:
        return {}
    if isinstance(raw_args, dict):
        return dict(raw_args)
    try:
        return json.loads(raw_args)
    except json.JSONDecodeError:
        return {}


def run_tool_loop(
    client: LLMClient,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    dispatcher: Callable[[str, Dict[str, Any], int], Dict[str, Any]],
    max_rounds: int,
    max_tokens: int,
    tag_prefix: str,
    final_prompt: str,
) -> Tuple[str, int]:
    """Execute a multi-round LLM tool-calling loop until the model emits final text."""
    rounds_used = 0
    for rnd in range(max_rounds):
        res = client.chat(
            messages=messages,
            tools=tools,
            tool_choice="auto",
            max_tokens=max_tokens,
            tag=f"{tag_prefix}_r{rnd}",
        )
        if not res.tool_calls:
            return res.content, rounds_used

        rounds_used += 1
        messages.append(
            {
                "role": "assistant",
                "content": res.content or "",
                "tool_calls": res.tool_calls,
            }
        )
        for tc in res.tool_calls:
            fn_name = tc["function"]["name"]
            fn_args = safe_parse_args(tc["function"].get("arguments"))
            try:
                out = dispatcher(fn_name, fn_args, rounds_used)
            except Exception as exc:
                out = {"error": str(exc)}
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "name": fn_name,
                    "content": json.dumps(out, ensure_ascii=False),
                }
            )

    messages.append({"role": "user", "content": final_prompt})
    res = client.chat(messages=messages, max_tokens=max_tokens, tag=f"{tag_prefix}_final")
    return res.content, rounds_used


def parse_json_with_retry(
    client: LLMClient,
    messages: List[Dict[str, Any]],
    initial_content: str,
    max_tokens: int,
    tag_prefix: str,
    validator: Optional[Callable[[Dict[str, Any]], None]] = None,
    retry_prompt_fn: Optional[Callable[[str], str]] = None,
    max_attempts: int = 3,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Parse (and optionally validate) an LLM JSON response, retrying with feedback on failure."""
    content = initial_content
    last_err = ""
    for attempt in range(max_attempts):
        try:
            obj = extract_json_object(content)
            if validator is not None:
                validator(obj)
            return obj, ""
        except Exception as exc:
            last_err = str(exc)
            if attempt + 1 >= max_attempts:
                break
            client.json_retries += 1
            prompt = (
                retry_prompt_fn(last_err)
                if retry_prompt_fn is not None
                else f"Your response was not valid JSON ({last_err}). Reply ONLY with a single concise valid JSON object."
            )
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": prompt})
            res = client.chat(messages=messages, max_tokens=max_tokens, tag=f"{tag_prefix}_{attempt + 1}")
            content = res.content
    return None, last_err
