# LLM 控制面 × Python 数据面：面向多源异构入侵检测数据的多智能体协同治理

**运行实验台**　Windows 双击 [web/start.cmd](web/start.cmd)，或在项目根目录执行 `python -B web/server.py`。查看[实验模式、在线模型配置和投影操作](web/README.md)。

> **《网络空间安全实训》课程项目**  
> **核心主张**：在原始网络流量**零出域**的隐私约束下，多智能体协同的真正价值位于**控制面**（跨节点故障归因、局部作弊列识别与稀缺攻击保护决策），而非样本级外泄或重算；**LLM 负责跨节点语义推理与协商仲裁，Python 负责一切确定性统计计算、隔离沙箱与白名单执行。**

---

## 一、研究痛点：为什么多源 NIDS 数据不能简单合并清洗？

在跨网段/跨探针联合训练网络入侵检测模型（NIDS）时，直接拼接多源流表往往面临五类交织隐患。传统自动化方法或单一统计规则通常顾此失彼：

| 常见故障 / 分布挑战 | 传统方法局限 | 本方案（LLM 控制面 × Python 数据面）对策 |
|---|---|---|
| **残余语义别名与损坏行**（非正则覆盖别名、负物理量、`Inf`/嵌套表头） | 仅靠同名/正则匹配直接丢列；`Static-Pipeline` 别名准确率 **`0.00`** | 共享 `infra.py` 处理常规表头与 `±Inf`；LLM 结合 Benign 锚点分位数精准对齐残余别名（**`1.00`**） |
| **隐性量纲/单位漂移**（部分探针混用 `1000×`、`1024×`、`1/8` 比特/字节） | 按整表分位数拉齐会误伤攻击密度高的正常节点（`Static-Pipeline` 精确率仅 **`0.265`**） | 物理流守恒定律（`sbytes ≈ spkts×smean`）与 **Benign 正常流量锚点分位数**双重交叉印证（P/R/因子 **`1.00`**） |
| **单节点局部捷径（Shortcut）**（采集器标签派生列仅在单节点与攻击强相关） | 单节点特征选择会误当“强特征”，导致跨节点上线泛化崩塌 | 跨节点归一化互信息对比（`compare_mi` 稳健 z-score）一眼剥离单节点局部作弊列（准确率 **`1.00`**） |
| **Non-IID 长尾稀有类（`Rare-4`）**（`Analysis`/`Backdoor`/`Shellcode`/`Worms` 独占单节点） | `Global-CL` 无差别去噪直接误杀 **26.0%** 稀缺攻击样本；`Static-Pipeline` 将 Rare-4 RF 召回打成 **`0.0000`** | 全局直方图汇总识别稀缺宿节点，在置信学习与执行阶段强制注入 **`Rare-Exempt` 豁免**（**`100.0%`** 保留） |
| **合法突发攻击 vs 真故障混淆**（如突发 DDoS 占比 `0.06% → 77.4%`） | 固定阈值规则对 `CICIDS-2017` 干净时序分片误报率达 **`71.4% (5/7)`** | 零改动冻结提示词迁移至 `CICIDS-2017/2018`，实现干净分片 **`0.0% (0/7)`** 误报与真故障 **`100.0% (2/2)`** 检出 |

---

## 二、系统架构与三条代码级硬隔离红线

![系统总体架构图](results/figures/fig1_architecture.png)

系统严格按 **数据面（Data Plane）** 与 **控制面（Control Plane）** 解耦实现，目录结构与架构分层 **1:1 映射**：

1. **共享基础设施层（[`code/src/data_plane/infra.py`](code/src/data_plane/infra.py)，所有基线公平共用）**：自动剥离嵌套字符串表头、转换 `±Inf → NaN`、执行通用正则列名规范化。
2. **数据面隔离沙箱与确定性执行器（[`code/src/data_plane/`](code/src/data_plane/)）**：
   - **7 个只读节点探针**（`node_sandbox.py` + `confident_learning.py`）：`schema_profile`、`quantile_profile`、`conservation_check`、`label_histogram`、`feature_label_mi`、`row_health`、`confident_learning`（3 折交叉验证，可疑样本索引严格留存节点本地）。
   - **硬隔离红线（`isolation.py`）**：所有返回摘要强制经过 `assert_summary_safe()` 白名单递归审计，拦截任何 `DataFrame`、`Series`、`ndarray`、敏感键名（`row_indices` / `raw_rows` 等）及超长列表（`>80`）。
   - **确定性执行器（`executor.py`）**：严格校验 Coordinator 输出的 JSON 治理计划并按固定顺序执行白名单动作：`rename_columns → drop_rows → rescale → drop_column → local_cl_clean → quarantine_node → no_op`。
