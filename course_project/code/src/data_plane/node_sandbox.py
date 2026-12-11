"""Isolated single-node diagnostic sandbox (Data Plane)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
from sklearn.feature_selection import mutual_info_classif

from .confident_learning import run_local_confident_learning
from .infra import InfraReport, UNSW_CANONICAL_COLS, UNSW_CATEGORICAL_COLS
from .isolation import assert_summary_safe

NON_NEGATIVE_PHYSICAL_COLS = (
    "dur", "spkts", "dpkts", "sbytes", "dbytes",
    "rate", "sload", "dload", "smean", "dmean",
)

KEY_QUANTILE_COLS = (
    "dur", "spkts", "dpkts", "sbytes", "dbytes",
    "rate", "sload", "dload", "smean", "dmean",
    "sinpkt", "dinpkt", "sjit", "djit", "tcprtt",
    "synack", "ackdat", "response_body_len",
    "ct_src_dport_ltm", "ct_dst_sport_ltm",
)


def _safe_float(v: Any, ndigits: int = 6) -> Optional[float]:
    if v is None or pd.isna(v) or np.isinf(v):
        return None
    return round(float(v), ndigits)


def _compute_col_quantiles(series: pd.Series) -> Dict[str, Optional[float]]:
    s = pd.to_numeric(series, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if len(s) == 0:
        return {"p10": None, "p25": None, "p50": None, "p75": None, "p90": None, "p50_pos": None, "zero_frac": None}
    arr = s.to_numpy(dtype=np.float64)
    pos = arr[arr > 0]
    return {
        "p10": _safe_float(np.percentile(arr, 10)),
        "p25": _safe_float(np.percentile(arr, 25)),
        "p50": _safe_float(np.percentile(arr, 50)),
        "p75": _safe_float(np.percentile(arr, 75)),
        "p90": _safe_float(np.percentile(arr, 90)),
        "p50_pos": _safe_float(np.median(pos)) if len(pos) > 0 else 0.0,
        "zero_frac": _safe_float(float((arr == 0).mean()), 4),
    }


class NodeSandbox:
    """Strictly isolated per-node sandbox exposing only whitelisted summary probes."""

    ALLOWED_TOOLS = (
        "schema_profile",
        "quantile_profile",
        "conservation_check",
        "label_histogram",
        "feature_label_mi",
        "confident_learning",
        "row_health",
    )

    def __init__(
        self,
        node_id: str,
        df: pd.DataFrame,
        infra_report: Optional[InfraReport] = None,
        canonical_cols: Sequence[str] = UNSW_CANONICAL_COLS,
    ) -> None:
        self.node_id = node_id
        self._df = df.copy()
        self._infra_report = infra_report
        self._canonical_cols = list(canonical_cols)
        self._last_cl_flagged_indices: List[int] = []

    def call_tool(self, tool_name: str, **kwargs: Any) -> Dict[str, Any]:
        """Dispatch a whitelisted node tool and enforce summary-only boundary check."""
        if tool_name not in self.ALLOWED_TOOLS:
            raise ValueError(f"Unknown or disallowed node tool: {tool_name}")
        result = getattr(self, tool_name)(**kwargs)
        assert_summary_safe(result)
        return result

    def schema_profile(self) -> Dict[str, Any]:
        df = self._df
        cols = list(df.columns)
        canon_set = set(self._canonical_cols)
        unmapped = [c for c in cols if c not in canon_set]
        normal_df = df[df["attack_cat"].astype(str) == "Normal"] if "attack_cat" in df.columns else df
        return {
            "tool": "schema_profile",
            "node_id": self.node_id,
            "n_rows": int(len(df)),
            "n_cols": int(len(cols)),
            "columns": cols,
            "dtypes": {c: str(df[c].dtype) for c in cols},
            "missing_rate_nonzero": {c: round(float(df[c].isna().mean()), 5) for c in cols if df[c].isna().any()},
            "unmapped_columns": unmapped,
            "missing_canonical": [c for c in self._canonical_cols if c not in cols],
            "unmapped_profiles": {c: _compute_col_quantiles(normal_df[c]) for c in unmapped},
        }

    def quantile_profile(self, cols: Optional[Sequence[str]] = None, label_filter: str = "Normal") -> Dict[str, Any]:
        df = self._df
        if label_filter and label_filter.upper() != "ALL" and "attack_cat" in df.columns:
            sub = df[df["attack_cat"].astype(str) == label_filter]
        else:
            sub = df

        if cols is None:
            canon_set = set(self._canonical_cols)
            target_cols = [c for c in KEY_QUANTILE_COLS if c in sub.columns]
            target_cols.extend(
                c for c in sub.columns
                if c not in canon_set and c not in target_cols and pd.api.types.is_numeric_dtype(sub[c])
            )
        else:
            target_cols = [c for c in cols if c in sub.columns]

        return {
            "tool": "quantile_profile",
            "node_id": self.node_id,
            "label_filter": label_filter,
            "n_rows_filtered": int(len(sub)),
            "quantiles": {c: _compute_col_quantiles(sub[c]) for c in target_cols},
        }

    def conservation_check(self) -> Dict[str, Any]:
        df = self._df
        specs = [
            ("sbytes_eq_spkts_x_smean", ("sbytes", "spkts", "smean"), lambda d: d["sbytes"], lambda d: d["spkts"] * d["smean"], 0.05, "primary"),
            ("dbytes_eq_dpkts_x_dmean", ("dbytes", "dpkts", "dmean"), lambda d: d["dbytes"], lambda d: d["dpkts"] * d["dmean"], 0.05, "primary"),
            ("sload_approx_sbytes_x8_div_dur", ("sload", "sbytes", "dur"), lambda d: d["sload"], lambda d: d["sbytes"] * 8.0 / np.where(d["dur"] > 0, d["dur"], np.nan), 0.50, "auxiliary_order_of_magnitude"),
            ("dload_approx_dbytes_x8_div_dur", ("dload", "dbytes", "dur"), lambda d: d["dload"], lambda d: d["dbytes"] * 8.0 / np.where(d["dur"] > 0, d["dur"], np.nan), 0.50, "auxiliary_order_of_magnitude"),
        ]
        laws: Dict[str, Any] = {}
        for name, req_cols, lhs_fn, rhs_fn, tol, role in specs:
            missing = [c for c in req_cols if c not in df.columns]
            if missing:
                laws[name] = {"status": "missing_columns", "missing": missing, "role": role}
                continue
            num = {c: pd.to_numeric(df[c], errors="coerce").to_numpy(dtype=np.float64) for c in req_cols}
            lhs, rhs = lhs_fn(num), rhs_fn(num)
            valid = np.isfinite(lhs) & np.isfinite(rhs) & (lhs > 0) & (rhs > 0)
            if "dur" in req_cols:
                valid &= num["dur"] > 0.001
            n_val = int(valid.sum())
            if n_val < 20:
                laws[name] = {"status": "insufficient_rows", "n_checked": n_val, "role": role}
                continue
            l_v, r_v = lhs[valid], rhs[valid]
            rel_err = np.abs(l_v - r_v) / np.maximum(r_v, 1e-12)
            ratios = l_v / np.maximum(r_v, 1e-12)
            laws[name] = {
                "status": "ok",
                "role": role,
                "tolerance": tol,
                "n_checked": n_val,
                "median_rel_err": _safe_float(np.median(rel_err), 4),
                "p90_rel_err": _safe_float(np.percentile(rel_err, 90), 4),
                "violation_rate": _safe_float(float((rel_err > tol).mean()), 4),
                "median_ratio_lhs_over_rhs": _safe_float(np.median(ratios), 6),
            }
        return {"tool": "conservation_check", "node_id": self.node_id, "laws": laws}

    def label_histogram(self) -> Dict[str, Any]:
        df = self._df
        vc = df["attack_cat"].astype(str).value_counts()
        total = max(1, len(df))
        counts = {str(k): int(v) for k, v in vc.items()}
        return {
            "tool": "label_histogram",
            "node_id": self.node_id,
            "n_rows": int(len(df)),
            "class_counts": counts,
            "class_fractions": {str(k): round(float(v / total), 5) for k, v in vc.items()},
            "binary_attack_rate": round(float(1.0 - counts.get("Normal", 0) / total), 5),
        }

    def feature_label_mi(self, cols: Optional[Sequence[str]] = None, sample_size: int = 8000) -> Dict[str, Any]:
        df = self._df
        drop_cols = {"attack_cat", "label"} | (UNSW_CATEGORICAL_COLS - {"attack_cat"})
        feat_cols = (
            [c for c in df.columns if c not in drop_cols and pd.api.types.is_numeric_dtype(df[c])]
            if cols is None
            else [c for c in cols if c in df.columns and c not in drop_cols]
        )
        rng = np.random.default_rng(42)
        sub = df.iloc[rng.choice(len(df), size=sample_size, replace=False)] if len(df) > sample_size else df

        y_codes = pd.Categorical(sub["attack_cat"].astype(str)).codes
        probs = np.bincount(y_codes) / max(1, len(y_codes))
        probs = probs[probs > 0]
        h_y = float(-np.sum(probs * np.log(probs)))

        X_num = sub[feat_cols].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
        X_num = X_num.fillna(X_num.median()).fillna(0.0)
        mi_vals = mutual_info_classif(X_num.to_numpy(dtype=np.float64), y_codes, discrete_features=False, random_state=42)

        mi_scores = {c: round(float(v), 5) for c, v in zip(feat_cols, mi_vals)}
        mi_norm = {c: round(float(v / max(h_y, 1e-6)), 5) for c, v in zip(feat_cols, mi_vals)}
        top_feats = sorted(mi_norm.items(), key=lambda kv: kv[1], reverse=True)[:10]
        return {
            "tool": "feature_label_mi",
            "node_id": self.node_id,
            "label_entropy_nats": round(h_y, 5),
            "mi_scores": mi_scores,
            "mi_normalized": mi_norm,
            "top_mi_features": [{"col": k, "mi_norm": v, "mi": mi_scores[k]} for k, v in top_feats],
        }

    def confident_learning(
        self,
        exempt_classes: Optional[Sequence[str]] = None,
        exclude_cols: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        exempt_set = set(exempt_classes or [])
        excl_set = set(exclude_cols or []) | {"attack_cat", "label"}
        flagged_idx, stats = run_local_confident_learning(self._df, exempt_classes=exempt_set, exclude_cols=excl_set)
        self._last_cl_flagged_indices = flagged_idx
        return {
            "tool": "confident_learning",
            "node_id": self.node_id,
            "exempt_classes": sorted(exempt_set),
            "excluded_cols": sorted(set(exclude_cols or [])),
            **stats,
        }

    def row_health(self) -> Dict[str, Any]:
        df = self._df
        nan_mask = df.isna().any(axis=1)
        neg_mask = pd.Series(False, index=df.index)
        offending: Dict[str, int] = {f"{c}:nan": int(df[c].isna().sum()) for c in df.columns if df[c].isna().any()}

        for c in NON_NEGATIVE_PHYSICAL_COLS:
            if c in df.columns:
                m = pd.to_numeric(df[c], errors="coerce") < 0
                cnt = int(m.sum())
                if cnt > 0:
                    offending[f"{c}:negative"] = cnt
                    neg_mask |= m

        tot_bad = int((nan_mask | neg_mask).sum())
        return {
            "tool": "row_health",
            "node_id": self.node_id,
            "n_rows": int(len(df)),
            "bad_header_rows_removed": int(self._infra_report.bad_header_rows) if self._infra_report else 0,
            "inf_cells_replaced": int(self._infra_report.inf_cells) if self._infra_report else 0,
            "rows_with_nan": int(nan_mask.sum()),
            "rows_with_negative_physical": int(neg_mask.sum()),
            "total_corrupted_rows": tot_bad,
            "corrupted_row_rate": round(float(tot_bad / max(1, len(df))), 5),
            "offending_columns": offending,
        }
