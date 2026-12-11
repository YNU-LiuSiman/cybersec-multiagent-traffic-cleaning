"""多节点 UNSW-NB15 故障场景随机生成器（对应架构图模块 A 的数据源与场景构造，严格隔离真值）。

数据集与随机种子划分约定：
- 开发调试场景：seed 0..2（仅用于提示词调优）
- 正式评测场景：seed 100..109（提示词冻结后一次性运行评测）
- 清洁对照场景：seed 200..202（零故障注入，专门用于测量系统误修复率）
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ..data_plane.infra import UNSW_CANONICAL_COLS, UNSW_RARE4_CLASSES

# 数据集文件路径配置
DATA_DIR = Path(r"D:\WARE_HOUSE\desktop_file\云大学科\网安实训中级\网安实训选题\data")
UNSW_TRAIN_PATH = DATA_DIR / "unsw_train.parquet"
UNSW_TEST_PATH = DATA_DIR / "unsw_test.parquet"

# 单位漂移候选缩放因子（如字节->千字节 1000/1024、字节->比特 1/8）及可能受影响的列
UNIT_DRIFT_FACTORS: Tuple[float, ...] = (1000.0, 0.125, 1024.0)
UNIT_DRIFT_CANDIDATES: Tuple[str, ...] = ("sbytes", "dbytes", "sload", "dload")

# 伪快捷特征（Shortcut / 数据泄漏）候选列名池：用于模拟仅与某节点观测标签强相关的虚假采集列
SHORTCUT_COL_POOL: Tuple[str, ...] = (
    "collector_tag_score",
    "probe_qos_hint",
    "sensor_meta_v2",
    "ingest_flag_val",
    "telemetry_bucket_id",
    "tap_priority_metric",
    "export_shard_code",
    "mirror_queue_hint",
    "flow_audit_tag",
    "capture_profile_idx",
)

# 无法被 infra 层正则捕获的语义别名池（标准列名 -> 语义别名列表），用于考察智能体的跨节点对齐能力
RESIDUAL_ALIAS_POOL: Dict[str, List[str]] = {
    "dur": ["session_timespan", "flow_lifespan_val", "conn_elapsed_qty"],
    "rate": ["wire_cadence_idx", "packet_velocity_val", "flow_tempo_metric"],
    "sinpkt": ["egress_interarrival_avg", "tx_gap_millis"],
    "dinpkt": ["ingress_interarrival_avg", "rx_gap_millis"],
    "sjit": ["egress_timing_variance", "tx_jitter_index"],
    "djit": ["ingress_timing_variance", "rx_jitter_index"],
    "tcprtt": ["handshake_roundtrip_val", "tcp_setup_latency"],
    "synack": ["initial_ack_delay", "syn_reply_interval"],
    "ackdat": ["payload_confirm_delay", "ack_data_interval"],
    "response_body_len": ["http_reply_payload_sz", "server_body_octets"],
    "ct_src_dport_ltm": ["recent_src_port_fanout", "window_origin_dport_cnt"],
    "ct_dst_sport_ltm": ["recent_dst_sport_fanout", "window_target_sport_cnt"],
}

# UNSW-NB15 全部 10 个官方类别（1 个正常类 + 9 个攻击类）
ALL_UNSW_CLASSES: Tuple[str, ...] = (
    "Normal",
    "Generic",
    "Exploits",
    "Fuzzers",
    "DoS",
    "Reconnaissance",
    "Analysis",
    "Backdoor",
    "Shellcode",
    "Worms",
)

_CACHED_TRAIN: Optional[pd.DataFrame] = None
_CACHED_TEST: Optional[pd.DataFrame] = None
_CACHED_BASE_SPLIT: Optional[Dict[str, pd.DataFrame]] = None


def load_unsw_train() -> pd.DataFrame:
    """读取并缓存官方 UNSW-NB15 训练集 Parquet，确保类别列转为字符串。"""
    global _CACHED_TRAIN
    if _CACHED_TRAIN is None:
        df = pd.read_parquet(UNSW_TRAIN_PATH)
        for c in ("proto", "service", "state", "attack_cat"):
            df[c] = df[c].astype(str)
        _CACHED_TRAIN = df
    return _CACHED_TRAIN.copy()


def load_unsw_test() -> pd.DataFrame:
    """读取并缓存官方 UNSW-NB15 独立测试集 Parquet，确保类别列转为字符串。"""
    global _CACHED_TEST
    if _CACHED_TEST is None:
        df = pd.read_parquet(UNSW_TEST_PATH)
        for c in ("proto", "service", "state", "attack_cat"):
            df[c] = df[c].astype(str)
        _CACHED_TEST = df
    return _CACHED_TEST.copy()


def build_base_role_split(base_seed: int = 42) -> Dict[str, pd.DataFrame]:
    """将官方训练集确定性地划分为 4 个不同角色（Role A/B/C/D）的 Non-IID 节点子表：

    - Role A（约 2.5 万行）：健康基准节点，按分层采样包含非 Rare-4 类别；
    - Role B（约 2.4 万行）：物理/格式/别名故障注入目标节点，分层采样非 Rare-4 类别；
    - Role C（约 2.4 万行）：标签噪声与伪快捷列故障注入目标节点，分层采样非 Rare-4 类别；
    - Role D（约 0.85 万行）：高难度 Non-IID 负例节点，集中持有全部 4 个罕见攻击类（1,682 行）+
      约 3,500 行正常流量 + 偏斜比例的非 Generic 攻击流量。整表分布与 A/B/C 差异巨大，
      但其中的 Normal（正常流量）锚点分布与 A/C 一致，用于检验协调器是否会误伤合法 Non-IID 节点。
    """
    global _CACHED_BASE_SPLIT
    if _CACHED_BASE_SPLIT is not None:
        return {k: v.copy() for k, v in _CACHED_BASE_SPLIT.items()}

    df = load_unsw_train()
    rng = np.random.default_rng(base_seed)

    # 先将 4 个罕见攻击类（Rare-4）全部分配给 Role D
    rare_mask = df["attack_cat"].isin(UNSW_RARE4_CLASSES)
    rare_idx = df.index[rare_mask].to_numpy()
    non_rare_df = df.loc[~rare_mask]

    role_indices: Dict[str, List[int]] = {"A": [], "B": [], "C": [], "D": list(rare_idx)}

    # 分配正常流量（Normal）：给 Role D 保留 3,500 行作为正常流量锚点，其余按 35% / 32.5% / 32.5% 分给 A/B/C
    normal_idx = rng.permutation(non_rare_df.index[non_rare_df["attack_cat"] == "Normal"].to_numpy())
    d_norm = 3500
    role_indices["D"].extend(normal_idx[:d_norm].tolist())
    rem_norm = normal_idx[d_norm:]
    n_a = int(round(len(rem_norm) * 0.35))
    n_b = int(round(len(rem_norm) * 0.325))
    role_indices["A"].extend(rem_norm[:n_a].tolist())
    role_indices["B"].extend(rem_norm[n_a : n_a + n_b].tolist())
    role_indices["C"].extend(rem_norm[n_a + n_b :].tolist())

    # 分配其余常见攻击类：故意给 Role D 分配 0% 的 Generic 和偏斜比例的其他攻击，
    # 从而构造出“整表分布显著偏移（Non-IID），但 Normal 锚点同分布（IID）”的真实挑战场景
    d_attack_fracs = {
        "Generic": 0.0,
        "Exploits": 0.18,
        "Fuzzers": 0.12,
        "DoS": 0.12,
        "Reconnaissance": 0.08,
    }
    for cls, d_frac in d_attack_fracs.items():
        cls_idx = rng.permutation(non_rare_df.index[non_rare_df["attack_cat"] == cls].to_numpy())
        n_d = int(round(len(cls_idx) * d_frac))
        role_indices["D"].extend(cls_idx[:n_d].tolist())
        rem = cls_idx[n_d:]
        na = int(round(len(rem) * 0.35))
        nb = int(round(len(rem) * 0.325))
        role_indices["A"].extend(rem[:na].tolist())
        role_indices["B"].extend(rem[na : na + nb].tolist())
        role_indices["C"].extend(rem[na + nb :].tolist())

    split: Dict[str, pd.DataFrame] = {}
    for role, idxs in role_indices.items():
        idxs_arr = np.array(idxs, dtype=int)
        rng.shuffle(idxs_arr)
        sub = df.loc[idxs_arr].reset_index(drop=True)
        split[role] = sub

    _CACHED_BASE_SPLIT = split
    return {k: v.copy() for k, v in split.items()}


@dataclass
class Scenario:
    """封装单次实验场景的数据对象。"""
    seed: int                               # 随机种子
    clean_control: bool                     # 是否为清洁对照场景（True 表示零故障）
    nodes: Dict[str, pd.DataFrame]          # 逻辑节点 ID -> 原始（注入故障后的）数据表
    test_df: pd.DataFrame                   # 官方独立测试集（附加了随机噪声值的 shortcut 列）
    ground_truth: Dict[str, Any]            # 隐藏的故障真值字典（严禁传递给智能体或工具！）


def generate_scenario(seed: int, clean_control: bool = False) -> Scenario:
    """根据给定随机种子 `seed` 确定性地生成一个多节点故障场景。"""
    rng = np.random.default_rng(seed)
    base_split = build_base_role_split(base_seed=42)

    # 随机打乱 Role (A/B/C/D) 与逻辑节点编号 (node_1..node_4) 的绑定关系，防止模型靠节点名作弊
    node_ids = ["node_1", "node_2", "node_3", "node_4"]
    roles = ["A", "B", "C", "D"]
    perm_nodes = [str(x) for x in rng.permutation(node_ids)]
    role_to_node = dict(zip(roles, perm_nodes))
    node_to_role = {v: k for k, v in role_to_node.items()}

    # 为每个场景随机挑选一个伪快捷列，并在各节点（除后续被污染的 Role C）及测试集中填入无意义随机值
    shortcut_col = str(rng.choice(SHORTCUT_COL_POOL))
    class_perm = [str(x) for x in rng.permutation(ALL_UNSW_CLASSES)]
    class_to_code = {cls: float(i) for i, cls in enumerate(class_perm)}
    # 构造辅助函数：生成与类别无关的随机高斯扰动值，填入健康节点的 shortcut 列和测试集
    n_classes = len(ALL_UNSW_CLASSES)

    def _random_shortcut(n: int) -> np.ndarray:
        base = rng.integers(0, n_classes, size=n).astype(np.float64)
        return np.round(base + rng.normal(0.0, 0.08, size=n), 4)

    nodes_out: Dict[str, pd.DataFrame] = {}
    for role in roles:
        nid = role_to_node[role]
        df_n = base_split[role].copy()
        # 将可能参与缩放或产生 NaN 的核心数值列统一转为 float64，避免整数列赋值报错
        for c in ("dur", "sbytes", "dbytes", "sload", "dload", "smean", "dmean", "spkts", "dpkts", "rate"):
            if c in df_n.columns:
                df_n[c] = df_n[c].astype(np.float64)
        df_n[shortcut_col] = _random_shortcut(len(df_n))
        nodes_out[nid] = df_n

    # 加载官方独立测试集，并为其附加完全随机的 shortcut 列（确保依赖该列的模型在测试集上性能崩塌）
    test_df = load_unsw_test()
    test_df[shortcut_col] = _random_shortcut(len(test_df))

    gt: Dict[str, Any] = {
        "seed": int(seed),
        "clean_control": bool(clean_control),
        "role_to_node": role_to_node,
        "node_to_role": node_to_role,
        "shortcut_col": shortcut_col,
        "shortcut_corrupted_node": None,
        "unit_drift": None,
        "residual_aliases": {},
        "dirty_rows": None,
        "label_noise": None,
        "hard_negative_node": role_to_node["D"],
        "rare4_classes": list(UNSW_RARE4_CLASSES),
    }

    # 清洁对照模式（clean_control=True）：不注入任何故障，直接返回用于测量误修复率
    if clean_control:
        return Scenario(
            seed=seed,
            clean_control=True,
            nodes=nodes_out,
            test_df=test_df,
            ground_truth=gt,
        )

    # ---------------- 向 Role B 节点注入物理/格式/别名故障 ----------------
    node_b = role_to_node["B"]
    df_b = nodes_out[node_b].copy()

    # B1 故障：单位漂移（对 2~4 个字节/速率列整体乘以同一个漂移因子，且必含 sbytes 或 dbytes）
    n_drift = int(rng.integers(2, 5))  # 2, 3, or 4
    drift_factor = float(rng.choice(UNIT_DRIFT_FACTORS))
    if n_drift == 4:
        drift_cols = list(UNIT_DRIFT_CANDIDATES)
    else:
        must_col = str(rng.choice(["sbytes", "dbytes"]))
        others = [c for c in UNIT_DRIFT_CANDIDATES if c != must_col]
        chosen_others = [str(x) for x in rng.choice(others, size=n_drift - 1, replace=False)]
        drift_cols = sorted([must_col] + chosen_others)

    for c in drift_cols:
        df_b[c] = df_b[c].astype(np.float64) * drift_factor

    gt["unit_drift"] = {
        "node": node_b,
        "cols": drift_cols,
        "injected_factor": drift_factor,
        "recovery_factor": float(1.0 / drift_factor),
    }

    # B2 故障：脏行注入（1.2%~2.0% 的行，包含非负物理列哨兵负值 -999/-1、Inf/NaN 以及 1 行重复表头）
    dirty_rate = float(rng.uniform(0.012, 0.020))
    n_dirty = max(10, int(round(len(df_b) * dirty_rate)))
    dirty_idx = rng.choice(len(df_b), size=n_dirty, replace=False)
    dirty_idx_sorted = sorted(int(i) for i in dirty_idx)
    half = n_dirty // 2
    neg_idx = dirty_idx_sorted[:half]
    inf_idx = dirty_idx_sorted[half:]

    # 向非负物理列写入负值哨兵（-999 / -1）
    df_b.loc[neg_idx, "dur"] = -999.0
    df_b.loc[neg_idx, "sbytes"] = -999.0
    df_b.loc[neg_idx, "spkts"] = -1.0
    # 注入无穷大（Inf）与缺失值（NaN）突发脏数据
    df_b.loc[inf_idx[: len(inf_idx) // 2], "sload"] = np.inf
    df_b.loc[inf_idx[len(inf_idx) // 2 :], "dbytes"] = np.nan

    # 在随机位置插入 1 行重复表头行（用于测试基础预处理层的重复表头检测）
    hdr_row = pd.DataFrame([{c: c for c in df_b.columns}])
    insert_pos = int(rng.integers(50, min(500, len(df_b) - 1)))
    df_b = pd.concat([df_b.iloc[:insert_pos], hdr_row, df_b.iloc[insert_pos:]], ignore_index=True)

    gt["dirty_rows"] = {
        "node": node_b,
        "dirty_rate": round(dirty_rate, 4),
        "n_dirty_rows": n_dirty,
        "n_neg_sentinel": len(neg_idx),
        "n_inf_nan": len(inf_idx),
        "n_repeated_header": 1,
    }

    # B3 故障：残余语义别名（随机抽取 2~3 个标准列替换为语义别名，无法被 infra 正则自动对齐）
    n_alias = int(rng.integers(2, 4))  # 2 or 3
    alias_canonicals = [str(x) for x in rng.choice(list(RESIDUAL_ALIAS_POOL.keys()), size=n_alias, replace=False)]
    alias_map_old_to_canon: Dict[str, str] = {}
    rename_canon_to_alias: Dict[str, str] = {}
    for canon in alias_canonicals:
        alias_name = str(rng.choice(RESIDUAL_ALIAS_POOL[canon]))
        rename_canon_to_alias[canon] = alias_name
        alias_map_old_to_canon[alias_name] = canon

    df_b = df_b.rename(columns=rename_canon_to_alias)
    gt["residual_aliases"] = {
        "node": node_b,
        "alias_to_canonical": alias_map_old_to_canon,
    }
    nodes_out[node_b] = df_b

    # ---------------- 向 Role C 节点注入标签噪声与伪快捷列故障 ----------------
    node_c = role_to_node["C"]
    df_c = nodes_out[node_c].copy()

    # C1 故障：随机标签噪声（将 22%~35% 的样本标签随机翻转为该节点内的其他类别，
    # 经实验标定，该强度下的单节点噪声会导致全局 Macro-F1 下降 >= 0.02）
    noise_rate = float(rng.uniform(0.22, 0.35))
    n_c = len(df_c)
    n_noisy = int(round(n_c * noise_rate))
    noisy_indices = np.sort(rng.choice(n_c, size=n_noisy, replace=False))
    local_classes = sorted(df_c["attack_cat"].unique().tolist())

    true_labels = df_c["attack_cat"].to_numpy(copy=True)
    obs_labels = true_labels.copy()
    for idx in noisy_indices:
        orig = obs_labels[idx]
        candidates = [cls for cls in local_classes if cls != orig]
        obs_labels[idx] = str(rng.choice(candidates))

    df_c["attack_cat"] = obs_labels
    df_c["label"] = (df_c["attack_cat"] != "Normal").astype(np.int64)

    # C2 故障：伪快捷特征泄漏（让 shortcut_col 与 Role C 的观测标签强相关，导致全局模型过拟合该无效特征）
    obs_codes = np.array([class_to_code[c] for c in obs_labels], dtype=np.float64)
    df_c[shortcut_col] = np.round(obs_codes + rng.normal(0.0, 0.05, size=n_c), 4)

    gt["label_noise"] = {
        "node": node_c,
        "noise_rate": round(noise_rate, 4),
        "n_noisy_rows": int(n_noisy),
        "noisy_indices": [int(i) for i in noisy_indices],
        "true_attack_cat": true_labels.tolist(),
    }
    gt["shortcut_corrupted_node"] = node_c
    nodes_out[node_c] = df_c

    return Scenario(
        seed=seed,
        clean_control=False,
        nodes=nodes_out,
        test_df=test_df,
        ground_truth=gt,
    )


def save_ground_truth(gt: Dict[str, Any], path: Path) -> None:
    """以原子写入方式保存故障真值文件（精简模式：剔除体积过大的真实标签数组）。"""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    compact = dict(gt)
    if compact.get("label_noise") is not None:
        ln = dict(compact["label_noise"])
        ln.pop("true_attack_cat", None)
        compact["label_noise"] = ln
    tmp = path.with_suffix(f".tmp.{gt.get('seed', 0)}")
    tmp.write_text(json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
