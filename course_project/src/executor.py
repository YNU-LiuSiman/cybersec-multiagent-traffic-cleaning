"""确定性治理方案执行器（对应架构图模块 E：数据平面本地修复与审计）。

硬隔离规则 #2：
- 大模型智能体绝不直接修改任何 DataFrame，只能输出结构化的 JSON 治理方案（Remediation Plan）；
- 所有数据修复操作必须先通过严格的动作白名单校验，再按固定阶段顺序在本地确定性地执行，并全程记录审计日志。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

from .tools_node import NON_NEGATIVE_PHYSICAL_COLS, run_local_confident_learning

# 允许执行的治理动作白名单（任何不在白名单内的动作都会被 validate_plan 直接拦截）
ALLOWED_ACTIONS: Set[str] = {
    "rename_columns",
    "drop_rows",
    "rescale",
    "drop_column",
    "local_cl_clean",
    "quarantine_node",
    "no_op",
}

# drop_rows 动作允许的删行规则白名单
ALLOWED_DROP_RULES: Set[str] = {
    "nan_or_negative_physical",
    "negative_physical",
    "nan_any",
}

# 确定性执行顺序：先对齐列名 -> 再删脏行 -> 再做量纲缩放 -> 删除泄漏列 -> 本地标签清洗 -> 隔离/空操作
# （保证即使 LLM 输出的动作顺序不同，执行结果也完全可复现）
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
    """当 JSON 治理方案违反执行器 Schema 规范或动作白名单时抛出的校验异常。"""


def validate_plan(plan: Dict[str, Any], valid_nodes: Sequence[str]) -> List[Dict[str, Any]]:
    """对照执行器动作白名单与参数约束，严格校验 JSON 治理方案的合法性。"""
    if not isinstance(plan, dict):
        raise PlanValidationError("Remediation plan must be a JSON object.")
    actions = plan.get("actions")
    if not isinstance(actions, list):
        raise PlanValidationError("Remediation plan must contain an 'actions' list.")

    node_set = set(valid_nodes)
    validated: List[Dict[str, Any]] = []

    # 逐条校验动作：必须包含合法的 action 类型、非空 evidence 证据、合规的目标节点与参数
    for idx, act in enumerate(actions):
        if not isinstance(act, dict):
            raise PlanValidationError(f"Action #{idx} must be a dict.")
        atype = act.get("action")
        if atype not in ALLOWED_ACTIONS:
            raise PlanValidationError(
                f"Action #{idx} has disallowed action '{atype}'. Allowed: {sorted(ALLOWED_ACTIONS)}"
            )
        evidence = act.get("evidence")
        if not evidence or (isinstance(evidence, str) and not evidence.strip()):
            raise PlanValidationError(f"Action #{idx} ('{atype}') is missing required 'evidence'.")

        if atype == "drop_column":
            col = act.get("col")
            if not isinstance(col, str) or not col.strip():
                raise PlanValidationError(f"Action #{idx} (drop_column) requires non-empty string 'col'.")
            if col in ("attack_cat", "label"):
                raise PlanValidationError(f"Action #{idx} cannot drop label column '{col}'.")
        else:
            node = act.get("node")
            if node not in node_set:
                raise PlanValidationError(
                    f"Action #{idx} ('{atype}') references unknown node '{node}'. Valid: {sorted(node_set)}"
                )

        # 校验 rename_columns 参数：必须是非空字典，且禁止重命名覆盖标签列
        if atype == "rename_columns":
            mapping = act.get("mapping")
            if not isinstance(mapping, dict) or not mapping:
                raise PlanValidationError(f"Action #{idx} (rename_columns) requires non-empty dict 'mapping'.")
            for k, v in mapping.items():
                if not isinstance(k, str) or not isinstance(v, str) or not k.strip() or not v.strip():
                    raise PlanValidationError(f"Action #{idx} (rename_columns) invalid pair {k}->{v}.")
                if v in ("attack_cat", "label"):
                    raise PlanValidationError(f"Action #{idx} cannot rename into label column '{v}'.")

        # 校验 rescale 参数：cols 必须为非空列名列表，factor 必须为有限正数
        elif atype == "rescale":
            cols = act.get("cols")
            factor = act.get("factor")
            if not isinstance(cols, list) or not cols or not all(isinstance(c, str) for c in cols):
                raise PlanValidationError(f"Action #{idx} (rescale) requires non-empty list of column strings 'cols'.")
            try:
                fval = float(factor)
            except (TypeError, ValueError) as exc:
                raise PlanValidationError(f"Action #{idx} (rescale) has non-numeric factor '{factor}'.") from exc
            if not np.isfinite(fval) or fval <= 0:
                raise PlanValidationError(f"Action #{idx} (rescale) factor must be finite > 0, got {fval}.")

        # 校验 drop_rows 参数：rule 必须在允许的删行规则白名单内
        elif atype == "drop_rows":
            rule = act.get("rule", "nan_or_negative_physical")
            if rule not in ALLOWED_DROP_RULES:
                raise PlanValidationError(
                    f"Action #{idx} (drop_rows) invalid rule '{rule}'. Allowed: {sorted(ALLOWED_DROP_RULES)}"
                )

        # 校验 local_cl_clean 参数：exempt_classes 必须为字符串列表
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
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """确定性地执行已通过白名单校验的治理方案，返回 (治理后合并训练表, 完整审计日志)。"""
    validated = validate_plan(plan, valid_nodes=list(nodes.keys()))

    # 复制各节点数据并记录原始行号 orig_pos，以便删行/清洗后仍能精确对齐真值表审计噪声 F1
    work: Dict[str, pd.DataFrame] = {}
    orig_pos: Dict[str, np.ndarray] = {}
    for nid, df in nodes.items():
        work[nid] = df.copy().reset_index(drop=True)
        orig_pos[nid] = np.arange(len(work[nid]), dtype=int)

    quarantined: Set[str] = set()
    audit_steps: List[Dict[str, Any]] = []
    cl_flagged_indices: Dict[str, List[int]] = {}

    # 按预设阶段顺序（ACTION_EXECUTION_ORDER）排序后依次执行治理动作
    ordered = sorted(
        enumerate(validated),
        key=lambda pair: (ACTION_EXECUTION_ORDER[pair[1]["action"]], pair[0]),
    )

    for _, act in ordered:
        atype = act["action"]

        # 1. 重命名语义别名列（仅当原列存在且目标标准列尚不存在时执行）
        if atype == "rename_columns":
            nid = act["node"]
            df = work[nid]
            mapping = {
                k: v for k, v in act["mapping"].items()
                if k in df.columns and v not in df.columns
            }
            work[nid] = df.rename(columns=mapping)
            audit_steps.append({
                "action": atype,
                "node": nid,
                "applied_mapping": mapping,
                "evidence": act["evidence"],
            })

        # 2. 剔除含 NaN 或非负物理列出现负值的损坏行，并同步更新 orig_pos 行号映射
        elif atype == "drop_rows":
            nid = act["node"]
            rule = act.get("rule", "nan_or_negative_physical")
            df = work[nid]
            bad = pd.Series(False, index=df.index)
            if rule in ("nan_or_negative_physical", "nan_any"):
                bad = bad | df.isna().any(axis=1)
            if rule in ("nan_or_negative_physical", "negative_physical"):
                for c in NON_NEGATIVE_PHYSICAL_COLS:
                    if c in df.columns:
                        vals = pd.to_numeric(df[c], errors="coerce")
                        bad = bad | (vals < 0)
            n_before = len(df)
            keep_mask = (~bad).to_numpy(dtype=bool)
            work[nid] = df.loc[keep_mask].reset_index(drop=True)
            orig_pos[nid] = orig_pos[nid][keep_mask]
            audit_steps.append({
                "action": atype,
                "node": nid,
                "rule": rule,
                "rows_removed": int(n_before - len(work[nid])),
                "rows_remaining": int(len(work[nid])),
                "evidence": act["evidence"],
            })

        # 3. 单位/量纲还原：将指定列乘以恢复因子 factor
        elif atype == "rescale":
            nid = act["node"]
            factor = float(act["factor"])
            df = work[nid]
            applied_cols = []
            for c in act["cols"]:
                if c in df.columns:
                    df[c] = pd.to_numeric(df[c], errors="coerce") * factor
                    applied_cols.append(c)
            work[nid] = df
            audit_steps.append({
                "action": atype,
                "node": nid,
                "cols": applied_cols,
                "factor": factor,
                "evidence": act["evidence"],
            })

        # 4. 全局删除伪快捷（Shortcut / 泄漏）列：从所有节点表中移除该列以保证特征空间一致
        elif atype == "drop_column":
            col = act["col"]
            dropped_from = []
            for nid in sorted(work.keys()):
                if col in work[nid].columns:
                    work[nid] = work[nid].drop(columns=[col])
                    dropped_from.append(nid)
            audit_steps.append({
                "action": atype,
                "col": col,
                "dropped_from_nodes": dropped_from,
                "evidence": act["evidence"],
            })

        # 5. 本地自信学习（Confident Learning）去噪：在节点本地执行并剔除疑似错标样本（默认豁免罕见攻击类）
        elif atype == "local_cl_clean":
            nid = act["node"]
            if nid in quarantined:
                continue
            df = work[nid]
            exempt = set() if disable_rare_exempt else set(act.get("exempt_classes", []))
            flagged_local_pos, cl_stats = run_local_confident_learning(
                df=df,
                exempt_classes=exempt,
                exclude_cols={"attack_cat", "label"},
            )
            # 将本地删行后的相对位置索引映射回初始行号，供评测模块计算样本级噪声 F1
            mapped_orig = [int(orig_pos[nid][i]) for i in flagged_local_pos]
            cl_flagged_indices[nid] = mapped_orig

            keep_mask = np.ones(len(df), dtype=bool)
            if flagged_local_pos:
                keep_mask[flagged_local_pos] = False
            work[nid] = df.loc[keep_mask].reset_index(drop=True)
            orig_pos[nid] = orig_pos[nid][keep_mask]
            audit_steps.append({
                "action": atype,
                "node": nid,
                "exempt_classes": sorted(exempt),
                "disable_rare_exempt": bool(disable_rare_exempt),
                "rows_removed": int(len(flagged_local_pos)),
                "rows_remaining": int(len(work[nid])),
                "cl_stats": cl_stats,
                "evidence": act["evidence"],
            })

        # 6. 隔离节点（严重不可修复时整节点剔除）与 7. 空操作（健康节点/Non-IID 正常节点）
        elif atype == "quarantine_node":
            nid = act["node"]
            quarantined.add(nid)
            audit_steps.append({
                "action": atype,
                "node": nid,
                "rows_excluded": int(len(work[nid])),
                "evidence": act["evidence"],
            })

        elif atype == "no_op":
            nid = act["node"]
            audit_steps.append({
                "action": atype,
                "node": nid,
                "evidence": act["evidence"],
            })

    # 合并所有未被隔离节点的治理后数据表，生成最终用于下游训练的 merged_df 与完整审计日志
    active_dfs = [work[nid] for nid in sorted(work.keys()) if nid not in quarantined]
    if not active_dfs:
        raise RuntimeError("All nodes were quarantined; cannot merge empty training set.")

    merged = pd.concat(active_dfs, ignore_index=True)
    audit = {
        "n_actions_executed": len(audit_steps),
        "quarantined_nodes": sorted(quarantined),
        "per_node_final_rows": {nid: (0 if nid in quarantined else int(len(work[nid]))) for nid in sorted(work.keys())},
        "merged_rows": int(len(merged)),
        "merged_cols": int(len(merged.columns)),
        "cl_flagged_indices": cl_flagged_indices,
        "steps": audit_steps,
    }
    return merged, audit
