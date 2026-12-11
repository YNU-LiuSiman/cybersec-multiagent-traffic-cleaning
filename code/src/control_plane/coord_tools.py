"""Coordinator cross-node summary analytics (strictly zero raw-row access)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from ..data_plane.isolation import assert_summary_safe
from ..data_plane.node_sandbox import NodeSandbox


class CoordinatorToolkit:
    """Stateless cross-node comparison toolkit operating solely on whitelisted node summaries."""

    def __init__(self, node_sandboxes: Dict[str, NodeSandbox]) -> None:
        self._node_ids = sorted(node_sandboxes.keys())
        self._dispatch = {nid: sb.call_tool for nid, sb in node_sandboxes.items()}

    def query_node(self, node: str, tool: str, args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Dispatch a whitelisted read-only diagnostic probe to one node and validate the summary."""
        if node not in self._dispatch:
            return {"error": f"Unknown node '{node}'. Valid nodes: {self._node_ids}"}
        res = self._dispatch[node](tool, **dict(args or {}))
        assert_summary_safe(res)
        return res

    @staticmethod
    def compare_anchor_quantiles(
        quantile_summaries: Dict[str, Dict[str, Any]],
        schema_summaries: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Compare cross-node Benign-anchor quantiles to spot unit shifts and unmapped alias candidates."""
        node_ids = sorted(quantile_summaries.keys())
        col_nodes: Dict[str, Dict[str, float]] = {}

        for nid in node_ids:
            for col, stats in quantile_summaries[nid].get("quantiles", {}).items():
                p50, p50_pos = stats.get("p50"), stats.get("p50_pos")
                rep_val = p50 if (p50 is not None and p50 > 0) else p50_pos
                if rep_val is not None and rep_val > 0:
                    col_nodes.setdefault(col, {})[nid] = float(rep_val)

        flagged_shifts: Dict[str, Any] = {}
        overview_max_log10: Dict[str, float] = {}

        for col, nvals in sorted(col_nodes.items()):
            if len(nvals) < 2:
                continue
            ref = float(np.median(list(nvals.values())))
            if ref <= 0:
                continue
            per_node: Dict[str, Any] = {}
            max_abs = 0.0
            for nid, v in sorted(nvals.items()):
                ratio = v / ref
                l10 = math.log10(max(ratio, 1e-12))
                max_abs = max(max_abs, abs(l10))
                per_node[nid] = {"val": round(v, 4), "ratio_to_ref": round(ratio, 5), "log10_ratio": round(l10, 4)}
            overview_max_log10[col] = round(max_abs, 4)
            if max_abs >= 0.35:
                flagged_shifts[col] = {"ref_median": round(ref, 4), "max_abs_log10": round(max_abs, 4), "per_node": per_node}

        alias_hints: Dict[str, Any] = {}
        if schema_summaries:
            for nid, sp in sorted(schema_summaries.items()):
                unmapped = sp.get("unmapped_columns", [])
                missing_canon = sp.get("missing_canonical", [])
                if not unmapped or not missing_canon:
                    continue
                unmapped_profs = sp.get("unmapped_profiles", {})
                missing_refs = {}
                for mc in missing_canon:
                    peer_qs = [
                        quantile_summaries[oid].get("quantiles", {}).get(mc, {})
                        for oid in node_ids if oid != nid
                    ]
                    p50s = [q["p50"] for q in peer_qs if q.get("p50") is not None]
                    p90s = [q["p90"] for q in peer_qs if q.get("p90") is not None]
                    zs = [q["zero_frac"] for q in peer_qs if q.get("zero_frac") is not None]
                    missing_refs[mc] = {
                        "ref_p50": round(float(np.median(p50s)), 6) if p50s else None,
                        "ref_p90": round(float(np.median(p90s)), 6) if p90s else None,
                        "ref_zero_frac": round(float(np.median(zs)), 4) if zs else None,
                    }
                alias_hints[nid] = {
                    "unmapped_columns": {u: unmapped_profs.get(u, {}) for u in unmapped},
                    "missing_canonical_refs": missing_refs,
                }

        return {
            "label_filter_used": list({q.get("label_filter", "unknown") for q in quantile_summaries.values()}),
            "flagged_scale_shifts": flagged_shifts,
            "all_columns_max_abs_log10": overview_max_log10,
            "unmapped_vs_missing_candidates": alias_hints,
        }

    @staticmethod
    def compare_mi(mi_summaries: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Compute cross-node robust Z-score of feature-label MI to surface single-node shortcuts."""
        node_ids = sorted(mi_summaries.keys())
        col_mi: Dict[str, Dict[str, float]] = {}
        for nid in node_ids:
            for col, val in mi_summaries[nid].get("mi_normalized", {}).items():
                col_mi.setdefault(col, {})[nid] = float(val)

        rows: List[Dict[str, Any]] = []
        for col, nvals in col_mi.items():
            if len(nvals) < 2:
                continue
            vals = np.array([nvals[n] for n in sorted(nvals)], dtype=np.float64)
            med = float(np.median(vals))
            mad = float(np.median(np.abs(vals - med)))
            scale = max(1.4826 * mad, 0.02)
            max_node = max(nvals, key=nvals.get)  # type: ignore[arg-type]
            max_val = nvals[max_node]
            other_vals = [v for k, v in nvals.items() if k != max_node]
            rows.append({
                "col": col,
                "max_node": max_node,
                "max_mi_norm": round(max_val, 4),
                "median_mi_norm": round(med, 4),
                "other_nodes_max_mi_norm": round(max(other_vals) if other_vals else 0.0, 4),
                "gap_max_minus_median": round(max_val - med, 4),
                "robust_z": round((max_val - med) / scale, 2),
                "per_node_mi_norm": {k: round(v, 4) for k, v in sorted(nvals.items())},
            })

        rows.sort(key=lambda r: (r["gap_max_minus_median"], r["robust_z"]), reverse=True)
        return {"n_features_compared": len(rows), "top_cross_node_mi_outliers": rows[:10]}

    @staticmethod
    def aggregate_histograms(hist_summaries: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Aggregate per-node label histograms (counts only) to detect globally rare attack classes."""
        global_counts: Dict[str, int] = {}
        total_rows = 0
        for hs in hist_summaries.values():
            total_rows += int(hs.get("n_rows", 0))
            for cls, cnt in hs.get("class_counts", {}).items():
                global_counts[cls] = global_counts.get(cls, 0) + int(cnt)

        per_class_node_share = {
            cls: {
                nid: round(int(hs.get("class_counts", {}).get(cls, 0)) / max(1, tot_c), 4)
                for nid, hs in sorted(hist_summaries.items())
                if int(hs.get("class_counts", {}).get(cls, 0)) > 0
            }
            for cls, tot_c in sorted(global_counts.items())
        }
        globally_rare = [
            cls for cls, cnt in sorted(global_counts.items())
            if cnt < 1000 or (cnt / max(1, total_rows)) < 0.01
        ]
        rare_host_nodes = sorted({
            nid
            for cls in globally_rare
            for nid, sh in per_class_node_share.get(cls, {}).items()
            if sh >= 0.80
        })
        sorted_counts = dict(sorted(global_counts.items(), key=lambda kv: kv[1], reverse=True))
        return {
            "total_rows": total_rows,
            "global_class_counts": sorted_counts,
            "global_class_fractions": {c: round(cnt / max(1, total_rows), 5) for c, cnt in sorted_counts.items()},
            "globally_rare_classes": globally_rare,
            "per_class_node_share": per_class_node_share,
            "rare_class_concentrated_nodes": rare_host_nodes,
        }
