"""Statistical testing utilities for P6:
- Paired one-sided Wilcoxon signed-rank test (preregistered direction: Full > baseline)
- Holm-Bonferroni step-down multiple-testing correction
- Bootstrap 95% CI for paired mean difference
- Matched-pairs rank-biserial correlation effect size (r_rb)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon


def matched_pairs_rank_biserial(diffs: np.ndarray) -> float:
    """Compute matched-pairs rank-biserial correlation r = (W+ - W-) / (W+ + W-)."""
    nz = diffs[diffs != 0]
    if len(nz) == 0:
        return 0.0
    abs_nz = np.abs(nz)
    # Average ranks for ties
    order = np.argsort(abs_nz)
    ranks = np.empty_like(abs_nz, dtype=np.float64)
    sorted_vals = abs_nz[order]
    i = 0
    while i < len(sorted_vals):
        j = i
        while j + 1 < len(sorted_vals) and sorted_vals[j + 1] == sorted_vals[i]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        ranks[order[i : j + 1]] = avg_rank
        i = j + 1
    w_pos = float(ranks[nz > 0].sum())
    w_neg = float(ranks[nz < 0].sum())
    denom = w_pos + w_neg
    return float((w_pos - w_neg) / denom) if denom > 0 else 0.0


def bootstrap_paired_diff_ci(
    a: Sequence[float],
    b: Sequence[float],
    n_boot: int = 10000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Dict[str, float]:
    """Bootstrap 95% CI for mean(a - b)."""
    diffs = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    n = len(diffs)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    boot_means = diffs[idx].mean(axis=1)
    lo = float(np.percentile(boot_means, 100.0 * (alpha / 2.0)))
    hi = float(np.percentile(boot_means, 100.0 * (1.0 - alpha / 2.0)))
    return {
        "mean_diff": round(float(diffs.mean()), 5),
        "sd_diff": round(float(diffs.std(ddof=1)) if n > 1 else 0.0, 5),
        "ci95_low": round(lo, 5),
        "ci95_high": round(hi, 5),
    }


def holm_bonferroni(p_values: Sequence[float]) -> List[float]:
    """Holm-Bonferroni step-down adjusted p-values preserving original order."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda kv: kv[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        adj = min(1.0, p * (m - rank))
        running_max = max(running_max, adj)
        adjusted[orig_idx] = round(float(running_max), 6)
    return adjusted


def paired_wilcoxon_suite(
    full_scores: Sequence[float],
    comparator_scores: Dict[str, Sequence[float]],
    alternative: str = "greater",
) -> Dict[str, Any]:
    """Run paired Wilcoxon signed-rank tests (Full vs each comparator) + Holm correction + bootstrap CI."""
    full_arr = np.asarray(full_scores, dtype=np.float64)
    names = list(comparator_scores.keys())
    raw_ps: List[float] = []
    entries: Dict[str, Dict[str, Any]] = {}

    for name in names:
        comp_arr = np.asarray(comparator_scores[name], dtype=np.float64)
        diffs = full_arr - comp_arr
        ci = bootstrap_paired_diff_ci(full_arr, comp_arr)
        r_rb = matched_pairs_rank_biserial(diffs)

        if np.all(diffs == 0):
            stat, pval = 0.0, 1.0
        else:
            res = wilcoxon(diffs, alternative=alternative, zero_method="wilcox")
            stat, pval = float(res.statistic), float(res.pvalue)

        raw_ps.append(pval)
        entries[name] = {
            "n_pairs": int(len(diffs)),
            "full_mean": round(float(full_arr.mean()), 5),
            "full_sd": round(float(full_arr.std(ddof=1)) if len(full_arr) > 1 else 0.0, 5),
            "comp_mean": round(float(comp_arr.mean()), 5),
            "comp_sd": round(float(comp_arr.std(ddof=1)) if len(comp_arr) > 1 else 0.0, 5),
            "wins": int((diffs > 0).sum()),
            "ties": int((diffs == 0).sum()),
            "losses": int((diffs < 0).sum()),
            **ci,
            "wilcoxon_stat": round(stat, 4),
            "p_raw": round(pval, 6),
            "rank_biserial_r": round(r_rb, 4),
        }

    adj_ps = holm_bonferroni(raw_ps)
    for name, adj_p in zip(names, adj_ps):
        entries[name]["p_holm"] = adj_p
        entries[name]["significant_005"] = bool(adj_p < 0.05)

    return {
        "alternative": alternative,
        "comparisons": entries,
    }


