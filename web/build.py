"""Build a zero-dependency, double-clickable copy from the checked-in experiment results."""
from pathlib import Path
import csv
import json

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
SAMPLE = RESULTS / "sample_run"
TABLES = RESULTS / "tables"
OUTPUT = HERE.parent.parent / "期末汇报" / "多智能体治理实验台.html"


def read(path):
    return path.read_text(encoding="utf-8-sig")


def table(name):
    return list(csv.DictReader(read(TABLES / name).splitlines()))


def snapshot():
    logs = [json.loads(line) for line in read(SAMPLE / "Ours-Full.jsonl").splitlines() if line]
    packet = json.loads(logs[8]["last_request_message"]["content"].split("\n\n")[-1])
    ref = json.loads(read(SAMPLE / "metrics_Ours-Full.json"))
    plan = json.loads(read(SAMPLE / "plan_Ours-Full.json"))
    hist = packet["aggregate_histograms"]
    mi = packet["compare_mi"]["top_cross_node_mi_outliers"][0]
    audit = ref["audit"]
    assert ref["plan"] == plan and ref["seed"] == 100
    # The middle two rates are reported together in the archived coordinator evidence.
    noise = [.1086, .0445, .0397, .2111]
    assert all(str(v) in str(plan) for v in noise)
    nodes = []
    for i, key in enumerate(packet["nodes"]):
        h = packet["per_node_row_health"][key]
        law = packet["per_node_conservation"][key]["laws"]["dbytes_eq_dpkts_x_dmean"]
        nodes.append(dict(id=key, rows=h["n_rows"], bad=h["total_corrupted_rows"],
                          unit=law["median_ratio_lhs_over_rhs"], noise=noise[i],
                          schema=packet["per_node_schema_issues"][key],
                          mi=mi["per_node_mi_norm"][key], final=audit["per_node_final_rows"][key],
                          median=packet["compare_anchor_quantiles"]["flagged_scale_shifts"]["dbytes"]["per_node"][key]["val"]))
    calls = [dict(tag=r["tag"], tools=[f["function"]["name"] for f in r["response_tool_calls"] or []],
                  tokens=r["usage"]["total_tokens"], seconds=r["latency_s"]) for r in logs]
    assert sum(n["final"] for n in nodes) == audit["merged_rows"]
    return dict(trace=json.loads(read(HERE / "demo.json")), nodes=nodes, calls=calls, steps=audit["steps"], meta=ref["llm_meta"],
                rare={k: hist["global_class_counts"][k] for k in plan["globally_rare_classes"]},
                down=ref["downstream"], main=table("main_table.csv"), metrics=table("per_seed_metrics.csv"),
                control=table("control_plane.csv"), query=[json.loads(f["function"]["arguments"]) for f in logs[8]["response_tool_calls"]],
                cic=json.loads(read(TABLES / "cicids_demo.json"))["slice_telemetry"])


def build():
    html = read(HERE / "index.html")
    for target in ("style.css", "topology.js", "live.js", "process.js", "app.js"):
        html = html.replace("<!--" + target + "-->", read(HERE / target))
    payload = json.dumps(snapshot(), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return html.replace("<!--data-->", payload.replace("<", "\\u003c"))


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(build(), encoding="utf-8")
    print(OUTPUT)
