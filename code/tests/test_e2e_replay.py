"""Zero-cost end-to-end replay test covering prompt hashes, MAS negotiation, and remediation execution."""

from __future__ import annotations

import json
from pathlib import Path

from src.control_plane.mas_runner import PROMPTS_DIR, get_prompt_hashes, run_full_mas
from src.data_plane.executor import execute_remediation_plan
from src.experiments import run_benchmark
from tests.replay_client import ReplayLLMClient

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "seed_100"


def _normalize_actions(actions):
    normalized = []
    for act in actions:
        item = {k: v for k, v in act.items() if k != "evidence"}
        if "cols" in item:
            item["cols"] = sorted(item["cols"])
        if "exempt_classes" in item:
            item["exempt_classes"] = sorted(item["exempt_classes"])
        normalized.append((item["action"], item.get("node", ""), item.get("col", ""), json.dumps(item, sort_keys=True)))
    return sorted(normalized)


def test_seed100_e2e_replay_matches_golden_plan_and_cleans_data(monkeypatch, tmp_path):
    """Replay seed_100 transcript end-to-end without network calls and verify deterministic cleaning."""
    manifest = json.loads((PROMPTS_DIR / "FROZEN_MANIFEST.json").read_text(encoding="utf-8"))
    assert get_prompt_hashes() == manifest["sha256"]

    monkeypatch.setattr(run_benchmark, "RUNS_DIR", tmp_path)
    _sc, cleaned_nodes, _infra_reports, sandboxes = run_benchmark.prepare_scenario_sandboxes(seed=100, clean_control=False)

    client = ReplayLLMClient(FIXTURES_DIR / "Ours-Full.jsonl")
    trace = []

    def observe(kind, **fields):
        trace.append((kind, fields.get("node"), fields.get("action")))

    mas_out = run_full_mas(sandboxes, client, label_filter="Normal", max_coord_rounds=3, on_event=observe)
    expected = [(kind, nid) for nid in sorted(sandboxes) for kind in ("diagnose", "report")]
    expected += [("upload", None), ("compare", None)]
    expected += [(kind, q["node"]) for q in mas_out["query_log"] for kind in ("query", "reply")]
    expected.append(("validate", None))
    assert [(kind, nid) for kind, nid, _ in trace] == expected
    assert len(mas_out["query_log"]) == 4

    assert not mas_out["plan"].get("validation_failed")
    assert mas_out["coord_query_rounds"] == 1
    assert mas_out["llm_usage"]["json_retries"] == 0
    assert mas_out["llm_usage"]["total_calls"] == 10

    golden_plan = json.loads((FIXTURES_DIR / "plan_Ours-Full.json").read_text(encoding="utf-8"))
    assert sorted(mas_out["plan"]["globally_rare_classes"]) == sorted(golden_plan["globally_rare_classes"])
    assert _normalize_actions(mas_out["plan"]["actions"]) == _normalize_actions(golden_plan["actions"])

    trace.clear()
    merged, audit = execute_remediation_plan(cleaned_nodes, mas_out["plan"], on_event=observe)
    assert [kind for kind, *_ in trace] == ["accepted"] + ["apply", "applied"] * 7 + ["merge"]
    assert [(nid, action) for kind, nid, action in trace if kind == "apply"] == [
        (step.get("node"), step["action"]) for step in audit["steps"]
    ]

    # Shortcut column dropped globally, corrupted rows removed from node_3, Rare-4 preserved on node_1.
    assert "collector_tag_score" not in merged.columns
    for canonical in ("dinpkt", "sjit", "ackdat"):
        assert canonical in merged.columns
    for alias in ("ingress_interarrival_avg", "egress_timing_variance", "ack_data_interval"):
        assert alias not in merged.columns

    drop_steps = [s for s in audit["steps"] if s["action"] == "drop_rows" and s["node"] == "node_3"]
    assert len(drop_steps) == 1 and drop_steps[0]["rows_removed"] == 355

    counts = merged["attack_cat"].value_counts().to_dict()
    assert counts["Analysis"] == 677
    assert counts["Backdoor"] == 583
    assert counts["Shellcode"] == 378
    assert counts["Worms"] == 44
