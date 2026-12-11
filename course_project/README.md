# LLM 控制面 × Python 数据面：多源异构入侵检测数据协同治理

> **《网络空间安全实训》课程大作业**  
> 目录 1:1 映射“数据面（确定性计算与硬隔离）× 控制面（LLM 跨节点语义协商）× 实验面”，支持 **0 API 费用单命令离线回放验收**。

---

## 一、目录结构

```text
course_project/
├── env/
│   └── requirements.txt                  # 精确环境依赖锁表
├── report/
│   ├── report.md                         # 主技术报告
│   ├── highlights_transcript.md          # 多智能体真实协商高光实录
│   ├── qa_memo.md                        # 答辩追问 Q&A 备忘
│   └── 网络安全实训开题汇报_整改版.pptx   # 汇报 PPT
├── code/
│   ├── prompts/                          # 冻结通用提示词（已通过防泄漏审计）
│   │   ├── node_agent.md
│   │   ├── coordinator_agent.md
│   │   └── FROZEN_MANIFEST.json
│   ├── src/
│   │   ├── data_plane/                   # 纯 Python 确定性计算、隔离沙箱与白名单执行
│   │   │   ├── infra.py                  # 共享基础设施层（表头清洗 / ±Inf / 正则列名对齐）
│   │   │   ├── isolation.py              # assert_summary_safe 零原始行出域红线
│   │   │   ├── node_sandbox.py           # 单节点只读统计探针（7 个白名单工具）
│   │   │   ├── confident_learning.py     # 本地 3 折交叉验证置信学习
│   │   │   └── executor.py               # 白名单 Remediation Plan 校验与确定性执行器
│   │   ├── control_plane/                # LLM 控制面编排与跨节点摘要分析
│   │   │   ├── llm_client.py             # OpenAI 兼容客户端（无接触读取 Key + 脱敏重试）
│   │   │   ├── coord_tools.py            # 跨节点 Benign 锚点 / MI 异常 / 直方图比对工具
│   │   │   ├── agent_loop.py             # 统一多轮 tool-calling 与 JSON 重试循环
│   │   │   └── mas_runner.py             # Full / w/o Anchor / w/o Coordinator 编排入口
│   │   └── experiments/                  # 场景生成、基线对比、统计检验与画图
│   │       ├── scenario_gen.py           # 4 节点异构故障随机化注入
│   │       ├── baselines.py              # Raw-Merge / IForest / Global-CL / Static / Oracle
│   │       ├── evaluate.py               # 控制面精度 + 下游 RF/HistGB 盲测评估
│   │       ├── stats.py                  # Wilcoxon 符号秩检验 + Holm 多重校正
│   │       ├── run_benchmark.py          # 多 seed 实验主入口
│   │       ├── cicids_demo.py            # CICIDS-2017/2018 跨数据集零改动验证
│   │       └── make_figures.py           # 生成 5 张汇总图表
│   └── tests/                            # 离线验收与安全边界测试（9/9 PASSED）
│       ├── replay_client.py              # 零 API 费用的 JSONL 离线回放客户端
│       ├── test_e2e_replay.py            # seed_100 端到端回放 + 黄金 Plan 一致性校验
│       ├── test_isolation.py             # 硬隔离边界测试（禁止原始表/超长列表出域）
│       ├── test_executor.py              # 白名单动作校验与确定性执行顺序测试
│       ├── test_prompt_leak.py           # 冻结提示词零数据集先验泄漏审计
│       └── fixtures/seed_100/            # 回归夹具（Ours-Full.jsonl + plan + metrics）
└── results/
    ├── tables/                           # 汇总实验指标 CSV/JSON（main_table.csv 等）
    ├── figures/                          # 5 张核心汇总图（fig1 ~ fig5）
    └── sample_run/                       # seed_100 代表性协商轨迹与计划样本
```

---

## 二、快速验收（0 API 费用，离线秒跑）

```bash
# 1. 安装依赖（建议使用项目已验证的 Anaconda Python 3.14 环境）
pip install -r course_project/env/requirements.txt

# 2. 一键运行 9 项离线验收测试（含安全红线、防泄漏审计与 seed_100 全链路离线回放）
python -m pytest -v course_project/code/tests/

# 3. 仅基于汇总表重新生成 5 张论文级图表
python -m course_project.code.src.experiments.make_figures
```

---

## 三、完整真实验重跑命令（可选，需配置 `LLM_API_KEY`）

```bash
python -u -m course_project.code.src.experiments.run_benchmark --stage p4_baselines --seeds 100-109 --clean-seeds 200-202
python -u -m course_project.code.src.experiments.run_benchmark --stage p5_llm --seeds 100-109 --clean-seeds 200-202 --workers 4
python -u -m course_project.code.src.experiments.run_benchmark --stage p5_eval --seeds 100-109 --clean-seeds 200-202
python -u -m course_project.code.src.experiments.run_benchmark --stage p6_aggregate --seeds 100-109 --clean-seeds 200-202
python -u -m course_project.code.src.experiments.cicids_demo
```
