"""Run the course experiment as a cancellable worker; stdout is aggregate event JSONL."""
import json
import os
from pathlib import Path
import sys
import time
from providers import ROOT, LiveClient, ServiceError, PROVIDERS

sys.path.insert(0, str(ROOT / "code"))
os.environ.update(OMP_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", LOKY_MAX_CPU_COUNT="6")
SEEDS = (*range(100, 110), 200, 201, 202)


def allowed(mode, seed):
    return type(seed) is int and seed in SEEDS and (mode in (*PROVIDERS, "rules") or (mode == "replay" and seed == 100))


def run(mode, seed, emit):
    if not allowed(mode, seed):
        raise ValueError("Unsupported experiment")
    emit(0, "加载项目与训练数据")
    from src.control_plane.mas_runner import run_full_mas, get_prompt_hashes
    from src.control_plane.coord_tools import CoordinatorToolkit
    from src.data_plane.node_sandbox import NodeSandbox
    from src.data_plane.infra import clean_unsw_infra, UNSW_RARE4_CLASSES
    from src.data_plane.executor import execute_remediation_plan
    from src.experiments.scenario_gen import generate_scenario
    from src.experiments.baselines import run_static_pipeline
    from src.experiments.evaluate import evaluate_merged_training, evaluate_control_plane
    from tests.replay_client import ReplayLLMClient

    source = ROOT / "results" / "sample_run"
    replay = mode == "replay"
    if replay:
        ref = json.loads((source / "metrics_Ours-Full.json").read_text("utf-8"))
        if get_prompt_hashes() != ref["llm_meta"]["prompt_hashes"]:
            raise ServiceError("提示词指纹已变化，无法用此版本复现归档")
    emit(0, f"构造第 {seed} 号场景")
    sc = generate_scenario(seed=seed, clean_control=seed>=200)
    nodes, boxes, reports, mi = {}, {}, {}, {}

    class Observed(NodeSandbox):
        def call_tool(self, tool_name, **kw):
            if tool_name == "confident_learning":
                emit(2, "复查本地标签", node=self.node_id)
            out = super().call_tool(tool_name, **kw)
            if tool_name == "confident_learning":
                emit(2, "本地复查完成", node=self.node_id, noise=out["suspected_noise_rate"],
                     confidence=out["mean_self_confidence"])
            return out

    for name in sorted(sc.nodes):
        nodes[name], reports[name] = clean_unsw_infra(sc.nodes[name])
        boxes[name] = Observed(node_id=name, df=nodes[name], infra_report=reports[name])
        box = boxes[name]
        health = box.call_tool("row_health")
        labels = box.call_tool("label_histogram")
        schema = box.call_tool("schema_profile")
        unit = box.call_tool("conservation_check")["laws"]["dbytes_eq_dpkts_x_dmean"].get("median_ratio_lhs_over_rhs")
        med = box.call_tool("quantile_profile", cols=["dbytes"], label_filter="Normal")["quantiles"].get("dbytes", {}).get("p50")
        counts = labels["class_counts"]
        summary = dict(id=name, rows=health["n_rows"], bad=health["total_corrupted_rows"], unit=unit,
                       median=med, classes=len(counts), attacks=labels["binary_attack_rate"],
                       rare=sum(counts.get(c,0) for c in UNSW_RARE4_CLASSES), labels=counts,
                       missing=schema["missing_canonical"], fields=schema["n_cols"])
        emit(1, "基础统计完成", node=name, summary=summary)
    for name, box in boxes.items():
        mi[name] = box.call_tool("feature_label_mi")
    outliers = CoordinatorToolkit(boxes).compare_mi(mi)["top_cross_node_mi_outliers"]
    if outliers:
        strongest = outliers[0]
        emit(1, "跨节点互信息比较完成", feature=strongest["col"], values=strongest["per_node_mi_norm"])
    if mode == "rules":
        emit(2, "运行项目的固定规则基线与本地置信学习")
        merged, plan, audit = run_static_pipeline(nodes, reports)
    else:
        provider = ReplayLLMClient(source / "Ours-Full.jsonl") if replay else LiveClient(mode)

        class Traced:
            def __init__(self):
                self.json_retries = 0

            def get_usage_summary(self):
                return provider.get_usage_summary()

            def chat(self, *args, **kw):
                tag = kw.get("tag", "")
                target = next((n for n in nodes if tag.startswith("node_"+n+"_")), None)
                phase = 1 if target else 2
                emit(phase, "回放模型回复" if replay else "请求模型", node=target)
                res = provider.chat(*args, **kw)
                tools = [tc["function"]["name"] for tc in res.tool_calls]
                emit(phase, "模型已请求工具" if tools else "收到模型结论", node=target,
                     call=dict(tag=tag, tools=tools, tokens=res.total_tokens, seconds=round(res.latency_s,3)))
                return res

        result = run_full_mas(boxes, Traced(), label_filter="Normal", max_coord_rounds=3)
        plan = result["plan"]
        if plan.get("validation_failed") or not plan.get("actions"):
            raise ServiceError("模型未生成有效计划，已停止执行。可重试或选择归档复现。")
        emit(3, f"已校验 {len(plan['actions'])} 项治理动作，开始执行", rounds=result["coord_query_rounds"])
        merged, audit = execute_remediation_plan(nodes, plan)

    control = evaluate_control_plane(plan, sc.ground_truth, exec_audit=audit)
    counts = audit["per_node_final_rows"]
    rare = int(merged["attack_cat"].isin(UNSW_RARE4_CLASSES).sum())
    emit(3, "治理执行完成", steps=audit["steps"], counts=counts, control=control, rows=len(merged), rare=rare)
    scores = {}
    for i, clf in enumerate(("RF","HistGB")):
        emit(4+i, "训练并评估"+("随机森林" if i==0 else " HistGB"))
        metrics = evaluate_merged_training(merged, sc.test_df, classifiers=(clf,))[clf]
        scores[clf] = metrics["macro_f1"]
        emit(4+i, clf+" 评估完成", score=clf, metrics=metrics)
    actual = dict(rows=len(merged), rare=rare, **scores)
    if replay:
        expected = dict(rows=ref["audit"]["merged_rows"], rare=ref["downstream"]["rare4_kept"],
                        **{key: ref["downstream"][key]["macro_f1"] for key in scores})
        checks = dict(节点行数=counts == ref["audit"]["per_node_final_rows"],
                      执行计划=plan["actions"] == ref["plan"]["actions"],
                      模型回复数=provider.total_calls == ref["llm_meta"]["llm_usage"]["calls"])
        equal = actual == expected and all(checks.values())
        emit(6, "与归档结果一致" if equal else "与归档结果有差异", actual=actual, expected=expected,
             checks=checks, equal=equal)
    else:
        emit(6, "实验完成", actual=actual)


if __name__ == "__main__":
    started = time.monotonic()
    def emit(phase, message, **fields):
        event = dict(phase=phase, message=message, elapsed=round(time.monotonic()-started, 2), **fields)
        print(json.dumps(event, ensure_ascii=True, allow_nan=False), flush=True)

    try:
        run(sys.argv[1] if len(sys.argv)>1 else "replay", int(sys.argv[2]) if len(sys.argv)>2 else 100, emit)
    except Exception as exc:
        emit(-1, str(exc) if isinstance(exc, ServiceError) else f"计算中止（{type(exc).__name__}），请检查项目数据、依赖或返回格式。")
        sys.exit(1)
