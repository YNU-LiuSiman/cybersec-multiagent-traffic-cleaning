"""Benchmark experiment runner for baselines, LLM control-plane, stability, and stats."""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from ..control_plane.llm_client import LLMClient
from ..control_plane.mas_runner import get_prompt_hashes, run_full_mas, run_without_coordinator
from ..data_plane.executor import execute_remediation_plan
from ..data_plane.infra import clean_unsw_infra
from ..data_plane.node_sandbox import NodeSandbox
from .baselines import (
    run_global_cl,
    run_iforest_clean,
    run_oracle_clean,
    run_raw_merge,
    run_static_pipeline,
)
from .evaluate import evaluate_control_plane, evaluate_merged_training
from .scenario_gen import generate_scenario, save_ground_truth
from .stats import aggregate_and_run_stats as _aggregate_stats
from .stats import canonical_action_signature

BASE_DIR = Path(__file__).resolve().parents[3]
RUNS_DIR = BASE_DIR / "runs"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"
RESULTS_DIR = BASE_DIR / "results" / "tables"

ALL_METHODS: Tuple[str, ...] = (
    "Raw-Merge", "IForest-Clean", "Global-CL", "Static-Pipeline",
    "Ours-wo-Coordinator", "Ours-wo-Anchor", "Ours-wo-RareExempt",
    "Ours-Full", "Oracle-Clean",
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
    return plans_out


def evaluate_all_methods_for_seed(
    seed: int,
    clean_control: bool = False,
    methods: Sequence[str] = ALL_METHODS,
    force_eval: bool = False,
) -> Dict[str, Dict[str, Any]]:
    sc, cleaned_nodes, infra_reports, _ = prepare_scenario_sandboxes(seed, clean_control)
    baselines = {
        "Raw-Merge": lambda: run_raw_merge(cleaned_nodes),
        "IForest-Clean": lambda: run_iforest_clean(cleaned_nodes),
        "Global-CL": lambda: run_global_cl(cleaned_nodes),
        "Static-Pipeline": lambda: run_static_pipeline(cleaned_nodes, infra_reports),
        "Oracle-Clean": lambda: run_oracle_clean(cleaned_nodes, sc.ground_truth),
    }
    out: Dict[str, Dict[str, Any]] = {}

    for method in methods:
        metrics_path = _scenario_dir(seed) / f"metrics_{method}.json"
        if metrics_path.exists() and not force_eval:
            out[method] = json.loads(metrics_path.read_text(encoding="utf-8"))
            continue
        t0 = time.perf_counter()
        llm_meta: Dict[str, Any] = {}
        if method in baselines:
            merged, plan, audit = baselines[method]()
        else:
            src = "Ours-Full" if method == "Ours-wo-RareExempt" else method
            raw_path = _scenario_dir(seed) / f"llm_raw_{src}.json"
            if not raw_path.exists():
                run_llm_plans_for_seed(seed, clean_control=clean_control, methods=[src])
            mas_out = json.loads(raw_path.read_text(encoding="utf-8"))
            plan = mas_out["plan"]
            merged, audit = execute_remediation_plan(cleaned_nodes, plan, disable_rare_exempt=(method == "Ours-wo-RareExempt"))
            llm_meta = (
                {"reused_plan_from": "Ours-Full", "disable_rare_exempt": True}
                if method == "Ours-wo-RareExempt"
                else {
                    "llm_usage": mas_out.get("llm_usage", {}),
                    "coord_query_rounds": mas_out.get("coord_query_rounds", 0),
                    "llm_elapsed_s": mas_out.get("elapsed_s", 0.0),
                    "prompt_hashes": mas_out.get("prompt_hashes", {}),
                }
            )

        cp = evaluate_control_plane(plan, sc.ground_truth, exec_audit=audit)
        downstream = evaluate_merged_training(merged, sc.test_df)
        audit_compact = {k: v for k, v in audit.items() if k != "cl_flagged_indices"}
        if "cl_flagged_indices" in audit:
            audit_compact["cl_flagged_counts"] = {k: len(v) for k, v in audit["cl_flagged_indices"].items()}

        payload = {
            "seed": seed, "clean_control": clean_control, "method": method,
            "downstream": downstream, "control_plane": cp, "plan": plan,
            "audit": audit_compact, "llm_meta": llm_meta,
            "eval_elapsed_s": round(time.perf_counter() - t0, 3),
        }
        metrics_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        (_scenario_dir(seed) / f"plan_{method}.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        out[method] = payload
    return out


def aggregate_and_run_stats(
    eval_seeds: Sequence[int] = tuple(range(100, 110)),
    clean_seeds: Sequence[int] = (200, 201, 202),
) -> Dict[str, Any]:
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
    parser.add_argument("--stage", choices=["p4_baselines", "p5_llm", "p5_eval", "p6_aggregate"], required=True)
    parser.add_argument("--seeds", type=str, default="100-109")
    parser.add_argument("--clean-seeds", type=str, default="200-202")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    eval_seeds, clean_seeds = _parse_seeds(args.seeds), _parse_seeds(args.clean_seeds)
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
    elif args.stage == "p6_aggregate":
        aggregate_and_run_stats(eval_seeds=eval_seeds, clean_seeds=clean_seeds)
        print(pd.read_csv(RESULTS_DIR / "main_table.csv").to_string(index=False))


if __name__ == "__main__":
    main()