3. **控制面推理与跨节点协商（[`code/src/control_plane/`](code/src/control_plane/)）**：
   - 各 `Node Agent` 独立巡检本地沙箱并上报结构化疑点；
   - `Coordinator Agent` 基于摘要聚合工具（`compare_anchor_quantiles`、`compare_mi`、`aggregate_histograms`）发起有界追问（`query_node`，典型闭环：**先锁定作弊列 → 排除作弊列并豁免全局稀有类后重跑各节点 `confident_learning`**），最终输出附带数值 `evidence` 的可执行计划。
4. **冻结零泄漏通用提示词（[`code/prompts/`](code/prompts/)）**：仅含 `node_agent.md` 与 `coordinator_agent.md` 两套通用提示词，不含任何数据集名、列名、缩放因子、节点编号或阈值字面量（已通过 `test_prompt_leak.py` 与 SHA256 锁定）。

---

## 三、核心实验结果与诚实分析

### 1. UNSW-NB15 主实验（10 个随机盲测场景 `seed 100–109`，官方 `unsw_test` 175,341 行评估）

![主实验 10 类 Macro-F1 对比](results/figures/fig2_main_results.png)

| 方法组 | RF Macro-F1 (Mean±SD) | RF Rare-4 Recall | HistGB Macro-F1 (Mean±SD) | HistGB Rare-4 Recall | Rare-4 训练保留率 |
|---|---:|---:|---:|---:|---:|
| `Raw-Merge` | `0.4857 ± 0.0029` | `0.2186` | `0.4419 ± 0.0077` | `0.2153` | `100.0%` |
| `IForest-Clean` | `0.4839 ± 0.0049` | `0.2193` | `0.4374 ± 0.0047` | `0.2141` | `99.4%` |
| `Global-CL` | `0.4799 ± 0.0162` | `0.2003` | `0.4398 ± 0.0109` | `0.2030` | **`74.0%`** |
| `Static-Pipeline`（同工具无 LLM） | `0.4158 ± 0.0013` | **`0.0000`** | `0.4131 ± 0.0041` | **`0.0156`** | `88.8%` |
| `Ours w/o Coordinator` | `0.5269 ± 0.0065`\* | `0.2966`\* | `0.4726 ± 0.0077`\* | `0.1985` | `94.4%` |
| `Ours w/o Anchor` | `0.5124 ± 0.0111` | `0.2200` | `0.4663 ± 0.0114` | `0.1670` | `100.0%` |
| **`Ours (Full)`** | **`0.5173 ± 0.0033`** | **`0.2224`** | **`0.4700 ± 0.0041`** | **`0.1719`** | **`100.0%`** |
| `Oracle-Clean`（真值上界） | `0.5185 ± 0.0030` | `0.2256` | `0.4739 ± 0.0071` | `0.1812` | `100.0%` |

- **配对统计显著性**：在单侧 Wilcoxon 符号秩检验 + Holm 多重校正下，`Ours (Full)` 在 RF 与 HistGB 上均 **10/10 全胜**全部 4 个非 LLM 基线（`p_raw = 0.000977`，`p_holm = 0.0068 < 0.01`，`rank_biserial_r = 1.0`），相对同工具规则基线 `Static-Pipeline` 提升 **`+0.1015`**（RF）与 **`+0.0569`**（HistGB），并紧贴真值上界 `Oracle-Clean`。
- **关于 `Ours w/o Coordinator` 分数虚高（\*）的诚实解释**：去掉协调器后，系统**控制面全面失效**（单位漂移/别名/脏行修复率均为 `0.00`，噪声节点召回仅 `0.10`）；未修复的 `1000×/1024×` 漂移意外把约 29% 的多数类攻击样本推离测试分布，变相起到了“多数类降采样”效应从而推高了 RF Macro-F1。这反向印证了必须同时评估**控制面精度**与 **`Oracle-Clean` 上界**。