def canonical_action_signature(plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Canonicalize non-no_op remediation actions into a sorted signature for stability comparison."""
    sig = []
    for a in plan.get("actions", []):
        atype = a.get("action")
        if atype == "no_op":
            continue
        item: Dict[str, Any] = {"action": atype}
        for key in ("node", "col", "rule"):
            if key in a:
                item[key] = a[key]
        if "cols" in a:
            item["cols"] = sorted(a["cols"])
        if "factor" in a:
            item["factor"] = round(float(a["factor"]), 6)
        if "mapping" in a:
            item["mapping"] = dict(sorted(a["mapping"].items()))
        if "exempt_classes" in a:
            item["exempt_classes"] = sorted(a["exempt_classes"])
        sig.append(item)
    sig.sort(key=lambda x: json.dumps(x, sort_keys=True))
    return sig


def aggregate_and_run_stats(
    eval_seeds: Sequence[int],
    clean_seeds: Sequence[int],
    runs_dir: Path,
    results_dir: Path,
    all_methods: Sequence[str],
    prompt_hashes: Dict[str, str],
) -> Dict[str, Any]:
    """Aggregate cached scenario metrics into CSV summary tables and paired statistical tests."""
    results_dir.mkdir(parents=True, exist_ok=True)

    records: Dict[str, List[Dict[str, Any]]] = {m: [] for m in all_methods}
    for s in eval_seeds:
        for m in all_methods:
            p = runs_dir / f"seed_{s}" / f"metrics_{m}.json"
            if p.exists():
                records[m].append(json.loads(p.read_text(encoding="utf-8")))

    # 1. Main table + ablation table
    main_rows = []
    for m in all_methods:
        recs = records[m]
        if not recs:
            continue
        rf_f1 = [r["downstream"]["RF"]["macro_f1"] for r in recs]
        rf_r4 = [r["downstream"]["RF"]["rare4_recall"] for r in recs]
        rf_bin = [r["downstream"]["RF"]["binary_attack_f1"] for r in recs]
        hgb_f1 = [r["downstream"]["HistGB"]["macro_f1"] for r in recs]
        hgb_r4 = [r["downstream"]["HistGB"]["rare4_recall"] for r in recs]
        hgb_bin = [r["downstream"]["HistGB"]["binary_attack_f1"] for r in recs]
        r4_ret = [r["downstream"]["rare4_train_retention"] for r in recs]
        main_rows.append(
            {
                "method": m,
                "n_seeds": len(recs),
                "RF_macro_f1_mean": round(float(np.mean(rf_f1)), 4),
                "RF_macro_f1_sd": round(float(np.std(rf_f1, ddof=1)) if len(rf_f1) > 1 else 0.0, 4),
                "RF_rare4_recall_mean": round(float(np.mean(rf_r4)), 4),
                "RF_binary_f1_mean": round(float(np.mean(rf_bin)), 4),
                "HistGB_macro_f1_mean": round(float(np.mean(hgb_f1)), 4),
                "HistGB_macro_f1_sd": round(float(np.std(hgb_f1, ddof=1)) if len(hgb_f1) > 1 else 0.0, 4),
                "HistGB_rare4_recall_mean": round(float(np.mean(hgb_r4)), 4),
                "HistGB_binary_f1_mean": round(float(np.mean(hgb_bin)), 4),
                "rare4_train_retention_mean": round(float(np.mean(r4_ret)), 4),
            }
        )
    main_df = pd.DataFrame(main_rows)
    main_df.to_csv(results_dir / "main_table.csv", index=False)

    ablation_methods = ("Ours-Full", "Ours-wo-RareExempt", "Ours-wo-Anchor", "Ours-wo-Coordinator", "Static-Pipeline")
    main_df[main_df["method"].isin(ablation_methods)].to_csv(results_dir / "ablation.csv", index=False)

    # 2. Control-plane table
    cp_rows = []
    for m in ("Static-Pipeline", "Ours-wo-Coordinator", "Ours-wo-Anchor", "Ours-Full"):
        recs = records[m]
        if not recs:
            continue
        cps = [r["control_plane"] for r in recs]
        clean_recs = [
            json.loads((runs_dir / f"seed_{cs}" / f"metrics_{m}.json").read_text(encoding="utf-8"))
            for cs in clean_seeds
            if (runs_dir / f"seed_{cs}" / f"metrics_{m}.json").exists()
        ]
        clean_fpr = round(float(np.mean([r["control_plane"]["clean_false_remediation"] for r in clean_recs])), 4) if clean_recs else None
        usages = [r.get("llm_meta", {}).get("llm_usage", {}) for r in recs if r.get("llm_meta", {}).get("llm_usage")]
        cp_rows.append(
            {
                "method": m,
                "n_eval": len(recs),
                "unit_drift_P": round(float(np.mean([c["unit_drift_precision"] for c in cps])), 4),
                "unit_drift_R": round(float(np.mean([c["unit_drift_recall"] for c in cps])), 4),
                "unit_factor_acc": round(float(np.mean([c["unit_drift_factor_acc"] for c in cps])), 4),
                "shortcut_exact_acc": round(float(np.mean([c["shortcut_exact"] for c in cps])), 4),
                "residual_alias_acc": round(float(np.mean([c["residual_alias_acc"] for c in cps])), 4),
                "noise_node_recall": round(float(np.mean([c["noise_node_detected"] for c in cps])), 4),
                "noise_node_fp_sum": int(sum(c["noise_node_fp"] for c in cps)),
                "noise_sample_f1": round(float(np.mean([c["noise_sample_f1"] for c in cps])), 4),
                "dirty_rows_remediated": round(float(np.mean([c["dirty_rows_remediated"] for c in cps])), 4),
                "node_d_false_remediation_sum": int(sum(c["node_d_false_remediation"] for c in cps)),
                "clean_control_fpr": clean_fpr,
                "avg_tokens": round(float(np.mean([u.get("total_tokens", 0) for u in usages])), 1) if usages else 0.0,
                "avg_coord_rounds": round(float(np.mean([r.get("llm_meta", {}).get("coord_query_rounds", 0) for r in recs])), 2) if usages else 0.0,
                "avg_llm_elapsed_s": round(float(np.mean([r.get("llm_meta", {}).get("llm_elapsed_s", 0.0) for r in recs])), 2) if usages else 0.0,
            }
        )
    pd.DataFrame(cp_rows).to_csv(results_dir / "control_plane.csv", index=False)

    # 3. Per-seed metrics table
    per_seed_rows = [
        {
            "seed": s,
            "method": m,
            "RF_macro_f1": r["downstream"]["RF"]["macro_f1"],
            "RF_rare4_recall": r["downstream"]["RF"]["rare4_recall"],
            "RF_binary_f1": r["downstream"]["RF"]["binary_attack_f1"],
            "HistGB_macro_f1": r["downstream"]["HistGB"]["macro_f1"],
            "HistGB_rare4_recall": r["downstream"]["HistGB"]["rare4_recall"],
            "HistGB_binary_f1": r["downstream"]["HistGB"]["binary_attack_f1"],
            "rare4_train_retention": r["downstream"]["rare4_train_retention"],
            "node_d_false_remediation": r["control_plane"].get("node_d_false_remediation", 0),
        }
        for s in eval_seeds
        for m in all_methods
        for r in [json.loads((runs_dir / f"seed_{s}" / f"metrics_{m}.json").read_text(encoding="utf-8"))]
        if (runs_dir / f"seed_{s}" / f"metrics_{m}.json").exists()
    ]
    pd.DataFrame(per_seed_rows).to_csv(results_dir / "per_seed_metrics.csv", index=False)

    # 4. Paired Wilcoxon + Holm + bootstrap 95% CI (RF & HistGB evaluated separately)
    comparators = [
        "Raw-Merge", "IForest-Clean", "Global-CL", "Static-Pipeline",
        "Ours-wo-Coordinator", "Ours-wo-Anchor", "Ours-wo-RareExempt",
    ]
    stats_out: Dict[str, Any] = {
        "eval_seeds": list(eval_seeds),
        "clean_seeds": list(clean_seeds),
        "prompt_hashes": prompt_hashes,
        "primary_endpoint": "unsw_test_10class_macro_f1",
        "classifiers": {},
    }
    full_recs = sorted(records["Ours-Full"], key=lambda x: x["seed"])
    full_seed_order = [r["seed"] for r in full_recs]
    if len(full_recs) >= 3:
        for clf in ("RF", "HistGB"):
            full_f1 = [r["downstream"][clf]["macro_f1"] for r in full_recs]
            full_r4 = [r["downstream"][clf]["rare4_recall"] for r in full_recs]
            comp_f1, comp_r4 = {}, {}
            for cm in comparators:
                cm_map = {r["seed"]: r for r in records[cm]}
                if all(s in cm_map for s in full_seed_order):
                    comp_f1[cm] = [cm_map[s]["downstream"][clf]["macro_f1"] for s in full_seed_order]
                    comp_r4[cm] = [cm_map[s]["downstream"][clf]["rare4_recall"] for s in full_seed_order]
            stats_out["classifiers"][clf] = {
                "macro_f1": paired_wilcoxon_suite(full_f1, comp_f1, alternative="greater"),
                "rare4_recall": paired_wilcoxon_suite(full_r4, comp_r4, alternative="greater"),
            }

    (results_dir / "stats.json").write_text(json.dumps(stats_out, ensure_ascii=False, indent=2), encoding="utf-8")
    return stats_out
