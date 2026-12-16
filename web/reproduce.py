"""Compute the project's seed 100 results locally with frozen model replies."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
# Keep CPU time available for the browser during the talk.
os.environ["OMP_NUM_THREADS"] = "4"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["LOKY_MAX_CPU_COUNT"] = "6"


def main():
    started = time.monotonic()

    def emit(phase, message, **fields):
        event = dict(phase=phase, message=message, elapsed=round(time.monotonic()-started, 2), **fields)
        print(json.dumps(event, ensure_ascii=True, allow_nan=False), flush=True)

    emit(0, "正在加载本地计算环境")
    from src.control_plane.mas_runner import run_full_mas, get_prompt_hashes
    from src.data_plane.node_sandbox import NodeSandbox
    from src.data_plane.infra import clean_unsw_infra
    from src.data_plane.executor import execute_remediation_plan
    from src.experiments.scenario_gen import generate_scenario
    from src.experiments.evaluate import evaluate_merged_training
    from tests.replay_client import ReplayLLMClient

    source = ROOT / "results" / "sample_run"
    ref = json.loads((source / "metrics_Ours-Full.json").read_text("utf-8"))
    if get_prompt_hashes() != ref["llm_meta"]["prompt_hashes"]:
        raise ValueError("The frozen prompts do not match this run.")
    emit(0, "提示词指纹已核对，正在构造四个模拟节点")
    sc = generate_scenario(seed=100, clean_control=False)
    nodes, boxes = {}, {}
    for name in sorted(sc.nodes):
        nodes[name], infra = clean_unsw_infra(sc.nodes[name])
        boxes[name] = NodeSandbox(node_id=name, df=nodes[name], infra_report=infra)
    emit(1, f"已读取 {sum(map(len, nodes.values())):,} 条记录，启动节点巡检")

    class Recorded(ReplayLLMClient):
        def chat(self, *args, **kwargs):
            result = super().chat(*args, **kwargs)
            tag = kwargs.get("tag", "")
            if tag.endswith("_r1") and tag.startswith("node_node_"):
                emit(1, f"节点 0{tag.split('_')[2]} 的统计摘要已重算")
            if tag == "coord_r0":
                emit(2, "已回放协调器追问，正在对四个节点执行置信学习")
            return result

    client = Recorded(source / "Ours-Full.jsonl")
    run = run_full_mas(boxes, client, label_filter="Normal", max_coord_rounds=3)
    if run["plan"].get("validation_failed"):
        raise ValueError("Invalid plan")
    emit(3, f"已回放 {client.total_calls} 次模型回复，正在执行本地清洗")
    merged, audit = execute_remediation_plan(nodes, run["plan"])
    counts = audit["per_node_final_rows"]
    rare = int(merged["attack_cat"].isin(ref["plan"]["globally_rare_classes"]).sum())
    emit(4, f"合并后 {len(merged):,} 条，保留稀有样本 {rare:,} 条。正在训练随机森林")
    scores = {}
    for key in ("RF", "HistGB"):
        if key == "HistGB":
            emit(5, "随机森林评估完成，正在训练 HistGB")
        scores[key] = evaluate_merged_training(merged, sc.test_df, classifiers=(key,))[key]["macro_f1"]
    actual = dict(rows=len(merged), rare=rare, **scores)
    expected = dict(rows=ref["audit"]["merged_rows"], rare=ref["downstream"]["rare4_kept"],
                    **{key: ref["downstream"][key]["macro_f1"] for key in scores})
    checks = dict(节点行数=counts == ref["audit"]["per_node_final_rows"],
                  执行计划=run["plan"]["actions"] == ref["plan"]["actions"],
                  模型回复数=client.total_calls == ref["llm_meta"]["llm_usage"]["calls"])
    equal = actual == expected and all(checks.values())
    emit(6, "与归档结果一致" if equal else "与归档结果有差异", actual=actual, expected=expected,
         checks=checks, equal=equal, counts=counts)


if __name__ == "__main__":
    main()