### 2. 控制面治理精度、稀缺类保护与稳定性

![消融与控制面安全精度矩阵](results/figures/fig3_ablation_control_plane.png)

| 方法组 | 单位漂移 P / R / 因子 | 作弊列精确率 | 残余别名准确率 | 噪声节点召回 / 误报 | 样本级 Noise F1 | 脏行修复 | Node D 误处置(总计/10) | 平均 Tokens / 追问轮 / 耗时 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `Static-Pipeline` | `0.265 / 1.00 / 0.608` | `1.00` | `0.00` | `1.00 / 10` | `0.7947` | `1.00` | **`100`** | `0 / 0 / <1s` |
| `Ours w/o Coordinator` | `0.000 / 0.00 / 0.000` | `1.00` | `0.00` | `0.10 / 7` | `0.0808` | `0.00` | **`5`** | `41.1k / 0.0 / 172.6s` |
| `Ours w/o Anchor` | `0.900 / 0.90 / 0.900` | `0.90` | `0.90` | `0.70 / 0` | `0.5554` | `0.90` | `0` | `68.6k / 0.7 / 127.2s` |
| **`Ours (Full)`** | **`1.000 / 1.00 / 1.000`** | **`1.00`** | **`1.00`** | **`1.00 / 0`** | **`0.7947`** | **`1.00`** | **`0`** | `63.4k / 1.2 / 136.4s` |

- **稳定性（`seed 100–102 × 3` 重复）**：`seed 100` 与 `seed 101` 实现 `3/3`（`100%`）计划完全一致，`seed 102` 第 3 次偶发跳过 1 轮 CL 追问，3 场景平均两两计划一致率为 **`77.8%`**（`8/9` 完整命中核心治理动作）。
- **干净对照边界（`seed 200–202`）**：在无任何故障注入的 3 个干净场景上，因缺少高噪对照节点，10 类小样本 Node D 的相对高不确定度触发了 `local_cl_clean`（`clean_control_fpr = 1.0`）；但得益于 `Rare-Exempt` 保护，Node D 的 1,682 条 Rare-4 样本仍保持 **100.0% 零损失**。

### 3. 跨数据集零改动验证（CICIDS-2017 / CICIDS-2018）

![CICIDS-2017 突发 DDoS vs 真故障归因热力图](results/figures/fig5_cicids_burst_vs_fault.png)

- **突发 DDoS vs 真故障归因（`CICIDS-2017` 9 分片）**：在提示词 SHA256 **零改动**条件下，面对 DDoS 占比 `0.06% → 77.43%` 的剧烈时序漂移与跨天周二纯 Benign 分片（`slice_9`），`Static-Pipeline` 误报 **`5/7`（`FPR = 71.4%`）**，而 `Ours (Full)` 实现 **`0/7`（`FPR = 0.0%`）零误报与 `2/2`（`TPR = 100.0%`）真故障检出**（4 次 LLM 调用，59,783 tokens，0 次 JSON 重试）。
- **跨版本基础设施体检（`CICIDS-2018`）**：`infra.py` 自动清除第 `413` 行嵌套字符串表头与 `349` 个 `Inf` 单元格，并将 `CIC17 ↔ CIC18` 正则可对齐特征从原始精确交集 **28 列**提升至 **78 列**。

---

## 四、仓库目录结构

