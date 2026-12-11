"""共享基础预处理层（对应架构图模块 A）：负责表头清理、重复表头行剔除、Inf/NaN 修复与正则字段对齐。

设计原则：
所有对比基线方法与本多智能体系统均完全共享同一套基础预处理层，
从而确保基础的正则列名对齐和 CSV/Parquet 格式清洗不会被误算作大模型的创新贡献。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

# UNSW-NB15 标准 Schema（共 36 列：34 个网络流特征列 + 2 个标签列）
UNSW_CANONICAL_COLS: List[str] = [
    "dur", "proto", "service", "state",
    "spkts", "dpkts", "sbytes", "dbytes",
    "rate", "sload", "dload", "sloss", "dloss",
    "sinpkt", "dinpkt", "sjit", "djit",
    "swin", "stcpb", "dtcpb", "dwin",
    "tcprtt", "synack", "ackdat",
    "smean", "dmean", "trans_depth", "response_body_len",
    "ct_src_dport_ltm", "ct_dst_sport_ltm",
    "is_ftp_login", "ct_ftp_cmd", "ct_flw_http_mthd", "is_sm_ips_ports",
    "attack_cat", "label",
]

# 类别型特征列与标签列定义；UNSW_RARE4_CLASSES 为 4 个高价值罕见攻击类别（后续需豁免清洗）
UNSW_CATEGORICAL_COLS = {"proto", "service", "state", "attack_cat"}
UNSW_LABEL_COLS = {"attack_cat", "label"}
UNSW_RARE4_CLASSES = ("Analysis", "Backdoor", "Shellcode", "Worms")

# 确定性正则别名映射表：将常见命名变体（如 duration / src_bytes）统一映射到标准列名
# （注意：所有基线方法与本系统均共享此层，确保基础正则清洗不被算作 LLM 的创新点）
UNSW_REGEX_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"^(dur|duration|flow_dur|flow_duration)$", re.I), "dur"),
    (re.compile(r"^(proto|protocol)$", re.I), "proto"),
    (re.compile(r"^(service|svc)$", re.I), "service"),
    (re.compile(r"^(state|conn_state)$", re.I), "state"),
    (re.compile(r"^(spkts|src_pkts|s_pkts|src_packets)$", re.I), "spkts"),
    (re.compile(r"^(dpkts|dst_pkts|d_pkts|dst_packets)$", re.I), "dpkts"),
    (re.compile(r"^(sbytes|src_bytes|s_bytes)$", re.I), "sbytes"),
    (re.compile(r"^(dbytes|dst_bytes|d_bytes)$", re.I), "dbytes"),
    (re.compile(r"^(rate|pkt_rate|flow_rate)$", re.I), "rate"),
    (re.compile(r"^(sload|src_load|s_load)$", re.I), "sload"),
    (re.compile(r"^(dload|dst_load|d_load)$", re.I), "dload"),
    (re.compile(r"^(sloss|src_loss)$", re.I), "sloss"),
    (re.compile(r"^(dloss|dst_loss)$", re.I), "dloss"),
    (re.compile(r"^(sinpkt|src_inpkt|s_inpkt)$", re.I), "sinpkt"),
    (re.compile(r"^(dinpkt|dst_inpkt|d_inpkt)$", re.I), "dinpkt"),
    (re.compile(r"^(sjit|src_jit|src_jitter)$", re.I), "sjit"),
    (re.compile(r"^(djit|dst_jit|dst_jitter)$", re.I), "djit"),
    (re.compile(r"^(swin|src_win)$", re.I), "swin"),
    (re.compile(r"^(dwin|dst_win)$", re.I), "dwin"),
    (re.compile(r"^(stcpb|src_tcpb)$", re.I), "stcpb"),
    (re.compile(r"^(dtcpb|dst_tcpb)$", re.I), "dtcpb"),
    (re.compile(r"^(tcprtt|tcp_rtt)$", re.I), "tcprtt"),
    (re.compile(r"^(synack|syn_ack)$", re.I), "synack"),
    (re.compile(r"^(ackdat|ack_dat)$", re.I), "ackdat"),
    (re.compile(r"^(smean|src_mean|s_mean)$", re.I), "smean"),
    (re.compile(r"^(dmean|dst_mean|d_mean)$", re.I), "dmean"),
    (re.compile(r"^(trans_depth)$", re.I), "trans_depth"),
    (re.compile(r"^(response_body_len|resp_body_len)$", re.I), "response_body_len"),
    (re.compile(r"^(ct_src_dport_ltm)$", re.I), "ct_src_dport_ltm"),
    (re.compile(r"^(ct_dst_sport_ltm)$", re.I), "ct_dst_sport_ltm"),
    (re.compile(r"^(is_ftp_login)$", re.I), "is_ftp_login"),
    (re.compile(r"^(ct_ftp_cmd)$", re.I), "ct_ftp_cmd"),
    (re.compile(r"^(ct_flw_http_mthd)$", re.I), "ct_flw_http_mthd"),
    (re.compile(r"^(is_sm_ips_ports)$", re.I), "is_sm_ips_ports"),
    (re.compile(r"^(attack_cat|attack_category|category)$", re.I), "attack_cat"),
    (re.compile(r"^(label|is_attack)$", re.I), "label"),
]


@dataclass
class InfraReport:
    """记录基础预处理阶段的统计报告（行数变化、重复表头、Inf/NaN 数量、未映射列等）。"""
    rows_in: int = 0                    # 输入原始行数
    rows_out: int = 0                   # 预处理后输出行数
    bad_header_rows: int = 0            # 检测并剔除的重复表头行数
    bad_header_indices: List[int] = field(default_factory=list)  # 重复表头行的原始行号（最多保留前 20 个用于报告）
    inf_cells: int = 0                  # 被替换为 NaN 的无穷大（+/-Inf）单元格总数
    nan_cells_before: int = 0           # Inf 替换前的缺失值（NaN）单元格数
    nan_cells_after_inf: int = 0        # Inf 替换后的缺失值（NaN）单元格数
    corrupted_numeric_rows: int = 0     # 包含 NaN 或在非负物理列中出现负值的受损总行数
    regex_mapped: Dict[str, str] = field(default_factory=dict)   # 成功通过正则对齐的“原始列名 -> 标准列名”映射
    unmapped_columns: List[str] = field(default_factory=list)    # 仍未匹配到标准 Schema 的残留列名（可能是语义别名或快捷列）
    missing_canonical: List[str] = field(default_factory=list)   # 当前节点缺失的标准列名

    def to_dict(self) -> Dict[str, Any]:
        """将预处理报告转换为可序列化的字典格式。"""
        return {
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "bad_header_rows": self.bad_header_rows,
            "bad_header_indices": self.bad_header_indices[:20],
            "inf_cells": self.inf_cells,
            "nan_cells_before": self.nan_cells_before,
            "nan_cells_after_inf": self.nan_cells_after_inf,
            "corrupted_numeric_rows": self.corrupted_numeric_rows,
            "regex_mapped": dict(self.regex_mapped),
            "unmapped_columns": list(self.unmapped_columns),
            "missing_canonical": list(self.missing_canonical),
        }


def _normalize_token(col: str) -> str:
    """对列名做基础归一化：去除首尾空白、将空白/连字符替换为下划线并转小写。"""
    s = str(col).strip()
    s = re.sub(r"[\s\-]+", "_", s)
    s = re.sub(r"_+", "_", s)
    return s.strip("_").lower()


def clean_unsw_infra(
    df: pd.DataFrame,
    canonical_cols: Sequence[str] = UNSW_CANONICAL_COLS,
) -> Tuple[pd.DataFrame, InfraReport]:
    """对单个 UNSW-NB15 节点数据表执行共享的基础预处理，返回 (清洗后数据表, 预处理报告)。

    核心处理步骤：
    1. 去除所有列名的首尾空白字符；
    2. 检测并剔除混入数据体中的重复表头行；
    3. 基于确定性正则规则进行字段名对齐（无法匹配的未知别名或快捷列保持原样，留给上层智能体诊断）；
    4. 将 +/-Inf 替换为 NaN 并记录数量，同时安全地将数值列转为浮点类型（保留 NaN 与负值行以便后续审计）。
    """
    report = InfraReport(rows_in=len(df))
    out = df.copy()

    # 步骤 1：去除所有列名的首尾空白字符
    out.columns = [str(c).strip() for c in out.columns]

    # 步骤 2：检测并剔除混入数据体中的重复表头行（例如拼接多份 CSV 时残留的列名行）
    col_names_lower = {c.lower() for c in out.columns}
    if len(out) > 0:
        first_col = out.columns[0]
        last_col = out.columns[-1]
        is_rep_hdr = (
            out[first_col].astype(str).str.strip().str.lower() == first_col.lower()
        ) | (
            out[last_col].astype(str).str.strip().str.lower() == last_col.lower()
        )
        # 兜底检测：若前 6 列中有 >=3 个单元格的值与自身列名相同，也判定为重复表头行
        if not is_rep_hdr.any():
            sample_cols = list(out.columns[: min(6, len(out.columns))])
            matches = sum(
                (out[c].astype(str).str.strip().str.lower() == c.lower()).astype(int)
                for c in sample_cols
            )
            is_rep_hdr = matches >= 3
        bad_idx = out.index[is_rep_hdr].tolist()
        if bad_idx:
            report.bad_header_rows = len(bad_idx)
            report.bad_header_indices = [int(i) for i in bad_idx]
            out = out.loc[~is_rep_hdr].reset_index(drop=True)

    # 步骤 3：基于正则规则进行字段名标准化对齐；无法匹配的残留语义别名保留原样供上层智能体诊断
    rename_map: Dict[str, str] = {}
    used_targets = set()
    for col in out.columns:
        norm = _normalize_token(col)
        matched = None
        for pat, target in UNSW_REGEX_PATTERNS:
            if pat.match(norm):
                matched = target
                break
        if matched and matched not in used_targets:
            if col != matched:
                report.regex_mapped[col] = matched
            rename_map[col] = matched
            used_targets.add(matched)
        else:
            rename_map[col] = col

    out = out.rename(columns=rename_map)

    # 记录仍未对齐的列名（unmapped_columns）以及缺失的标准列名（missing_canonical）
    canonical_set = set(canonical_cols)
    report.unmapped_columns = [c for c in out.columns if c not in canonical_set]
    report.missing_canonical = [c for c in canonical_cols if c not in out.columns]

    # 步骤 4：数值列类型转换与 +/-Inf -> NaN 替换（保留 NaN 和负值行，留给后续沙箱/执行器审计）
    report.nan_cells_before = int(out.isna().sum().sum())
    inf_total = 0
    for col in out.columns:
        if col in UNSW_CATEGORICAL_COLS:
            out[col] = out[col].astype(str)
            continue
        if pd.api.types.is_numeric_dtype(out[col]):
            vals = out[col].to_numpy(dtype=np.float64, copy=False)
            inf_mask = np.isinf(vals)
            cnt = int(inf_mask.sum())
            if cnt > 0:
                inf_total += cnt
                out[col] = out[col].replace([np.inf, -np.inf], np.nan)
        else:
            # 若非数值列中超过半数元素可成功转为数字，则说明该列是混入了脏字符串的数值列
            coerced = pd.to_numeric(out[col], errors="coerce")
            non_null_orig = out[col].notna().sum()
            if non_null_orig > 0 and coerced.notna().sum() / non_null_orig >= 0.5:
                inf_mask = np.isinf(coerced.to_numpy(dtype=np.float64, copy=False))
                cnt = int(inf_mask.sum())
                if cnt > 0:
                    inf_total += cnt
                    coerced = coerced.replace([np.inf, -np.inf], np.nan)
                out[col] = coerced

    report.inf_cells = inf_total
    report.nan_cells_after_inf = int(out.isna().sum().sum())

    # 统计包含 NaN 或在非负物理量列中出现负值的受损行总数
    non_neg_cols = [
        c for c in ("dur", "spkts", "dpkts", "sbytes", "dbytes", "sload", "dload", "smean", "dmean")
        if c in out.columns and pd.api.types.is_numeric_dtype(out[c])
    ]
    bad_num_mask = out.isna().any(axis=1)
    for c in non_neg_cols:
        bad_num_mask = bad_num_mask | (out[c] < 0)
    report.corrupted_numeric_rows = int(bad_num_mask.sum())
    report.rows_out = len(out)
    return out, report


# ---------------- CICIDS 跨版本基础预处理（用于 CICIDS-2017 / CICIDS-2018 真实 CSV 演示） ----------------

def _cic_canonical_key(col: str) -> str:
    """对 CICIDS-2017 / CICIDS-2018 的列名执行确定性正则标准化，消除缩写、斜杠与词序差异。"""
    s = str(col).strip().lower()
    s = re.sub(r"[/\-]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # 常见英文全称与缩写词替换表
    replacements = [
        (r"\bdestination\b", "dst"),
        (r"\bsource\b", "src"),
        (r"\btotal\b", "tot"),
        (r"\btotlen\b", "tot len"),
        (r"\blength\b", "len"),
        (r"\bforward\b", "fwd"),
        (r"\bbackward\b", "bwd"),
        (r"\bpackets?\b", "pkts"),
        (r"\bpkts?\b", "pkts"),
        (r"\bbytes?\b", "byts"),
        (r"\bbyts?\b", "byts"),
        (r"\bheader\b", "hdr"),
        (r"\bsegment\b", "seg"),
        (r"\baverage\b", "avg"),
        (r"\bvariance\b", "var"),
        (r"\bminimum\b", "min"),
        (r"\bmaximum\b", "max"),
        (r"\bflags?\b", "flag"),
        (r"\bcount\b", "cnt"),
        (r"\bcounts\b", "cnt"),
        (r"\binit\b", "init"),
        (r"\bwin\b", "win"),
        (r"\bwindow\b", "win"),
        (r"\bsubflow\b", "subflow"),
        (r"\bdown\s+up\b", "down up"),
        (r"\bof\b", ""),
        (r"\bin\b", ""),
        (r"\bsize\b", "size"),
        (r"\bbulk\b", "blk"),
        (r"\brate\b", "rate"),
        (r"\bact\s+data\s+pkt\b", "act data pkts"),
        (r"\bmin\s+seg\s+size\b", "seg size min"),
        (r"\bavg\s+fwd\s+seg\s+size\b", "fwd seg size avg"),
        (r"\bavg\s+bwd\s+seg\s+size\b", "bwd seg size avg"),
        (r"\bfwd\s+avg\s+byts\s+blk\b", "fwd byts b avg"),
        (r"\bfwd\s+avg\s+pkts\s+blk\b", "fwd pkts b avg"),
        (r"\bfwd\s+avg\s+blk\s+rate\b", "fwd blk rate avg"),
        (r"\bbwd\s+avg\s+byts\s+blk\b", "bwd byts b avg"),
        (r"\bbwd\s+avg\s+pkts\s+blk\b", "bwd pkts b avg"),
        (r"\bbwd\s+avg\s+blk\s+rate\b", "bwd blk rate avg"),
        (r"\binit\s+win\s+byts\s+fwd\b", "init fwd win byts"),
        (r"\binit\s+win\s+byts\s+bwd\b", "init bwd win byts"),
        (r"\binit\s+fwd\s+win\s+byts\b", "init fwd win byts"),
        (r"\binit\s+bwd\s+win\s+byts\b", "init bwd win byts"),
        (r"\bfwd\s+act\s+data\s+pkts\b", "fwd act data pkts"),
        (r"\bact\s+data\s+pkts\s+fwd\b", "fwd act data pkts"),
        (r"\bfwd\s+seg\s+size\s+min\b", "fwd seg size min"),
        (r"\bseg\s+size\s+min\s+fwd\b", "fwd seg size min"),
        (r"\bcwe\s+flag\s+cnt\b", "cwe flag cnt"),
        (r"\bcwr\s+flag\s+cnt\b", "cwe flag cnt"),
        (r"\bfwd\s+hdr\s+len\.\d+\b", "fwd hdr len dup"),
        (r"\bpacket\b", "pkts"),
    ]
    for pat, repl in replacements:
        s = re.sub(pat, repl, s)
    s = re.sub(r"\s+", "_", s).strip("_")
    # 修正 CICIDS-2017 与 CICIDS-2018 之间常见的词序颠倒问题（如 tot_len_fwd_pkts -> totlen_fwd_pkts）
    order_fixes = {
        "tot_len_fwd_pkts": "totlen_fwd_pkts",
        "tot_len_bwd_pkts": "totlen_bwd_pkts",
        "fwd_pkt_len_max": "fwd_pkts_len_max",
        "fwd_pkt_len_min": "fwd_pkts_len_min",
        "fwd_pkt_len_mean": "fwd_pkts_len_mean",
        "fwd_pkt_len_std": "fwd_pkts_len_std",
        "bwd_pkt_len_max": "bwd_pkts_len_max",
        "bwd_pkt_len_min": "bwd_pkts_len_min",
        "bwd_pkt_len_mean": "bwd_pkts_len_mean",
        "bwd_pkt_len_std": "bwd_pkts_len_std",
        "min_pkts_len": "pkts_len_min",
        "max_pkts_len": "pkts_len_max",
        "avg_pkts_size": "pkts_size_avg",
        "pkts_len_avg": "pkts_len_mean",
        "fwd_byts_blk_avg": "fwd_byts_b_avg",
        "fwd_pkts_blk_avg": "fwd_pkts_b_avg",
        "bwd_byts_blk_avg": "bwd_byts_b_avg",
        "bwd_pkts_blk_avg": "bwd_pkts_b_avg",
        "fwd_bulk_rate_avg": "fwd_blk_rate_avg",
        "bwd_bulk_rate_avg": "bwd_blk_rate_avg",
        "fwd_init_win_byts": "init_fwd_win_byts",
        "bwd_init_win_byts": "init_bwd_win_byts",
        "init_win_bytes_forward": "init_fwd_win_byts",
        "init_win_bytes_backward": "init_bwd_win_byts",
        "act_data_pkt_fwd": "fwd_act_data_pkts",
        "min_seg_size_forward": "fwd_seg_size_min",
    }
    return order_fixes.get(s, s)


def clean_cic_csv_infra(df: pd.DataFrame) -> Tuple[pd.DataFrame, InfraReport]:
    """对 CICIDS-2017 / CICIDS-2018 CSV 数据表执行共享基础预处理（去重表头、列名对齐、Inf 转 NaN）。"""
    report = InfraReport(rows_in=len(df))
    out = df.copy()
    out.columns = [str(c).strip() for c in out.columns]

    # 检测并剔除混入数据中的重复表头行（如 CICIDS-2018 常见的第 413 行表头重复问题）
    if len(out) > 0:
        first_c = out.columns[0]
        last_c = out.columns[-1]
        is_bad_hdr = (
            (out[first_c].astype(str).str.strip().str.lower() == first_c.lower())
            | (out[last_c].astype(str).str.strip().str.lower() == last_c.lower())
        )
        bad_idx = out.index[is_bad_hdr].tolist()
        if bad_idx:
            report.bad_header_rows = len(bad_idx)
            report.bad_header_indices = [int(i) for i in bad_idx]
            out = out.loc[~is_bad_hdr].reset_index(drop=True)

    # 通过正则映射统一 CIC17 / CIC18 列名；若出现重名列则自动追加 _1, _2 后缀避免覆盖
    new_cols: List[str] = []
    seen: Dict[str, int] = {}
    for col in out.columns:
        key = _cic_canonical_key(col)
        if key in seen:
            seen[key] += 1
            key = f"{key}_{seen[key]}"
        else:
            seen[key] = 0
        if col != key:
            report.regex_mapped[col] = key
        new_cols.append(key)
    out.columns = new_cols

    # 将非标识类特征列强制转为数值型，并把 +/-Inf 替换为 NaN
    non_num = {"label", "timestamp", "src_ip", "dst_ip", "flow_id"}
    report.nan_cells_before = int(out.isna().sum().sum())
    inf_total = 0
    for col in out.columns:
        if col in non_num:
            continue
        coerced = pd.to_numeric(out[col], errors="coerce")
        vals = coerced.to_numpy(dtype=np.float64, copy=False)
        inf_mask = np.isinf(vals)
        cnt = int(inf_mask.sum())
        if cnt > 0:
            inf_total += cnt
            coerced = coerced.replace([np.inf, -np.inf], np.nan)
        out[col] = coerced

    report.inf_cells = inf_total
    report.nan_cells_after_inf = int(out.isna().sum().sum())
    report.rows_out = len(out)
    return out, report
