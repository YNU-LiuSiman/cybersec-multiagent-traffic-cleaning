"""Deterministic Remediation Plan Validator and Executor (Data Plane)."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Set, Tuple

import numpy as np
import pandas as pd

from .confident_learning import run_local_confident_learning
from .node_sandbox import NON_NEGATIVE_PHYSICAL_COLS

ALLOWED_ACTIONS: Set[str] = {
    "rename_columns", "drop_rows", "rescale", "drop_column",
    "local_cl_clean", "quarantine_node", "no_op",
}

ALLOWED_DROP_RULES: Set[str] = {"nan_or_negative_physical", "negative_physical", "nan_any"}

ACTION_EXECUTION_ORDER: Dict[str, int] = {
    "rename_columns": 1,
    "drop_rows": 2,
    "rescale": 3,
    "drop_column": 4,
    "local_cl_clean": 5,
    "quarantine_node": 6,
    "no_op": 7,
}


class PlanValidationError(ValueError):
    """Raised when an LLM remediation plan violates action whitelist or schema constraints."""


def validate_plan(plan: Dict[str, Any], valid_nodes: Sequence[str]) -> List[Dict[str, Any]]:
    """Validate Remediation Plan JSON against the strict action whitelist and parameter contract."""
    if not isinstance(plan, dict) or not isinstance(plan.get("actions"), list):
        raise PlanValidationError("Remediation plan must be a JSON object with an 'actions' list.")

    node_set = set(valid_nodes)
    validated: List[Dict[str, Any]] = []

    for idx, act in enumerate(plan["actions"]):
        if not isinstance(act, dict):
            raise PlanValidationError(f"Action #{idx} must be a dict.")
        atype = act.get("action")
        if atype not in ALLOWED_ACTIONS:
            raise PlanValidationError(f"Action #{idx} has disallowed action '{atype}'.")
        evidence = act.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            raise PlanValidationError(f"Action #{idx} ('{atype}') is missing non-empty 'evidence'.")

        if atype == "drop_column":
            col = act.get("col")
            if not isinstance(col, str) or not col.strip() or col in ("attack_cat", "label"):
                raise PlanValidationError(f"Action #{idx} (drop_column) invalid target column '{col}'.")
        elif act.get("node") not in node_set:
            raise PlanValidationError(f"Action #{idx} ('{atype}') references unknown node '{act.get('node')}'.")

        if atype == "rename_columns":
            mapping = act.get("mapping")
            if not isinstance(mapping, dict) or not mapping or any(
                not k.strip() or not v.strip() or v in ("attack_cat", "label")
                for k, v in mapping.items()
            ):
                raise PlanValidationError(f"Action #{idx} (rename_columns) invalid mapping.")
        elif atype == "rescale":
            cols, factor = act.get("cols"), act.get("factor")
            if not isinstance(cols, list) or not cols or not all(isinstance(c, str) for c in cols):
                raise PlanValidationError(f"Action #{idx} (rescale) requires non-empty string list 'cols'.")
            try:
                fval = float(factor)
            except (TypeError, ValueError) as exc:
                raise PlanValidationError(f"Action #{idx} (rescale) non-numeric factor '{factor}'.") from exc
            if not np.isfinite(fval) or fval <= 0:
                raise PlanValidationError(f"Action #{idx} (rescale) factor must be finite > 0, got {fval}.")
        elif atype == "drop_rows":
            if act.get("rule", "nan_or_negative_physical") not in ALLOWED_DROP_RULES:
                raise PlanValidationError(f"Action #{idx} (drop_rows) invalid rule '{act.get('rule')}'.")
        elif atype == "local_cl_clean":
            exempt = act.get("exempt_classes", [])
            if not isinstance(exempt, list) or not all(isinstance(c, str) for c in exempt):
                raise PlanValidationError(f"Action #{idx} (local_cl_clean) 'exempt_classes' must be list[str].")

        validated.append(dict(act))

    return validated


def execute_remediation_plan(
    nodes: Dict[str, pd.DataFrame],
    plan: Dict[str, Any],
    disable_rare_exempt: bool = False,
    *, on_event=None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Deterministically execute a validated remediation plan and return (merged_df, audit)."""
    validated = validate_plan(plan, valid_nodes=list(nodes.keys()))
    work = {nid: df.copy().reset_index(drop=True) for nid, df in nodes.items()}
    orig_pos = {nid: np.arange(len(work[nid]), dtype=int) for nid in work}

    quarantined: Set[str] = set()
    audit_steps: List[Dict[str, Any]] = []
    cl_flagged_indices: Dict[str, List[int]] = {}

    ordered = sorted(enumerate(validated), key=lambda pair: (ACTION_EXECUTION_ORDER[pair[1]["action"]], pair[0]))

    if on_event:
        on_event("accepted", count=len(ordered))
    for _, act in ordered:
        atype = act["action"]
        if on_event:
            on_event("apply", action=atype, node=act.get("node"), index=len(audit_steps)+1)

        if atype == "rename_columns":
            nid = act["node"]
            df = work[nid]
            mapping = {k: v for k, v in act["mapping"].items() if k in df.columns and v not in df.columns}
            work[nid] = df.rename(columns=mapping)
            audit_steps.append({"action": atype, "node": nid, "applied_mapping": mapping, "evidence": act["evidence"]})

        elif atype == "drop_rows":
            nid, rule = act["node"], act.get("rule", "nan_or_negative_physical")
            df = work[nid]
            bad = pd.Series(False, index=df.index)
            if rule in ("nan_or_negative_physical", "nan_any"):
                bad |= df.isna().any(axis=1)
            if rule in ("nan_or_negative_physical", "negative_physical"):
                for c in NON_NEGATIVE_PHYSICAL_COLS:
                    if c in df.columns:
                        bad |= pd.to_numeric(df[c], errors="coerce") < 0
            n_before = len(df)
            keep_mask = (~bad).to_numpy(dtype=bool)
            work[nid] = df.loc[keep_mask].reset_index(drop=True)
            orig_pos[nid] = orig_pos[nid][keep_mask]
            audit_steps.append({
                "action": atype, "node": nid, "rule": rule,
                "rows_removed": int(n_before - len(work[nid])),
                "rows_remaining": int(len(work[nid])), "evidence": act["evidence"],
            })

        elif atype == "rescale":
            nid, factor = act["node"], float(act["factor"])
            df = work[nid]
            applied_cols = []
            for c in act["cols"]:
                if c in df.columns:
                    df[c] = pd.to_numeric(df[c], errors="coerce") * factor
                    applied_cols.append(c)
            audit_steps.append({"action": atype, "node": nid, "cols": applied_cols, "factor": factor, "evidence": act["evidence"]})

        elif atype == "drop_column":
            col = act["col"]
            dropped_from = []
            for nid in sorted(work.keys()):
                if col in work[nid].columns:
                    work[nid] = work[nid].drop(columns=[col])
                    dropped_from.append(nid)
            audit_steps.append({"action": atype, "col": col, "dropped_from_nodes": dropped_from, "evidence": act["evidence"]})

        elif atype == "local_cl_clean":
            nid = act["node"]
            if nid in quarantined:
                continue
            df = work[nid]
            exempt = set() if disable_rare_exempt else set(act.get("exempt_classes", []))
            flagged_local_pos, cl_stats = run_local_confident_learning(df, exempt_classes=exempt, exclude_cols={"attack_cat", "label"})
            cl_flagged_indices[nid] = [int(orig_pos[nid][i]) for i in flagged_local_pos]
            keep_mask = np.ones(len(df), dtype=bool)
            if flagged_local_pos:
                keep_mask[flagged_local_pos] = False
            work[nid] = df.loc[keep_mask].reset_index(drop=True)
            orig_pos[nid] = orig_pos[nid][keep_mask]
            audit_steps.append({
                "action": atype, "node": nid, "exempt_classes": sorted(exempt),
                "disable_rare_exempt": bool(disable_rare_exempt),
                "rows_removed": int(len(flagged_local_pos)), "rows_remaining": int(len(work[nid])),
                "cl_stats": cl_stats, "evidence": act["evidence"],
            })

        elif atype == "quarantine_node":
            nid = act["node"]
            quarantined.add(nid)
            audit_steps.append({"action": atype, "node": nid, "rows_excluded": int(len(work[nid])), "evidence": act["evidence"]})

        elif atype == "no_op":
            audit_steps.append({"action": atype, "node": act["node"], "evidence": act["evidence"]})

        if on_event:
            on_event("applied", outcome=audit_steps[-1].copy(), index=len(audit_steps))
    if on_event:
        on_event("merge")
    active_dfs = [work[nid] for nid in sorted(work.keys()) if nid not in quarantined]
    if not active_dfs:
        raise RuntimeError("All nodes were quarantined; cannot merge empty training set.")

    merged = pd.concat(active_dfs, ignore_index=True)
    return merged, {
        "n_actions_executed": len(audit_steps),
        "quarantined_nodes": sorted(quarantined),
        "per_node_final_rows": {nid: (0 if nid in quarantined else int(len(work[nid]))) for nid in sorted(work.keys())},
        "merged_rows": int(len(merged)),
        "merged_cols": int(len(merged.columns)),
        "cl_flagged_indices": cl_flagged_indices,
        "steps": audit_steps,
    }
