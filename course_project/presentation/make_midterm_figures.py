"""Generate 7 modern light-UI figures for the midterm proposal & pre-research PPTX.

Output under `course_project/figures/`:
1. fig_m0_positioning_2x2.png       (Slide 5: 2x2 research positioning quadrant)
2. fig_m1_architecture_v1.png       (Slide 6: 5-stage horizontal system architecture)
3. fig_m2_planning_swimlane.png     (Slide 8: vertical swimlane for LLM planning -> validation -> sandbox)
4. fig_m3_dual_layer_comparison.png (Slide 10: dual-layer control-plane vs downstream RF comparison)
5. fig_m4_cic18_funnel.png          (Slide 11: CICIDS-2018 real dirty data cleaning funnel)
6. fig_m5_v0_to_v1_roadmap.png      (Slide 14: v0 pre-research -> v1 proposal evolution roadmap)
7. fig_m6_gantt.png                 (Slide 16: 6-week horizontal Gantt chart)
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon

ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = ROOT / "course_project" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# Modern Light-UI Academic Palette
NAVY = "#0B3D7A"
BLUE = "#1D4ED8"
TEAL = "#0F766E"
AMBER = "#D97706"
RED = "#B91C1C"

DARK = "#0F172A"
SLATE = "#334155"
MUTED = "#64748B"
BORDER = "#CBD5E1"

BG_WHITE = "#FFFFFF"
BG_LIGHT = "#F8FAFC"
BG_BLUE = "#EFF6FF"
BG_TEAL = "#F0FDFA"
BG_AMBER = "#FFFBEB"
BG_RED = "#FEF2F2"

BD_BLUE = "#93C5FD"
BD_TEAL = "#5EEAD4"
BD_AMBER = "#FDBA74"
BD_NAVY = "#60A5FA"

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 220,
    "savefig.dpi": 220,
    "figure.facecolor": BG_WHITE,
    "axes.facecolor": BG_WHITE,
})


def rbox(ax, x, y, w, h, fc=BG_LIGHT, ec=BORDER, lw=1.4, r=0.02, ls="-", zorder=2, alpha=1.0):
    p = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0,rounding_size={r}",
        facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls, zorder=zorder, alpha=alpha
    )
    ax.add_patch(p)
    return p


def arrow(ax, x0, y0, x1, y1, color=SLATE, lw=2.0, rad=0.0, ls="-", zorder=5, ms=15):
    a = FancyArrowPatch(
        (x0, y0), (x1, y1),
        arrowstyle="-|>",
        mutation_scale=ms,
        linewidth=lw,
        linestyle=ls,
        color=color,
        connectionstyle=f"arc3,rad={rad}",
        zorder=zorder,
    )
    ax.add_patch(a)
    return a


# =============================================================================
# 1. fig_m0_positioning_2x2.png (Slide 5)
# =============================================================================
def make_fig_m0():
    fig, ax = plt.subplots(figsize=(10.5, 6.8))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")

    # Quadrant backgrounds (plot box x: 1.0..9.6, y: 1.0..9.2)
    x0, y0, pw, ph = 1.05, 1.05, 8.55, 8.15
    xm, ym = x0 + pw / 2, y0 + ph / 2

    # 4 subtle quadrant fills
    rbox(ax, x0, y0, pw / 2 - 0.06, ph / 2 - 0.06, fc="#F8FAFC", ec="#E2E8F0", lw=1.0, r=0.14, zorder=1)
    rbox(ax, xm + 0.06, y0, pw / 2 - 0.06, ph / 2 - 0.06, fc="#F8FAFC", ec="#E2E8F0", lw=1.0, r=0.14, zorder=1)
    rbox(ax, x0, ym + 0.06, pw / 2 - 0.06, ph / 2 - 0.06, fc="#F8FAFC", ec="#E2E8F0", lw=1.0, r=0.14, zorder=1)
    # Highlight top-right target quadrant
    rbox(ax, xm + 0.06, ym + 0.06, pw / 2 - 0.06, ph / 2 - 0.06, fc=BG_BLUE, ec=BLUE, lw=2.0, r=0.16, ls="--", zorder=1)

    # Quadrant corner titles
    ax.text(x0 + 0.25, y0 + 0.25, "单机集中 · 数值规则", fontsize=11, color=MUTED, fontweight="bold", ha="left", va="bottom", zorder=2)
    ax.text(x0 + pw - 0.25, y0 + 0.25, "单机集中 · 语义理解", fontsize=11, color=MUTED, fontweight="bold", ha="right", va="bottom", zorder=2)
    ax.text(x0 + 0.25, y0 + ph - 0.25, "多源协同 · 数值规则", fontsize=11, color=MUTED, fontweight="bold", ha="left", va="top", zorder=2)
    ax.text(x0 + pw - 0.25, y0 + ph - 0.25, "多源协同 · 语义编排（目标定位）", fontsize=11.5, color=BLUE, fontweight="bold", ha="right", va="top", zorder=2)

    # Axes crosshairs with arrows
    arrow(ax, x0 - 0.1, ym, x0 + pw + 0.22, ym, color=NAVY, lw=2.0, ms=16, zorder=3)
    arrow(ax, xm, y0 - 0.1, xm, y0 + ph + 0.22, color=NAVY, lw=2.0, ms=16, zorder=3)

    # Axis labels
    ax.text(x0 + 0.1, 0.45, "数值规则 / 固定阈值", fontsize=12.5, fontweight="bold", color=SLATE, ha="left", va="center")
    ax.text(x0 + pw, 0.45, "语义理解 / 跨表编排", fontsize=12.5, fontweight="bold", color=BLUE, ha="right", va="center")
    ax.text(xm, 0.45, "处理对象与推理方式  →", fontsize=13, fontweight="bold", color=NAVY, ha="center", va="center")

    ax.text(0.48, y0 + 0.25, "单机\n集中", fontsize=12, fontweight="bold", color=SLATE, ha="center", va="bottom")
    ax.text(0.48, y0 + ph - 0.2, "多源\n协同", fontsize=12, fontweight="bold", color=BLUE, ha="center", va="top")
    ax.text(0.48, ym, "部署形态\n↑", fontsize=12.5, fontweight="bold", color=NAVY, ha="center", va="center")

    # Plotted work nodes: (cx, cy, title, sub, color, bg, ec, box_pos)
    items = [
        (2.75, 1.72, "传统清洗 / Great Expectations", "单表 Schema 断言与数值规则", SLATE, BG_WHITE, BORDER, "above"),
        (3.25, 4.65, "Cleanlab（置信学习）", "单表标签噪声估计 · 无跨源保稀", SLATE, BG_WHITE, BORDER, "below"),
        (2.90, 7.65, "联邦 IDS / 静态跨节点阈值", "规则硬编码 · 难区分 Non-IID 与漂移", TEAL, BG_TEAL, BD_TEAL, "below"),
        (7.45, 2.85, "单表 LLM 数据清洗", "语义对齐强 · 缺多源协同与安全沙箱", AMBER, BG_AMBER, BD_AMBER, "above"),
    ]
    for cx, cy, ttl, sub, col, bg, ec, bpos in items:
        ax.scatter([cx], [cy], s=110, color=col, zorder=6, edgecolors=BG_WHITE, linewidths=2.0)
        bw, bh = 3.55, 1.00
        bx = cx - bw / 2
        by = cy - bh - 0.16 if bpos == "below" else cy + 0.16
        rbox(ax, bx, by, bw, bh, fc=bg, ec=ec, lw=1.4, r=0.14, zorder=5)
        ax.text(bx + bw / 2, by + bh * 0.65, ttl, fontsize=11.3, fontweight="bold", color=col, ha="center", va="center", zorder=6)
        ax.text(bx + bw / 2, by + bh * 0.27, sub, fontsize=9.6, color=SLATE, ha="center", va="center", zorder=6)

    # Highlighted Project Node (Top-Right)
    px, py = 7.45, 7.65
    ax.scatter([px], [py], s=420, color=BLUE, alpha=0.18, zorder=5)
    ax.scatter([px], [py], s=180, color=BLUE, marker="*", zorder=7, edgecolors=BG_WHITE, linewidths=0.8)
    bw, bh = 3.70, 1.55
    bx, by = px - bw / 2, py - bh - 0.22
    rbox(ax, bx, by, bw, bh, fc=NAVY, ec=BLUE, lw=2.0, r=0.18, zorder=6)
    ax.text(bx + bw / 2, by + bh * 0.74, "本项目：多源协同 + 语义编排", fontsize=12.5, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=7)
    ax.text(bx + bw / 2, by + bh * 0.43, "确定性工具诊断 × LLM 语义规划", fontsize=10.5, color="#BFDBFE", ha="center", va="center", zorder=7)
    ax.text(bx + bw / 2, by + bh * 0.18, "Rare-4 保稀豁免 · 白名单禁网沙箱", fontsize=10.0, color="#5EEAD4", fontweight="bold", ha="center", va="center", zorder=7)

    fig.tight_layout(pad=0.3)
    out = FIG_DIR / "fig_m0_positioning_2x2.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor=BG_WHITE)
    plt.close(fig)
    print("Saved", out)


# =============================================================================
# 2. fig_m1_architecture_v1.png (Slide 6)
# =============================================================================
def make_fig_m1():
    fig, ax = plt.subplots(figsize=(15.5, 6.2))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 6.6)
    ax.axis("off")

    # Stage geometry (5 horizontal blocks)
    # x positions and widths
    stages = [
        (0.20, 2.75, "1. 数据面（4 隔离节点）", NAVY, BG_LIGHT, BORDER),
        (3.45, 2.85, "2. 确定性诊断工具层", TEAL, BG_TEAL, BD_TEAL),
        (6.80, 3.05, "3. LLM 协同规划层", BLUE, BG_BLUE, BD_BLUE),
        (10.35, 2.85, "4. 校验与沙箱执行层", TEAL, BG_TEAL, BD_TEAL),
        (13.65, 2.15, "5. 下游双层评测", NAVY, BG_LIGHT, BORDER),
    ]

    for sx, sw, title, hdr_col, bg_col, ec_col in stages:
        rbox(ax, sx, 0.70, sw, 5.45, fc=bg_col, ec=ec_col, lw=1.8, r=0.16, zorder=1)
        # Header banner
        rbox(ax, sx + 0.12, 5.42, sw - 0.24, 0.58, fc=hdr_col, ec=hdr_col, lw=0, r=0.12, zorder=2)
        ax.text(sx + sw / 2, 5.71, title, fontsize=11.8, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=3)

    # Stage 1 content: 4 isolated nodes
    nodes = [
        ("Role A · 健康基准", "25.8k 行 · 6 常见类", TEAL),
        ("Role B · 量纲/别名", "23.9k 行 · 漂移+脏行", AMBER),
        ("Role C · 错标/捷径", "23.9k 行 · 翻转+作弊列", AMBER),
        ("Node D · 稀缺保护", "8.7k 行 · 9类含Rare-4", BLUE),
    ]
    for i, (nt, ns, nc) in enumerate(nodes):
        ny = 4.30 - i * 0.96
        rbox(ax, 0.36, ny, 2.43, 0.80, fc=BG_WHITE, ec=nc, lw=1.4, r=0.10, zorder=3)
        ax.text(0.48, ny + 0.52, nt, fontsize=10.5, fontweight="bold", color=nc, ha="left", va="center", zorder=4)
        ax.text(0.48, ny + 0.22, ns, fontsize=9.3, color=SLATE, ha="left", va="center", zorder=4)
    rbox(ax, 0.36, 0.86, 2.43, 0.44, fc=NAVY, ec=NAVY, lw=0, r=0.10, zorder=3)
    ax.text(1.575, 1.08, "原始流量行零出域", fontsize=10.0, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=4)

    # Stage 2 content: Deterministic diagnostic tools
    tools = [
        ("Benign 锚点分位数", "锚定正常流，区分漂移与突发"),
        ("物理守恒比值校验", "sbytes / (spkts × smean)"),
        ("跨节点互信息 (MI)", "定位单节点捷径列 (z=49.8)"),
        ("3 折 CV 置信学习", "估计节点级可疑错标率"),
        ("行健康与 Schema 扫描", "统计 NaN / 负物理值 / 缺列"),
    ]
    for i, (tt, ts) in enumerate(tools):
        ty = 4.46 - i * 0.78
        rbox(ax, 3.60, ty, 2.55, 0.66, fc=BG_WHITE, ec=BD_TEAL, lw=1.2, r=0.09, zorder=3)
        ax.text(3.72, ty + 0.44, tt, fontsize=10.2, fontweight="bold", color=TEAL, ha="left", va="center", zorder=4)
        ax.text(3.72, ty + 0.18, ts, fontsize=8.8, color=SLATE, ha="left", va="center", zorder=4)
    rbox(ax, 3.60, 0.86, 2.55, 0.44, fc=TEAL, ec=TEAL, lw=0, r=0.10, zorder=3)
    ax.text(4.875, 1.08, "确定性计算 · 可核验", fontsize=10.0, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=4)

    # Stage 3 content: LLM Planning + v1 dashed callout
    rbox(ax, 6.96, 3.92, 2.73, 1.28, fc=BG_WHITE, ec=BD_BLUE, lw=1.4, r=0.10, zorder=3)
    ax.text(8.325, 4.92, "协调者 Agent（控制面）", fontsize=11.0, fontweight="bold", color=BLUE, ha="center", va="center", zorder=4)
    ax.text(8.325, 4.52, "• 汇总脱敏统计摘要 JSON\n• 跨节点比对 + 追问重测\n• 输出结构化计划与理由", fontsize=9.3, color=SLATE, ha="center", va="center", linespacing=1.35, zorder=4)

    rbox(ax, 6.96, 2.58, 2.73, 1.14, fc=BG_WHITE, ec=BD_BLUE, lw=1.4, r=0.10, zorder=3)
    ax.text(8.325, 3.45, "输出严格受限", fontsize=10.5, fontweight="bold", color=NAVY, ha="center", va="center", zorder=4)
    ax.text(8.325, 2.98, "仅允许 7 类白名单动作\n强制附带数值 evidence 依据", fontsize=9.3, color=SLATE, ha="center", va="center", linespacing=1.35, zorder=4)

    # v1 dashed box inside Stage 3
    rbox(ax, 6.96, 0.86, 2.73, 1.50, fc=BG_AMBER, ec=AMBER, lw=2.0, ls="--", r=0.12, zorder=4)
    ax.text(8.325, 2.08, "v1 演进：改为本地开源 LLM", fontsize=10.3, fontweight="bold", color=AMBER, ha="center", va="center", zorder=5)
    ax.text(8.325, 1.42, "Qwen2.5-7B/14B (Ollama/vLLM)\n数据不出本机 · 专注语义编排\n(异构 Schema / 未见故障)", fontsize=8.9, color=DARK, ha="center", va="center", linespacing=1.35, zorder=5)

    # Stage 4 content: Validation & Sandbox execution
    exec_boxes = [
        ("JSON Schema 校验器", "动作白名单 + 参数范围校验\n失败带错重试 / 回退 no_op", BLUE),
        ("禁网本地沙箱执行器", "LLM 零写表权限\n按原子算子修改本地数据面", TEAL),
        ("Rare-4 稀缺类安全阀", "全局稀缺攻击样本强制豁免\n防止去噪误杀（留存 100%）", TEAL),
        ("JSONL 审计日志落盘", "Prompt 哈希 · 依据 · 耗时全记", NAVY),
    ]
    for i, (et, es, ec) in enumerate(exec_boxes):
        ey = 4.30 - i * 0.96
        rbox(ax, 10.50, ey, 2.55, 0.80, fc=BG_WHITE, ec=ec, lw=1.3, r=0.10, zorder=3)
        ax.text(10.62, ey + 0.56, et, fontsize=10.2, fontweight="bold", color=ec, ha="left", va="center", zorder=4)
        ax.text(10.62, ey + 0.24, es, fontsize=8.6, color=SLATE, ha="left", va="center", linespacing=1.22, zorder=4)
    rbox(ax, 10.50, 0.86, 2.55, 0.44, fc=TEAL, ec=TEAL, lw=0, r=0.10, zorder=3)
    ax.text(11.775, 1.08, "确定性执行 · 9/9 单测", fontsize=10.0, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=4)

    # Stage 5 content: Dual-layer evaluation
    rbox(ax, 13.79, 3.45, 1.87, 1.72, fc=BG_WHITE, ec=BD_BLUE, lw=1.4, r=0.10, zorder=3)
    ax.text(14.725, 4.92, "控制面指标", fontsize=10.8, fontweight="bold", color=BLUE, ha="center", va="center", zorder=4)
    ax.text(14.725, 4.18, "• 单位/别名修复率\n• 噪声节点检出\n• Node D 安全率\n• 健康特异度", fontsize=9.0, color=SLATE, ha="center", va="center", linespacing=1.35, zorder=4)

    rbox(ax, 13.79, 1.48, 1.87, 1.72, fc=BG_WHITE, ec=BD_TEAL, lw=1.4, r=0.10, zorder=3)
    ax.text(14.725, 2.95, "下游 IDS 评测", fontsize=10.8, fontweight="bold", color=TEAL, ha="center", va="center", zorder=4)
    ax.text(14.725, 2.21, "• 随机森林 (RF)\n• 梯度提升 HistGB\n• Macro-F1\n• Rare-4 Recall", fontsize=9.0, color=SLATE, ha="center", va="center", linespacing=1.35, zorder=4)

    rbox(ax, 13.79, 0.86, 1.87, 0.44, fc=NAVY, ec=NAVY, lw=0, r=0.10, zorder=3)
    ax.text(14.725, 1.08, "双层联合评判", fontsize=9.8, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=4)

    # Connecting arrows between stages
    conns = [
        (2.97, 3.43, "本地表\n输入"),
        (6.32, 6.78, "脱敏摘要\nJSON"),
        (9.87, 10.33, "结构化\n计划"),
        (13.22, 13.63, "治理后\n数据"),
    ]
    for x_a, x_b, lbl in conns:
        arrow(ax, x_a, 3.45, x_b, 3.45, color=NAVY, lw=2.3, ms=16, zorder=6)
        ax.text((x_a + x_b) / 2, 3.92, lbl, fontsize=8.8, fontweight="bold", color=NAVY, ha="center", va="center", zorder=6)

    # Top Legend bar
    ax.text(0.25, 6.38, "图例：", fontsize=10.5, fontweight="bold", color=DARK, va="center")
    legend_items = [
        (1.05, TEAL, BG_TEAL, "绿色 = 确定性计算与安全执行（可验证、零随机性）"),
        (6.45, BLUE, BG_BLUE, "蓝色 = LLM 语义规划层（仅接触统计摘要）"),
        (11.20, AMBER, BG_AMBER, "橙虚线 = v1 本地开源 LLM 升级项"),
    ]
    for lx, col, bg, txt in legend_items:
        rbox(ax, lx, 6.23, 0.28, 0.28, fc=bg, ec=col, lw=1.8, r=0.05, zorder=4)
        ax.text(lx + 0.38, 6.37, txt, fontsize=9.8, fontweight="bold", color=col, va="center")

    fig.tight_layout(pad=0.2)
    out = FIG_DIR / "fig_m1_architecture_v1.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor=BG_WHITE)
    plt.close(fig)
    print("Saved", out)


# =============================================================================
# 3. fig_m2_planning_swimlane.png (Slide 8)
# =============================================================================
def make_fig_m2():
    fig, ax = plt.subplots(figsize=(9.2, 7.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 8.8)
    ax.axis("off")

    # 3 vertical swimlanes
    lanes = [
        (0.20, 2.95, "数据面节点 / 沙箱", TEAL, "#F4FDFB", BD_TEAL),
        (3.45, 3.10, "LLM 规划层（控制面）", BLUE, "#F4F8FF", BD_BLUE),
        (6.85, 2.95, "校验器与审计存储", NAVY, "#F8FAFC", BORDER),
    ]
    for lx, lw_w, ltitle, lcol, lbg, lec in lanes:
        rbox(ax, lx, 0.25, lw_w, 8.30, fc=lbg, ec=lec, lw=1.5, r=0.16, zorder=1)
        rbox(ax, lx + 0.10, 7.90, lw_w - 0.20, 0.54, fc=lcol, ec=lcol, lw=0, r=0.10, zorder=2)
        ax.text(lx + lw_w / 2, 8.17, ltitle, fontsize=11.5, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=3)

    # Step boxes
    # S1: Lane 1 top
    rbox(ax, 0.38, 6.50, 2.59, 1.10, fc=BG_WHITE, ec=TEAL, lw=1.6, r=0.12, zorder=3)
    ax.text(1.675, 7.34, "① 生成诊断摘要 JSON", fontsize=10.8, fontweight="bold", color=TEAL, ha="center", va="center", zorder=4)
    ax.text(1.675, 6.86, "仅含列级统计（分位数/守恒比\nMI/CL噪声率）· 零原始行", fontsize=9.2, color=SLATE, ha="center", va="center", linespacing=1.3, zorder=4)

    # S2: Lane 2 upper-mid
    rbox(ax, 3.65, 6.18, 2.70, 1.32, fc=BG_WHITE, ec=BLUE, lw=1.8, r=0.12, zorder=3)
    ax.text(5.00, 7.21, "② LLM 协同规划", fontsize=11.0, fontweight="bold", color=BLUE, ha="center", va="center", zorder=4)
    ax.text(5.00, 6.65, "跨节点比对异常信号\n必要时追问重测（如屏蔽捷径）\n生成结构化 JSON 处置计划", fontsize=9.2, color=SLATE, ha="center", va="center", linespacing=1.3, zorder=4)

    # S3: Lane 3 mid
    rbox(ax, 7.03, 5.10, 2.59, 1.32, fc=BG_WHITE, ec=NAVY, lw=1.8, r=0.12, zorder=3)
    ax.text(8.325, 6.15, "③ JSON Schema 白名单校验", fontsize=10.4, fontweight="bold", color=NAVY, ha="center", va="center", zorder=4)
    ax.text(8.325, 5.58, "• 动作 ∈ 7 类白名单\n• 目标节点/列名真实存在\n• 参数范围与 evidence 齐备", fontsize=9.0, color=SLATE, ha="center", va="center", linespacing=1.3, zorder=4)

    # S4: Failure retry box in Lane 2 (Amber)
    rbox(ax, 3.65, 4.02, 2.70, 1.18, fc=BG_AMBER, ec=AMBER, lw=1.8, ls="--", r=0.12, zorder=3)
    ax.text(5.00, 4.93, "④ 失败带错重试 / 安全回退", fontsize=10.4, fontweight="bold", color=AMBER, ha="center", va="center", zorder=4)
    ax.text(5.00, 4.41, "返回精确报错信息要求重写\n超重试上限自动回退 no_op\n(v0 首次通过 9/10，重试后 100%)", fontsize=8.8, color=DARK, ha="center", va="center", linespacing=1.28, zorder=4)

    # S5: Lane 1 lower
    rbox(ax, 0.38, 2.15, 2.59, 1.30, fc=BG_WHITE, ec=TEAL, lw=1.8, r=0.12, zorder=3)
    ax.text(1.675, 3.16, "⑤ 禁网沙箱执行", fontsize=10.8, fontweight="bold", color=TEAL, ha="center", va="center", zorder=4)
    ax.text(1.675, 2.60, "仅执行白名单原子算子\n(rescale / rename / drop / cl)\n强制启用 Rare-4 稀缺豁免", fontsize=9.0, color=SLATE, ha="center", va="center", linespacing=1.3, zorder=4)

    # S6: Lane 3 bottom
    rbox(ax, 7.03, 0.65, 2.59, 1.25, fc=BG_WHITE, ec=NAVY, lw=1.8, r=0.12, zorder=3)
    ax.text(8.325, 1.62, "⑥ JSONL 全程审计落盘", fontsize=10.5, fontweight="bold", color=NAVY, ha="center", va="center", zorder=4)
    ax.text(8.325, 1.08, "落盘每步动作、数值 evidence、\nPrompt SHA256、耗时与 Token\n支持任意场景回溯复核", fontsize=8.9, color=SLATE, ha="center", va="center", linespacing=1.3, zorder=4)

    # Summary strip bottom-left (spanning lane 1-2)
    rbox(ax, 0.38, 0.65, 5.97, 0.92, fc=BG_BLUE, ec=BD_BLUE, lw=1.4, r=0.12, zorder=3)
    ax.text(3.365, 1.26, "安全边界铁律：LLM 零写表权限 · 仅输出受约束 JSON", fontsize=10.5, fontweight="bold", color=NAVY, ha="center", va="center", zorder=4)
    ax.text(3.365, 0.88, "三类安全单元验证：越权拦截 4/4  ·  提示词防泄漏 2/2  ·  执行器参数校验 3/3", fontsize=9.3, color=BLUE, fontweight="bold", ha="center", va="center", zorder=4)

    # Arrows
    # 1 -> 2
    arrow(ax, 2.97, 7.05, 3.63, 6.92, color=TEAL, lw=2.2, ms=15)
    # 2 -> 3
    arrow(ax, 6.35, 6.55, 7.01, 6.02, color=BLUE, lw=2.2, ms=15)
    # 3 -> 4 (Failed)
    arrow(ax, 7.01, 5.38, 6.37, 4.78, color=AMBER, lw=2.0, ls="--", ms=15)
    ax.text(6.68, 5.26, "失败", fontsize=9.2, fontweight="bold", color=AMBER, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.12", fc=BG_WHITE, ec="none", alpha=0.85), zorder=6)
    # 4 -> 2 (Retry loop)
    arrow(ax, 5.00, 5.22, 5.00, 6.16, color=AMBER, lw=2.0, ls="--", ms=15)
    ax.text(5.52, 5.69, "带错重试", fontsize=9.0, fontweight="bold", color=AMBER, ha="center", va="center")
    # 3 -> 5 (Pass -> Sandbox, routed cleanly below box 4)
    arrow(ax, 8.32, 5.08, 2.99, 2.92, color=TEAL, lw=2.3, rad=-0.26, ms=16)
    ax.text(5.45, 3.24, "校验通过 → 下发合法动作", fontsize=9.8, fontweight="bold", color=TEAL, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.22", fc=BG_TEAL, ec=BD_TEAL, lw=1.0), zorder=6)
    # 5 -> 6 (Audit)
    arrow(ax, 2.97, 2.38, 7.01, 1.48, color=NAVY, lw=2.1, ms=15)
    ax.text(5.00, 2.08, "执行结果 + 证据链", fontsize=9.3, fontweight="bold", color=NAVY, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.18", fc=BG_WHITE, ec=BORDER, lw=0.9), zorder=6)

    fig.tight_layout(pad=0.2)
    out = FIG_DIR / "fig_m2_planning_swimlane.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor=BG_WHITE)
    plt.close(fig)
    print("Saved", out)


# =============================================================================
# 4. fig_m3_dual_layer_comparison.png (Slide 10)
# =============================================================================
def make_fig_m3():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.0, 4.05), gridspec_kw={"width_ratios": [1.0, 1.15]})
    fig.patch.set_facecolor(BG_WHITE)

    # Left: Control-plane accuracy (Unit Factor Acc, Residual Alias Acc, Noise Node Recall)
    metrics_cp = ["单位漂移修复\n(Unit Acc)", "字段别名修复\n(Alias Acc)", "噪声节点检出\n(Noise Recall)"]
    vals_full = [1.00, 1.00, 1.00]
    vals_sstat = [1.00, 0.8833, 1.00]
    vals_wocoord = [0.00, 0.00, 0.10]

    x = np.arange(len(metrics_cp))
    w = 0.25
    b1 = ax1.bar(x - w, vals_full, w, label="Ours (Full)", color=TEAL, edgecolor=BG_WHITE, linewidth=0.8, zorder=3)
    b2 = ax1.bar(x, vals_sstat, w, label="Strong-Static (C10)", color=BLUE, edgecolor=BG_WHITE, linewidth=0.8, zorder=3)
    b3 = ax1.bar(x + w, vals_wocoord, w, label="w/o Coordinator", color=AMBER, edgecolor=BG_WHITE, linewidth=0.8, zorder=3)

    for bars, col in [(b1, TEAL), (b2, BLUE), (b3, AMBER)]:
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 0.03, f"{h:.2f}", ha="center", va="bottom",
                     fontsize=9.5, fontweight="bold", color=col)

    ax1.set_xticks(x)
    ax1.set_xticklabels(metrics_cp, fontsize=10.5, fontweight="bold", color=DARK)
    ax1.set_ylim(0, 1.24)
    ax1.set_ylabel("控制面得分 (0–1)", fontsize=10.5, fontweight="bold", color=SLATE)
    ax1.set_title("左：控制面真实治理能力（w/o Coord 几乎全 0）", fontsize=12.0, fontweight="bold", color=NAVY, pad=10)
    ax1.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper right", frameon=True, facecolor=BG_WHITE, edgecolor=BORDER, fontsize=9.2, ncol=3)

    # Right: Downstream RF Macro-F1 & Rare-4 Recall (illustrating the statistical illusion)
    methods_ds = ["Oracle\n(零故障上界)", "Ours (Full)", "Strong-Static\n(C10)", "w/o Coord\n(控制面全0)"]
    rf_f1 = [0.5185, 0.5173, 0.5164, 0.5269]
    rf_r4 = [0.2256, 0.2224, 0.2232, 0.2966]

    x2 = np.arange(len(methods_ds))
    w2 = 0.34
    cols_f1 = [NAVY, TEAL, BLUE, AMBER]
    cols_r4 = ["#94A3B8", "#5EEAD4", "#93C5FD", "#FDBA74"]

    bars_f1 = ax2.bar(x2 - w2 / 2, rf_f1, w2, color=cols_f1, edgecolor=BG_WHITE, linewidth=0.8, zorder=3, label="RF Macro-F1")
    bars_r4 = ax2.bar(x2 + w2 / 2, rf_r4, w2, color=cols_r4, edgecolor=SLATE, linewidth=0.7, hatch="//", zorder=3, label="RF Rare-4 Recall")

    for i, bar in enumerate(bars_f1):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.012, f"{h:.4f}", ha="center", va="bottom",
                 fontsize=9.3, fontweight="bold", color=cols_f1[i])
    for i, bar in enumerate(bars_r4):
        h = bar.get_height()
        c = AMBER if i == 3 else SLATE
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.012, f"{h:.4f}", ha="center", va="bottom",
                 fontsize=9.1, fontweight="bold", color=c)

    # Oracle reference line
    ax2.axhline(0.5185, color=NAVY, linestyle=":", linewidth=1.3, alpha=0.75, zorder=2)

    # Prominent Orange Callout piercing the statistical illusion
    ax2.annotate(
        "统计假象！控制面全 0 却反超 Oracle\n漂移未修 ≈ 多数类 30% 等效降采样",
        xy=(3 - w2 / 2, 0.585),
        xytext=(1.42, 0.645),
        fontsize=9.8,
        fontweight="bold",
        color="#9A3412",
        ha="center",
        va="center",
        bbox=dict(boxstyle="round,pad=0.38", facecolor=BG_AMBER, edgecolor=AMBER, linewidth=1.8),
        arrowprops=dict(arrowstyle="-|>", color=AMBER, lw=2.0, connectionstyle="arc3,rad=-0.10"),
        zorder=6,
    )

    ax2.set_xticks(x2)
    ax2.set_xticklabels(methods_ds, fontsize=10.0, fontweight="bold", color=DARK)
    ax2.set_ylim(0, 0.74)
    ax2.set_ylabel("下游 RF 指标", fontsize=10.5, fontweight="bold", color=SLATE)
    ax2.set_title("右：下游 RF 单层指标（实色=Macro-F1 · 斜线=Rare-4 召回）", fontsize=12.0, fontweight="bold", color=NAVY, pad=10)
    ax2.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout(pad=0.6)
    out = FIG_DIR / "fig_m3_dual_layer_comparison.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor=BG_WHITE)
    plt.close(fig)
    print("Saved", out)


# =============================================================================
# 5. fig_m4_cic18_funnel.png (Slide 11)
# =============================================================================
def make_fig_m4():
    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    ax.text(5.0, 5.90, "CICIDS-2018 真实脏数据接入与清洗漏斗（非人工注入）",
            fontsize=13.0, fontweight="bold", color=NAVY, ha="center", va="center")

    # 4 horizontal funnel trapezoids / stepped blocks from top to bottom
    stages = [
        (4.55, 5.30, 5.20, 4.75, NAVY, BG_LIGHT, BORDER,
         "阶段 1 · 原始 CSV 接入", "8,397 行原始记录 · 含原生格式脏污", "8,397 行"),
        (3.30, 4.05, 4.75, 4.30, AMBER, BG_AMBER, BD_AMBER,
         "阶段 2 · 剥离嵌套坏表头", "精准检出并剥离第 413 行重复表头", "8,396 行 (-1 坏行)"),
        (2.05, 2.80, 4.30, 3.85, BLUE, BG_BLUE, BD_BLUE,
         "阶段 3 · 异常无穷值清洗", "定位并清理 349 个 Inf 单元格", "349 Inf 清零"),
        (0.80, 1.55, 3.85, 3.45, TEAL, BG_TEAL, BD_TEAL,
         "阶段 4 · 跨版本列对齐", "CIC17 与 CIC18 正则列对齐完成接入", "28 → 78 列 (+50)"),
    ]

    cx = 2.90
    for y_bot, y_top, w_top, w_bot, col, bg, ec, title, desc, badge in stages:
        # Trapezoid for funnel on the left
        poly = Polygon([
            (cx - w_top / 2, y_top),
            (cx + w_top / 2, y_top),
            (cx + w_bot / 2, y_bot),
            (cx - w_bot / 2, y_bot),
        ], closed=True, facecolor=col, edgecolor=BG_WHITE, linewidth=1.8, zorder=3)
        ax.add_patch(poly)
        ax.text(cx, (y_bot + y_top) / 2 + 0.14, title, fontsize=11.0, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=4)
        ax.text(cx, (y_bot + y_top) / 2 - 0.16, badge, fontsize=10.2, fontweight="bold", color="#FEF08A" if col == NAVY else BG_WHITE, ha="center", va="center", zorder=4)

        # Right side callout card
        rx = 5.85
        rw = 3.95
        rbox(ax, rx, y_bot + 0.02, rw, (y_top - y_bot) - 0.04, fc=bg, ec=ec, lw=1.5, r=0.12, zorder=3)
        ax.text(rx + 0.18, (y_bot + y_top) / 2, desc, fontsize=10.2, fontweight="bold", color=DARK, ha="left", va="center", zorder=4)
        # Connector arrow from trapezoid to card
        arrow(ax, cx + (w_top + w_bot) / 4 + 0.05, (y_bot + y_top) / 2, rx - 0.05, (y_bot + y_top) / 2, color=col, lw=1.8, ms=13)

    # Downward arrows between funnel stages
    for y_start in [4.55, 3.30, 2.05]:
        arrow(ax, cx, y_start, cx, y_start - 0.48, color=SLATE, lw=2.0, ms=14, zorder=5)

    # Bottom note strip
    rbox(ax, 0.25, 0.12, 9.55, 0.52, fc=BG_AMBER, ec=BD_AMBER, lw=1.3, r=0.10, zorder=3)
    ax.text(5.02, 0.38, "v0 坦诚边界：CIC18 已验证真实脏数据接入与清洗（正则为手写规则）；跨年下游 IDS 评测与 LLM 语义对齐列入 v1",
            fontsize=9.3, fontweight="bold", color="#9A3412", ha="center", va="center", zorder=4)

    fig.tight_layout(pad=0.2)
    out = FIG_DIR / "fig_m4_cic18_funnel.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor=BG_WHITE)
    plt.close(fig)
    print("Saved", out)


# =============================================================================
# 6. fig_m5_v0_to_v1_roadmap.png (Slide 14)
# =============================================================================
def make_fig_m5():
    fig, ax = plt.subplots(figsize=(15.5, 6.4))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 7.2)
    ax.axis("off")

    # Column Headers
    rbox(ax, 0.20, 6.45, 2.30, 0.58, fc=NAVY, ec=NAVY, lw=0, r=0.12, zorder=2)
    ax.text(1.35, 6.74, "演进维度", fontsize=12.5, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=3)

    rbox(ax, 2.75, 6.45, 5.55, 0.58, fc=AMBER, ec=AMBER, lw=0, r=0.12, zorder=2)
    ax.text(5.525, 6.74, "v0 预研原型（暴露出的问题与边界）", fontsize=12.5, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=3)

    rbox(ax, 9.15, 6.45, 6.65, 0.58, fc=TEAL, ec=TEAL, lw=0, r=0.12, zorder=2)
    ax.text(12.475, 6.74, "v1 开题方案（定向修正与验证路线）", fontsize=12.5, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=3)

    rows = [
        ("数值计算下沉",
         "单位比值、MI、CL 噪声率混入 LLM 决策链，边界模糊",
         "全部确定性工具化，由 LLM 与 Strong-Static 公平共用",
         TEAL),
        ("LLM 角色重塑",
         "参与本可由规则完成的数值阈值判断，贡献被稀释",
         "专注语义编排层：异构 Schema 对齐 / 单位语义 / 未见故障 / 审计理由",
         BLUE),
        ("强基线对照",
         "Naive-Static 整表分位数误伤 Node D 100 次，疑似稻草人",
         "新增 Strong-Static 三档对照（C10 先行：RF 0.5164，别名 0.883 < Full 1.00）",
         BLUE),
        ("健康场景门控",
         "全健康池相对离群“矮子里拔高个”，特异度 0/3",
         "绝对阈值 + 同构标签分组两级门控 + 默认 no_op（C3 离线验证 3/3）",
         TEAL),
        ("本地开源部署",
         "公网中转 API（审计 412 条 0 泄露，但属缓解非合规）",
         "本地 Qwen2.5-7B/14B (Ollama/vLLM) + 禁网沙箱 + 量化本地/云端能力代价",
         TEAL),
        ("真实脏数据",
         "受控注入为主，仅覆盖 CIC18 坏表头/Inf 清洗验证",
         "扩展 NAT 不对称 / 探针截断 / 跨日跨年漂移 + 提示注入对抗评测",
         NAVY),
    ]

    for i, (dim, v0_txt, v1_txt, accent) in enumerate(rows):
        y = 5.38 - i * 0.96
        h = 0.80
        # Dim pill
        rbox(ax, 0.20, y, 2.30, h, fc=BG_LIGHT, ec=NAVY, lw=1.4, r=0.10, zorder=2)
        ax.text(1.35, y + h / 2, dim, fontsize=11.5, fontweight="bold", color=NAVY, ha="center", va="center", zorder=3)

        # v0 card
        rbox(ax, 2.75, y, 5.55, h, fc=BG_AMBER, ec=BD_AMBER, lw=1.3, r=0.10, zorder=2)
        ax.text(2.96, y + h / 2, v0_txt, fontsize=10.3, color=DARK, ha="left", va="center", zorder=3)

        # Evolution arrow
        arrow(ax, 8.38, y + h / 2, 9.07, y + h / 2, color=accent, lw=2.6, ms=17, zorder=4)

        # v1 card
        bg_v1 = BG_TEAL if accent == TEAL else (BG_BLUE if accent == BLUE else BG_LIGHT)
        ec_v1 = BD_TEAL if accent == TEAL else (BD_BLUE if accent == BLUE else NAVY)
        rbox(ax, 9.15, y, 6.65, h, fc=bg_v1, ec=ec_v1, lw=1.6, r=0.10, zorder=2)
        ax.text(9.36, y + h / 2, v1_txt, fontsize=10.3, fontweight="bold", color=DARK, ha="left", va="center", zorder=3)

    fig.tight_layout(pad=0.2)
    out = FIG_DIR / "fig_m5_v0_to_v1_roadmap.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor=BG_WHITE)
    plt.close(fig)
    print("Saved", out)


# =============================================================================
# 7. fig_m6_gantt.png (Slide 16)
# =============================================================================
def make_fig_m6():
    fig, ax = plt.subplots(figsize=(15.2, 6.2))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    # Left task column x: 0.15..5.65, Timeline x: 5.85..15.75 (6 weeks -> 1.65 per week)
    tx0 = 5.85
    wk_w = 1.65

    # Vertical week grid & headers
    for w_idx in range(6):
        wx = tx0 + w_idx * wk_w
        bg_col = "#F0F9FF" if w_idx < 3 else "#F8FAFC"
        rbox(ax, wx + 0.04, 0.55, wk_w - 0.08, 6.15, fc=bg_col, ec="#E2E8F0", lw=1.0, r=0.06, zorder=1)
        hdr_col = BLUE if w_idx < 3 else NAVY
        rbox(ax, wx + 0.04, 6.82, wk_w - 0.08, 0.55, fc=hdr_col, ec=hdr_col, lw=0, r=0.10, zorder=2)
        ax.text(wx + wk_w / 2, 7.095, f"第 {w_idx + 1} 周", fontsize=11.5, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=3)

    # Left column header
    rbox(ax, 0.15, 6.82, 5.55, 0.55, fc=NAVY, ec=NAVY, lw=0, r=0.10, zorder=2)
    ax.text(2.925, 7.095, "阶段任务与核心交付内容", fontsize=12.0, fontweight="bold", color=BG_WHITE, ha="center", va="center", zorder=3)

    # Priority frame highlighting Weeks 1-3
    rbox(ax, tx0 - 0.04, 0.54, wk_w * 3 + 0.08, 6.24, fc="none", ec=AMBER, lw=2.5, ls="--", r=0.12, zorder=6)
    rbox(ax, tx0 + 0.25, 0.04, wk_w * 3 - 0.50, 0.42, fc=BG_AMBER, ec=AMBER, lw=1.5, r=0.10, zorder=7)
    ax.text(tx0 + wk_w * 1.5, 0.25, "★ 优先保住第 1–3 周：反常闭环 + 强静态基线 + 本地开源化",
            fontsize=10.3, fontweight="bold", color="#9A3412", ha="center", va="center", zorder=8)

    # Right bottom note for W4-6
    rbox(ax, tx0 + wk_w * 3 + 0.15, 0.04, wk_w * 3 - 0.30, 0.44, fc=BG_LIGHT, ec=BORDER, lw=1.2, r=0.10, zorder=7)
    ax.text(tx0 + wk_w * 4.5, 0.26, "第 4–6 周可按学期余量弹性缩放场景数，保多 seed 严密性",
            fontsize=9.8, fontweight="bold", color=SLATE, ha="center", va="center", zorder=8)

    tasks = [
        ("W1 · 反常闭环与隐私审计", "两级门控 + HistGB加权 + C1/C2/C3/C6", 0.0, 1.0, TEAL, "反常全闭环（已先行验证）"),
        ("W2 · 强静态基线对照", "Strong-Static 工程化与 10+3 场景对照", 0.85, 2.0, BLUE, "H1 结论"),
        ("W3 · 本地 LLM 与禁网沙箱", "Qwen2.5-7B/14B 部署 + 云端能力代价对照", 1.85, 3.0, BLUE, "H4 能力代价"),
        ("W4 · 真实脏数据与 CIC18", "NAT 不对称 / 截断 / 跨日跨年漂移评测", 3.0, 4.1, NAVY, "数据集 v1"),
        ("W5 · 异构 Schema 与对抗", "跨源 Schema + 未见故障 + 提示注入测试", 3.9, 5.05, NAVY, "H2 / H3 结论"),
        ("W6 · 原方向对照与结题", "UNSW 175k/82k 对照 + 报告与答辩材料", 4.9, 6.0, TEAL, "结题交付"),
    ]

    for i, (tname, tsub, s_wk, e_wk, col, ms_txt) in enumerate(tasks):
        y = 5.75 - i * 0.96
        h = 0.76
        # Task label card
        rbox(ax, 0.15, y, 5.55, h, fc=BG_WHITE, ec=BORDER, lw=1.2, r=0.10, zorder=2)
        ax.text(0.32, y + 0.50, tname, fontsize=11.0, fontweight="bold", color=col, ha="left", va="center", zorder=3)
        ax.text(0.32, y + 0.20, tsub, fontsize=9.3, color=SLATE, ha="left", va="center", zorder=3)

        # Gantt bar
        bx = tx0 + s_wk * wk_w + 0.08
        bw = (e_wk - s_wk) * wk_w - 0.16
        rbox(ax, bx, y + 0.14, bw, h - 0.28, fc=col, ec=BG_WHITE, lw=1.2, r=0.12, zorder=4)

        # Milestone diamond at bar end
        mx = bx + bw
        my = y + h / 2
        ax.scatter([mx], [my], s=130, marker="D", color=AMBER if i < 3 else col, edgecolors=BG_WHITE, linewidths=1.5, zorder=5)

        # Milestone text (place right of diamond, or left if at week 6)
        if e_wk < 5.5:
            ax.text(mx + 0.18, my, f"◆ {ms_txt}", fontsize=9.6, fontweight="bold", color=DARK, ha="left", va="center",
                    bbox=dict(boxstyle="round,pad=0.18", fc=BG_WHITE, ec=BORDER, lw=0.8, alpha=0.92), zorder=5)
        else:
            ax.text(bx - 0.15, my, f"◆ {ms_txt}", fontsize=9.6, fontweight="bold", color=TEAL, ha="right", va="center",
                    bbox=dict(boxstyle="round,pad=0.18", fc=BG_TEAL, ec=BD_TEAL, lw=0.9), zorder=5)

    fig.tight_layout(pad=0.2)
    out = FIG_DIR / "fig_m6_gantt.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor=BG_WHITE)
    plt.close(fig)
    print("Saved", out)


if __name__ == "__main__":
    make_fig_m0()
    make_fig_m1()
    make_fig_m2()
    make_fig_m3()
    make_fig_m4()
    make_fig_m5()
    make_fig_m6()
    print("All 7 midterm figures generated successfully.")