```text
.
├── env/
│   └── requirements.txt                  # 精确环境依赖锁表
├── report/
│   ├── report.md                         # 完整技术主报告
│   ├── highlights_transcript.md          # 多智能体真实协商高光实录
│   ├── qa_memo.md                        # 答辩高频追问 Q&A 备忘录
│   └── 网络安全实训开题汇报_整改版.pptx   # 汇报 PPT
├── code/
│   ├── prompts/                          # 冻结通用提示词与 SHA256 清单
│   │   ├── node_agent.md
│   │   ├── coordinator_agent.md
│   │   └── FROZEN_MANIFEST.json
│   ├── src/
│   │   ├── data_plane/                   # 隔离沙箱、本地置信学习与白名单执行器
│   │   │   ├── infra.py
│   │   │   ├── isolation.py
│   │   │   ├── node_sandbox.py
│   │   │   ├── confident_learning.py
│   │   │   └── executor.py
│   │   ├── control_plane/                # LLM 客户端、工具循环与跨节点协调器
│   │   │   ├── llm_client.py
│   │   │   ├── coord_tools.py
│   │   │   ├── agent_loop.py
│   │   │   └── mas_runner.py
│   │   └── experiments/                  # 场景注入、基线、统计检验与绘图脚本
│   │       ├── scenario_gen.py
│   │       ├── baselines.py
│   │       ├── evaluate.py
│   │       ├── stats.py
│   │       ├── run_benchmark.py
│   │       ├── cicids_demo.py
│   │       └── make_figures.py
│   └── tests/                            # 离线单测 + seed_100 端到端零费用回放（9/9 PASSED）
│       ├── conftest.py
│       ├── replay_client.py              # JSONL 离线回放客户端（0 API 调用）
│       ├── test_e2e_replay.py            # 回放 seed_100 并逐字段核对黄金 Plan 与清洗结果
│       ├── test_isolation.py
│       ├── test_executor.py
│       ├── test_prompt_leak.py
│       └── fixtures/seed_100/
├── results/
│   ├── tables/                           # 汇总指标 CSV/JSON（main_table.csv / stats.json 等）
│   ├── figures/                          # 5 张汇总图表（fig1 ~ fig5）
│   └── sample_run/                       # seed_100 代表性协商实录、计划与评估结果
└── data/                                 # UNSW-NB15 / CICIDS 数据目录（运行时只读）
```

---

## 五、快速开始与离线验收

### 1. 环境安装与零费用单命令验收（无需 API Key / 网络）

```bash
# 安装依赖
pip install -r env/requirements.txt

# 运行全套 9 项测试：安全隔离边界 + 执行器白名单 + 提示词防泄漏 + seed_100 端到端离线回放
python -m pytest -v code/tests/

# 仅基于汇总数据表重新生成 5 张论文级图表（输出至 results/figures/）
cd code && python -m src.experiments.make_figures
```

> `test_e2e_replay.py` 通过 `ReplayLLMClient` 重放 `code/tests/fixtures/seed_100/Ours-Full.jsonl`，在 **0 API 费用**下完整跑通 4 节点诊断、Coordinator 跨节点追问（1 轮，10 次模拟调用，0 次 JSON 重试）、黄金 Plan 一致性比对及确定性数据清洗（清除 `node_3` 355 条损坏行、全局剥离作弊列并 100% 保留 Rare-4）。

### 2. 完整实验重跑（可选，需配置兼容 OpenAI 接口的 `LLM_API_KEY`）

```bash
export LLM_API_KEY="your-api-key"   # Windows PowerShell: $env:LLM_API_KEY="your-api-key"
cd code
python -u -m src.experiments.run_benchmark --stage p4_baselines --seeds 100-109 --clean-seeds 200-202
python -u -m src.experiments.run_benchmark --stage p5_llm --seeds 100-109 --clean-seeds 200-202 --workers 4
python -u -m src.experiments.run_benchmark --stage p5_eval --seeds 100-109 --clean-seeds 200-202
python -u -m src.experiments.run_benchmark --stage p6_aggregate --seeds 100-109 --clean-seeds 200-202
python -u -m src.experiments.cicids_demo
```

---

## 六、相关文档与交付材料

- [技术主报告（report/report.md）](report/report.md)
- [多智能体协商高光实录（report/highlights_transcript.md）](report/highlights_transcript.md)
- [答辩高频追问 Q&A 备忘（report/qa_memo.md）](report/qa_memo.md)
- [期中汇报 PPT（report/网络安全实训开题汇报_整改版.pptx）](report/网络安全实训开题汇报_整改版.pptx)
