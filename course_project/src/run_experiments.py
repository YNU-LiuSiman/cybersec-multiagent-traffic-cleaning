"""Master reproducible experiment runner for baselines, LLM control-plane, stability, and stats.

Results are checkpointed per (seed, method) under `course_project/runs/` and transcripts
under `course_project/transcripts/`. Aggregation & statistical tests live in `stats.py`.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .agents import get_prompt_hashes, run_full_mas, run_without_coordinator
from .baselines import (
    run_global_cl,
    run_iforest_clean,
    run_oracle_clean,
    run_raw_merge,
    run_static_pipeline,
)
from .evaluate import evaluate_control_plane, evaluate_merged_training
from .executor import execute_remediation_plan
from .infra import clean_unsw_infra
from .llm_client import LLMClient
from .scenario_gen import generate_scenario, save_ground_truth
from .stats import aggregate_and_run_stats as _aggregate_stats
from .stats import canonical_action_signature
from .tools_node import NodeSandbox

BASE_DIR = Path(__file__).resolve().parent.parent
RUNS_DIR = BASE_DIR / "runs"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"
RESULTS_DIR = BASE_DIR / "results"

ALL_METHODS: Tuple[str, ...] = (
    "Raw-Merge",
    "IForest-Clean",
    "Global-CL",
    "Static-Pipeline",
    "Ours-wo-Coordinator",
    "Ours-wo-Anchor",
    "Ours-wo-RareExempt",
    "Ours-Full",
    "Oracle-Clean",
)
NON_LLM_METHODS = ("Raw-Merge", "IForest-Clean", "Global-CL", "Static-Pipeline", "Oracle-Clean")


def _scenario_dir(seed: int) -> Path:
    d = RUNS_DIR / f"seed_{seed}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def prepare_scenario_sandboxes(seed: int, clean_control: bool = False):
    """Generate a randomized 4-node scenario, run shared infra cleanup, and build sandboxes."""
    sc = generate_scenario(seed=seed, clean_control=clean_control)
    cleaned_nodes, infra_reports = {}, {}
    for nid, df in sc.nodes.items():
        cleaned_nodes[nid], infra_reports[nid] = clean_unsw_infra(df)
    save_ground_truth(sc.ground_truth, _scenario_dir(seed) / "ground_truth.json")
    sandboxes = {
        nid: NodeSandbox(node_id=nid, df=cleaned_nodes[nid], infra_report=infra_reports[nid])
        for nid in sorted(cleaned_nodes.keys())
    }
    return sc, cleaned_nodes, infra_reports, sandboxes


def run_llm_plans_for_seed(
    seed: int,
    clean_control: bool = False,
    methods: Sequence[str] = ("Ours-Full", "Ours-wo-Anchor", "Ours-wo-Coordinator"),
    force: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """Run LLM control-plane planning for requested methods on one seed (with caching)."""
    _, _, _, sandboxes = prepare_scenario_sandboxes(seed, clean_control)
    dispatch = {
        "Ours-Full": lambda c: run_full_mas(sandboxes, c, label_filter="Normal", max_coord_rounds=3),
        "Ours-wo-Anchor": lambda c: run_full_mas(sandboxes, c, label_filter="ALL", max_coord_rounds=3),
        "Ours-wo-Coordinator": lambda c: run_without_coordinator(sandboxes, c),
    }

    plans_out: Dict[str, Dict[str, Any]] = {}
    for method in methods:
        if method not in dispatch:
            continue
        plan_cache = _scenario_dir(seed) / f"llm_raw_{method}.json"
        if plan_cache.exists() and not force:
            plans_out[method] = json.loads(plan_cache.read_text(encoding="utf-8"))
            continue

        tpath = TRANSCRIPTS_DIR / f"seed_{seed}" / f"{method}.jsonl"
        if tpath.exists():
            tpath.unlink()
        mas_out = dispatch[method](LLMClient(transcript_path=tpath))
        plan_cache.write_text(json.dumps(mas_out, ensure_ascii=False, indent=2), encoding="utf-8")
        plans_out[method] = mas_out
        print(
            f"[LLM DONE] seed={seed} method={method} tokens={mas_out['llm_usage']['total_tokens']} "
            f"rounds={mas_out['coord_query_rounds']} elapsed={mas_out['elapsed_s']}s",
            flush=True,
        )
    return plans_out


def _run_method_execution(
    seed: int,
    method: str,
    clean_control: bool,
    cleaned_nodes: Dict[str, pd.DataFrame],
    infra_reports: Dict[str, Any],
    ground_truth: Dict[str, Any],
) -> Tuple[pd.DataFrame, Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """Execute one baseline or cached-LLM method on cleaned nodes and return (merged, plan, audit, llm_meta)."""
    baseline_runners = {
        "Raw-Merge": lambda: run_raw_merge(cleaned_nodes),
        "IForest-Clean": lambda: run_iforest_clean(cleaned_nodes),
        "Global-CL": lambda: run_global_cl(cleaned_nodes),
        "Static-Pipeline": lambda: run_static_pipeline(cleaned_nodes, infra_reports),
        "Oracle-Clean": lambda: run_oracle_clean(cleaned_nodes, ground_truth),
    }
    if method in baseline_runners:
        merged, plan, audit = baseline_runners[method]()
        return merged, plan, audit, {}

    source_method = "Ours-Full" if method == "Ours-wo-RareExempt" else method
    if method not in ("Ours-Full", "Ours-wo-Anchor", "Ours-wo-Coordinator", "Ours-wo-RareExempt"):
        raise ValueError(f"Unknown method: {method}")

    raw_path = _scenario_dir(seed) / f"llm_raw_{source_method}.json"
    if not raw_path.exists():
        run_llm_plans_for_seed(seed, clean_control=clean_control, methods=[source_method])
    mas_out = json.loads(raw_path.read_text(encoding="utf-8"))
    plan = mas_out["plan"]
    disable_rare = method == "Ours-wo-RareExempt"
    merged, audit = execute_remediation_plan(cleaned_nodes, plan, disable_rare_exempt=disable_rare)

    llm_meta = (
        {"reused_plan_from": "Ours-Full", "disable_rare_exempt": True}
        if disable_rare
        else {
            "llm_usage": mas_out.get("llm_usage", {}),
            "coord_query_rounds": mas_out.get("coord_query_rounds", 0),
            "llm_elapsed_s": mas_out.get("elapsed_s", 0.0),
            "prompt_hashes": mas_out.get("prompt_hashes", {}),
        }
    )
    return merged, plan, audit, llm_meta


def evaluate_all_methods_for_seed(
    seed: int,
    clean_control: bool = False,
    methods: Sequence[str] = ALL_METHODS,
    force_eval: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """Execute plans and run RF + HistGB downstream evaluation for all requested methods on one seed."""
    sc, cleaned_nodes, infra_reports, _ = prepare_scenario_sandboxes(seed, clean_control)
    out: Dict[str, Dict[str, Any]] = {}

    for method in methods:
        metrics_path = _scenario_dir(seed) / f"metrics_{method}.json"
        if metrics_path.exists() and not force_eval:
            out[method] = json.loads(metrics_path.read_text(encoding="utf-8"))
            continue

        t0 = time.perf_counter()
        merged, plan, audit, llm_meta = _run_method_execution(
            seed, method, clean_control, cleaned_nodes, infra_reports, sc.ground_truth
        )
        cp = evaluate_control_plane(plan, sc.ground_truth, exec_audit=audit)
        downstream = evaluate_merged_training(merged, sc.test_df)

        audit_compact = {k: v for k, v in audit.items() if k != "cl_flagged_indices"}
        if "cl_flagged_indices" in audit:
            audit_compact["cl_flagged_counts"] = {k: len(v) for k, v in audit["cl_flagged_indices"].items()}

        payload = {
            "seed": seed,
            "clean_control": clean_control,
            "method": method,
            "downstream": downstream,
            "control_plane": cp,
            "plan": plan,
            "audit": audit_compact,
            "llm_meta": llm_meta,
            "eval_elapsed_s": round(time.perf_counter() - t0, 3),
        }
        metrics_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        (_scenario_dir(seed) / f"plan_{method}.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        out[method] = payload
        print(
            f"[EVAL] seed={seed} {method:20s} | RF={downstream['RF']['macro_f1']:.4f} (R4={downstream['RF']['rare4_recall']:.4f}) "
            f"| HGB={downstream['HistGB']['macro_f1']:.4f} (R4={downstream['HistGB']['rare4_recall']:.4f}) "
            f"| R4_ret={downstream['rare4_train_retention']:.3f} | D_fp={cp.get('node_d_false_remediation', 0)}",
            flush=True,
        )
    return out


def run_stability_repeats(
    seeds: Sequence[int] = (100, 101, 102),
    n_repeats: int = 3,
    max_workers: int = 3,
) -> Dict[str, Any]:
    """Run Ours-Full `n_repeats` times on each seed and compute pairwise decision agreement."""
    stab_dir = RUNS_DIR / "stability"
    stab_dir.mkdir(parents=True, exist_ok=True)

    def _one_run(seed: int, rep_idx: int) -> Dict[str, Any]:
        cache_p = stab_dir / f"seed_{seed}_rep_{rep_idx}.json"
        if cache_p.exists():
            return json.loads(cache_p.read_text(encoding="utf-8"))
        sc, cleaned_nodes, _, sandboxes = prepare_scenario_sandboxes(seed, clean_control=False)
        main_p = _scenario_dir(seed) / "llm_raw_Ours-Full.json"
        if rep_idx == 0 and main_p.exists():
            mas_out = json.loads(main_p.read_text(encoding="utf-8"))
        else:
            tpath = TRANSCRIPTS_DIR / "stability" / f"seed_{seed}_rep_{rep_idx}.jsonl"
            if tpath.exists():
                tpath.unlink()
            mas_out = run_full_mas(sandboxes, LLMClient(transcript_path=tpath), label_filter="Normal", max_coord_rounds=3)

        plan = mas_out["plan"]
        _, audit = execute_remediation_plan(cleaned_nodes, plan)
        cp = evaluate_control_plane(plan, sc.ground_truth, exec_audit=audit)
        rec = {
            "seed": seed,
            "repeat": rep_idx,
            "signature": canonical_action_signature(plan),
            "control_plane": cp,
            "llm_usage": mas_out.get("llm_usage", {}),
            "coord_query_rounds": mas_out.get("coord_query_rounds", 0),
        }
        cache_p.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        return rec

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        records = [f.result() for f in as_completed([pool.submit(_one_run, s, r) for s in seeds for r in range(n_repeats)])]

    by_seed: Dict[int, List[Dict[str, Any]]] = {}
    for rec in records:
        by_seed.setdefault(rec["seed"], []).append(rec)

    summary_per_seed, exact_agreements, cp_agreements = {}, [], []
    for s in seeds:
        reps = sorted(by_seed[s], key=lambda x: x["repeat"])
        sigs = [json.dumps(r["signature"], sort_keys=True) for r in reps]
        pairs = [(i, j) for i in range(len(sigs)) for j in range(i + 1, len(sigs))]
        exact_rate = float(np.mean([sigs[i] == sigs[j] for i, j in pairs]))
        key_vecs = [
            (
                r["control_plane"]["unit_drift_factor_acc"],
                r["control_plane"]["shortcut_exact"],
                r["control_plane"]["residual_alias_acc"],
                r["control_plane"]["noise_node_detected"],
                r["control_plane"]["noise_node_fp"],
                r["control_plane"]["dirty_rows_remediated"],
                r["control_plane"]["node_d_false_remediation"],
            )
            for r in reps
        ]
        cp_rate = float(np.mean([key_vecs[i] == key_vecs[j] for i, j in pairs]))
        exact_agreements.append(exact_rate)
        cp_agreements.append(cp_rate)
        summary_per_seed[str(s)] = {
            "exact_plan_pairwise_agreement": round(exact_rate, 4),
            "control_plane_pairwise_agreement": round(cp_rate, 4),
            "repeats": reps,
        }

    out = {
        "seeds": list(seeds),
        "n_repeats": n_repeats,
        "mean_exact_plan_agreement": round(float(np.mean(exact_agreements)), 4),
        "mean_control_plane_agreement": round(float(np.mean(cp_agreements)), 4),
        "per_seed": summary_per_seed,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "stability.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def aggregate_and_run_stats(
    eval_seeds: Sequence[int] = tuple(range(100, 110)),
    clean_seeds: Sequence[int] = (200, 201, 202),
) -> Dict[str, Any]:
    """Convenience wrapper delegating result table & Wilcoxon/Holm aggregation to `stats.py`."""
    return _aggregate_stats(
        eval_seeds=eval_seeds,
        clean_seeds=clean_seeds,
        runs_dir=RUNS_DIR,
        results_dir=RESULTS_DIR,
        all_methods=ALL_METHODS,
        prompt_hashes=get_prompt_hashes(),
    )


def _parse_seeds(spec: str) -> List[int]:
    out = []
    for part in (p.strip() for p in spec.split(",") if p.strip()):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["p4_baselines", "p5_llm", "p5_eval", "p6_stability", "p6_aggregate"], required=True)
    parser.add_argument("--seeds", type=str, default="100-109")
    parser.add_argument("--clean-seeds", type=str, default="200-202")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    eval_seeds = _parse_seeds(args.seeds)
    clean_seeds = _parse_seeds(args.clean_seeds)

    if args.stage == "p4_baselines":
        for s in eval_seeds:
            evaluate_all_methods_for_seed(s, clean_control=False, methods=NON_LLM_METHODS, force_eval=args.force)
        for s in clean_seeds:
            evaluate_all_methods_for_seed(s, clean_control=True, methods=("Raw-Merge", "Static-Pipeline", "Oracle-Clean"), force_eval=args.force)
    elif args.stage == "p5_llm":
        jobs = [(s, False, ("Ours-Full", "Ours-wo-Anchor", "Ours-wo-Coordinator")) for s in eval_seeds] + [
            (s, True, ("Ours-Full", "Ours-wo-Anchor", "Ours-wo-Coordinator")) for s in clean_seeds
        ]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for fut in as_completed([pool.submit(run_llm_plans_for_seed, s, cc, ms, args.force) for s, cc, ms in jobs]):
                fut.result()
    elif args.stage == "p5_eval":
        clean_methods = ("Raw-Merge", "Static-Pipeline", "Ours-wo-Coordinator", "Ours-wo-Anchor", "Ours-Full", "Oracle-Clean")
        for s in eval_seeds:
            evaluate_all_methods_for_seed(s, clean_control=False, methods=ALL_METHODS, force_eval=args.force)
        for s in clean_seeds:
            evaluate_all_methods_for_seed(s, clean_control=True, methods=clean_methods, force_eval=args.force)
    elif args.stage == "p6_stability":
        res = run_stability_repeats(seeds=eval_seeds[:3], n_repeats=3, max_workers=args.workers)
        print("Stability summary:", json.dumps({k: v for k, v in res.items() if k != "per_seed"}, indent=2))
    elif args.stage == "p6_aggregate":
        aggregate_and_run_stats(eval_seeds=eval_seeds, clean_seeds=clean_seeds)
        print("Saved results to", RESULTS_DIR)
        print("Main table:\n", pd.read_csv(RESULTS_DIR / "main_table.csv").to_string(index=False))
        print("\nControl-plane table:\n", pd.read_csv(RESULTS_DIR / "control_plane.csv").to_string(index=False))


if __name__ == "__main__":
    main()