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
    nodes, boxes, reports = {}, {}, {}
    labels = {
        "diagnose": "节点智能体开始诊断", "report": "完成本地诊断，暂存报告", "upload": "汇集所有节点的报告与统计摘要",
        "compare": "比较正常流量分位数、互信息和类别分布", "query": "协调器向本地沙箱发出追问",
        "reply": "沙箱向协调器返回复查摘要", "validate": "校验动作白名单、参数和证据",
        "accepted": "执行器复核通过，按固定顺序处理", "apply": "执行动作", "applied": "动作完成",
        "merge": "合并治理后的数据分区", "rules_compare": "固定规则比较互信息", "rules_noise": "固定规则完成本地置信学习",
    }
    tools = {"schema_profile": "检查字段结构", "row_health": "检测损坏记录",
             "conservation_check": "核对字节守恒", "label_histogram": "统计类别分布",
             "quantile_profile": "计算分位数", "feature_label_mi": "计算特征互信息", "confident_learning": "复查标签置信度"}

    def summary(name, stats):
        health, hist, schema = (stats[k] for k in ("row_health", "label_histogram", "schema_profile"))
        counts = hist["class_counts"]
        return dict(id=name, rows=health["n_rows"], bad=health["total_corrupted_rows"],
                    unit=stats["conservation_check"]["laws"]["dbytes_eq_dpkts_x_dmean"].get("median_ratio_lhs_over_rhs"),
                    median=stats["quantile_profile"]["quantiles"].get("dbytes", {}).get("p50"),
                    classes=len(counts), attacks=hist["binary_attack_rate"], labels=counts,
                    rare=sum(counts.get(c,0) for c in UNSW_RARE4_CLASSES),
                    missing=schema["missing_canonical"], fields=schema["n_cols"])

    def event(kind, **data):
        # Whitelist the aggregate fields sent to the UI, never the full model packet.
        if "summaries" in data:
            data["summary"] = summary(data["node"], data.pop("summaries"))
        if "comparison" in data:
            outliers = data.pop("comparison")["top_cross_node_mi_outliers"]
            if outliers:
                data.update(feature=outliers[0]["col"], values=outliers[0]["per_node_mi_norm"])
        if "options" in data:
            opts = data.pop("options")
            data["options"] = {k: opts[k] for k in ("exclude_cols", "exempt_classes", "label_filter") if k in opts}
        if "response" in data:
            out = data.pop("response")
            if "suspected_noise_rate" in out:
                data.update(noise=out["suspected_noise_rate"], confidence=out["mean_self_confidence"])
            data["fields_returned"] = list(out)
        if "outcome" in data:
            result = data.pop("outcome")
            keys = ("action", "node", "rows_removed", "rows_remaining", "factor", "rows_excluded",
                    "applied_mapping", "cols", "col", "dropped_from_nodes", "exempt_classes", "rule")
            data.update({k: result[k] for k in keys if k in result})
        phase = 1 if kind in ("diagnose", "report", "upload") else 3 if kind in ("accepted","apply","applied","merge") else 2
        emit(phase, labels[kind], kind=kind, **data)

    class Observed(NodeSandbox):
        def call_tool(self, tool_name, **kw):
            phase = 2 if coordinating else 1
            emit(phase, tools.get(tool_name, "运行本地工具"), node=self.node_id, tool=tool_name, kind="tool")
            return super().call_tool(tool_name, **kw)

    coordinating = False
    for name in sorted(sc.nodes):
        nodes[name], report = clean_unsw_infra(sc.nodes[name])
        reports[name] = report
        boxes[name] = Observed(node_id=name, df=nodes[name], infra_report=report)
        emit(1, "完成基础清理与字段规范化", node=name, kind="infra", rows_in=report.rows_in,
             rows_out=report.rows_out, mapped=len(report.regex_mapped), headers=report.bad_header_rows,
             invalid=report.corrupted_numeric_rows)
    if mode == "rules":
        for name, box in boxes.items():
            stats = {k: box.call_tool(k) for k in ("schema_profile", "row_health", "label_histogram",
                                                   "conservation_check", "quantile_profile")}
            emit(1, "采集固定规则对照的节点统计", node=name, kind="profile", summary=summary(name,stats))
        emit(2, "固定规则按整表分位数与阈值决策", kind="rules")
        merged, plan, audit = run_static_pipeline(nodes, reports, on_event=event)
    else:
        provider = ReplayLLMClient(source / "Ours-Full.jsonl") if replay else LiveClient(mode)

        class Traced:
            def __init__(self):
                self.json_retries = 0

            def get_usage_summary(self):
                return provider.get_usage_summary()

            def chat(self, *args, **kw):
                nonlocal coordinating
                tag = kw.get("tag", "")
                target = next((n for n in nodes if tag.startswith("node_"+n+"_")), None)
                phase = 1 if target else 2
                coordinating = target is None
                emit(phase, "节点智能体分析本地证据" if target else "协调智能体研判汇总证据",
                     node=target, kind="agent" if target else "decide")
                res = provider.chat(*args, **kw)
                tools = [tc["function"]["name"] for tc in res.tool_calls]
                emit(phase, "模型已请求工具" if tools else "收到模型结论", node=target,
                     kind="response", call=dict(tag=tag, tools=tools, tokens=res.total_tokens, seconds=round(res.latency_s,3)))
                return res

        result = run_full_mas(boxes, Traced(), label_filter="Normal", max_coord_rounds=3, on_event=event)
        plan = result["plan"]
        if plan.get("validation_failed") or not plan.get("actions"):
            raise ServiceError("模型未生成有效计划，已停止执行。可重试或选择归档复现。")
        emit(3, f"已校验 {len(plan['actions'])} 项治理动作，提交执行器", kind="plan", rounds=result["coord_query_rounds"],
             actions=[dict(action=a["action"], node=a.get("node")) for a in plan["actions"]])
        merged, audit = execute_remediation_plan(nodes, plan, on_event=event)

    control = evaluate_control_plane(plan, sc.ground_truth, exec_audit=audit)
    counts = audit["per_node_final_rows"]
    rare = int(merged["attack_cat"].isin(UNSW_RARE4_CLASSES).sum())
    emit(3, "治理执行完成", kind="merged", steps=audit["steps"], counts=counts, control=control, rows=len(merged), rare=rare)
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
