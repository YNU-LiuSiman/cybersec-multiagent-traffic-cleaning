"""Build the 22-slide (18 main + 4 appendix) Midterm Proposal & Pre-Research PPTX.

Strictly implements `修改方案.md` and grounds every single metric in:
- `course_project/results/midterm_supplements.json`
- `course_project/results/runtime_table.csv`
- `course_project/results/main_table.csv`
- `course_project/results/control_plane.csv`
- `course_project/results/cicids_demo.json`
- `course_project/runs/seed_102/plan_Ours-Full.json`
- `course_project/runs/seed_200/plan_Ours-Full.json`

Reuses 22 distinct slides in-place from `组会文献汇报PPT-蓝色版.pptx` (22 <= 34, zero rId mismatch).
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from PIL import Image
import numpy as np

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = ROOT / "组会文献汇报PPT-蓝色版.pptx"
FIG_DIR = ROOT / "course_project" / "figures"
RES_DIR = ROOT / "course_project" / "results"
REPORT_DIR = ROOT / "course_project" / "report"

OUT_MIDTERM = REPORT_DIR / "网络安全实训开题汇报_整改版.pptx"

# Modern Light-UI Academic Palette (zero dark backgrounds)
NAVY = RGBColor(0x0B, 0x3D, 0x7A)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_DARK = RGBColor(0x9A, 0x34, 0x12)
RED = RGBColor(0xB9, 0x1C, 0x1C)

DEEP_TEXT = RGBColor(0x0F, 0x17, 0x2A)
DARK_TEXT = RGBColor(0x1E, 0x29, 0x3B)
MUTED_TEXT = RGBColor(0x47, 0x55, 0x69)
SLATE_BADGE = RGBColor(0x47, 0x55, 0x69)

WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BG_LIGHT = RGBColor(0xF8, 0xFA, 0xFC)
BG_CODE = RGBColor(0xF1, 0xF5, 0xF9)
BG_BLUE = RGBColor(0xEF, 0xF6, 0xFF)
BG_TEAL = RGBColor(0xF0, 0xFD, 0xFA)
BG_AMBER = RGBColor(0xFF, 0xFB, 0xEB)
BG_RED = RGBColor(0xFE, 0xF2, 0xF2)

BD_SLATE = RGBColor(0xCB, 0xD5, 0xE1)
BD_BLUE = RGBColor(0x93, 0xC5, 0xFD)
BD_TEAL = RGBColor(0x5E, 0xEA, 0xD4)
BD_AMBER = RGBColor(0xFD, 0xBA, 0x74)
BD_RED = RGBColor(0xFC, 0xA5, 0xA5)

FONT_MAIN = "微软雅黑"
FONT_MONO = "Consolas"


# =============================================================================
# Core XML & Shape Helpers
# =============================================================================
def iter_all_shapes(shapes):
    for sh in shapes:
        yield sh
        if sh.shape_type.name == "GROUP":
            yield from iter_all_shapes(sh.shapes)


def find_shapes_by_substr(slide, substr: str):
    return [sh for sh in iter_all_shapes(slide.shapes) if sh.has_text_frame and substr in sh.text_frame.text]


def set_shape_text(
    shape,
    text: str,
    font_size: float | None = None,
    bold: bool | None = None,
    color: RGBColor | None = None,
    align: PP_ALIGN | None = None,
    word_wrap: bool = True,
    valign: MSO_ANCHOR | None = None,
    zero_margins: bool = False,
    line_spacing: float | None = None,
    font_name: str = FONT_MAIN,
) -> None:
    tf = shape.text_frame
    tf.word_wrap = word_wrap
    if valign is not None:
        tf.vertical_anchor = valign
    if zero_margins:
        tf.margin_left = Inches(0)
        tf.margin_right = Inches(0)
        tf.margin_top = Inches(0)
        tf.margin_bottom = Inches(0)
    lines = text.split("\n")
    for p in list(tf.paragraphs)[1:]:
        p._p.getparent().remove(p._p)
    first_p = tf.paragraphs[0]
    first_run = first_p.runs[0] if first_p.runs else None
    orig_size = first_run.font.size if first_run and first_run.font.size else Pt(20)
    orig_bold = first_run.font.bold if first_run else False

    for i, line in enumerate(lines):
        p = first_p if i == 0 else tf.add_paragraph()
        p.text = ""
        if align is not None:
            p.alignment = align
        if line_spacing is not None:
            p.line_spacing = line_spacing
        run = p.add_run()
        run.text = line
        run.font.name = font_name
        run.font.size = Pt(font_size) if font_size is not None else orig_size
        run.font.bold = bold if bold is not None else orig_bold
        if color is not None:
            run.font.color.rgb = color


def add_status_pill(slide, tag: str | None) -> None:
    """Place a crisp capsule status tag safely LEFT of the YNU Logo (YNU Logo starts at x=18.97 in)."""
    if not tag:
        return
    palette = {
        "v0 预研结果": (BLUE, WHITE),
        "问题发现": (AMBER, WHITE),
        "v1 计划": (TEAL, WHITE),
        "附录备份": (SLATE_BADGE, WHITE),
    }
    bg, fg = palette.get(tag, (NAVY, WHITE))
    pill = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(15.86),
        Inches(0.52),
        Inches(2.82),
        Inches(0.68),
    )
    pill.adjustments[0] = 0.48
    pill.fill.solid()
    pill.fill.fore_color.rgb = bg
    pill.line.fill.background()
    set_shape_text(
        pill,
        tag,
        font_size=21.0,
        bold=True,
        color=fg,
        align=PP_ALIGN.CENTER,
        word_wrap=False,
        valign=MSO_ANCHOR.MIDDLE,
        zero_margins=True,
    )


def clear_body_keep_header(
    slide,
    header_num: str,
    header_title: str,
    status_tag: str | None = None,
    title_size: float = 29.0,
) -> None:
    """Keep top section badge & title on '内容与标题' slide, remove all body shapes, and add status pill."""
    kept_num = False
    kept_title = False
    for sh in list(slide.shapes):
        top_in = sh.top.inches if sh.top is not None else 2.0
        left_in = sh.left.inches if sh.left is not None else 0.0
        if sh.has_text_frame and 0.0 <= top_in < 1.35:
            t = sh.text_frame.text.strip()
            if not kept_num and len(t) <= 3 and (t.isdigit() or t.startswith("B")):
                sh.left = Inches(0.50)
                sh.top = Inches(0.39)
                sh.width = Inches(1.03)
                sh.height = Inches(1.03)
                set_shape_text(
                    sh,
                    header_num,
                    font_size=31 if len(header_num) <= 2 else 26,
                    bold=True,
                    color=WHITE,
                    align=PP_ALIGN.CENTER,
                    word_wrap=False,
                    valign=MSO_ANCHOR.MIDDLE,
                    zero_margins=True,
                )
                kept_num = True
                continue
            if not kept_title and left_in < 6.0 and t:
                sh.left = Inches(1.88)
                sh.top = Inches(0.44)
                sh.width = Inches(13.80 if status_tag else 16.70)
                sh.height = Inches(0.88)
                set_shape_text(
                    sh,
                    header_title,
                    font_size=title_size,
                    bold=True,
                    color=NAVY,
                    align=PP_ALIGN.LEFT,
                    word_wrap=False,
                    valign=MSO_ANCHOR.MIDDLE,
                )
                kept_title = True
                continue
        sh._element.getparent().remove(sh._element)

    if status_tag:
        add_status_pill(slide, status_tag)


def add_fitted_picture(
    slide,
    img_path: Path,
    left: float,
    top: float,
    max_w: float,
    max_h: float,
    trim_white: bool = False,
    pad_px: int = 8,
) -> tuple[float, float, float, float]:
    with Image.open(img_path) as im:
        if trim_white:
            rgb = im.convert("RGB")
            arr = np.array(rgb)
            mask = (arr < 248).any(axis=2)
            ys, xs = np.where(mask)
            if len(xs) > 0:
                x0 = max(0, int(xs.min()) - pad_px)
                y0 = max(0, int(ys.min()) - pad_px)
                x1 = min(im.width, int(xs.max()) + 1 + pad_px)
                y1 = min(im.height, int(ys.max()) + 1 + pad_px)
                cropped = im.crop((x0, y0, x1, y1))
            else:
                cropped = im
            iw, ih = cropped.size
            buf = io.BytesIO()
            cropped.save(buf, format="PNG")
            buf.seek(0)
            img_source = buf
        else:
            iw, ih = im.size
            img_source = str(img_path)

    ratio = min(max_w / iw, max_h / ih)
    w = iw * ratio
    h = ih * ratio
    x = left + (max_w - w) / 2
    y = top + (max_h - h) / 2
    slide.shapes.add_picture(img_source, Inches(x), Inches(y), Inches(w), Inches(h))
    return (x, y, w, h)


def add_conclusion_bar(
    slide,
    text: str,
    left: float = 0.65,
    top: float = 10.92,
    width: float = 20.92,
    height: float = 1.06,
    bg: RGBColor = NAVY,
    fg: RGBColor = WHITE,
    border: RGBColor | None = None,
    size: float = 20.5,
) -> None:
    box = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    box.adjustments[0] = 0.16
    box.fill.solid()
    box.fill.fore_color.rgb = bg
    if border is not None:
        box.line.color.rgb = border
        box.line.width = Pt(1.5)
    else:
        box.line.fill.background()
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.32)
    tf.margin_right = Inches(0.32)
    tf.margin_top = Inches(0.05)
    tf.margin_bottom = Inches(0.05)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.name = FONT_MAIN
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.color.rgb = fg


def add_box(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    bg: RGBColor = BG_LIGHT,
    border: RGBColor | None = BD_SLATE,
    lw: float = 1.5,
    radius: float = 0.06,
):
    sh = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    sh.adjustments[0] = radius
    sh.fill.solid()
    sh.fill.fore_color.rgb = bg
    if border is not None:
        sh.line.color.rgb = border
        sh.line.width = Pt(lw)
    else:
        sh.line.fill.background()
    return sh


def add_header_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    bullets: list[tuple[str, str]] | list[str],
    accent: RGBColor = NAVY,
    bg: RGBColor = WHITE,
    border: RGBColor = BD_SLATE,
    title_size: float = 20.5,
    body_size: float = 16.5,
    line_spacing: float = 1.24,
    space_after: float = 8.0,
) -> None:
    """Clean light-UI card with solid colored top header pill and structured bullets."""
    add_box(slide, left, top, width, height, bg=bg, border=border, lw=1.6, radius=0.05)
    hdr = add_box(slide, left + 0.16, top + 0.16, width - 0.32, 0.58, bg=accent, border=None, radius=0.22)
    set_shape_text(
        hdr, title, font_size=title_size, bold=True, color=WHITE,
        align=PP_ALIGN.CENTER, word_wrap=False, valign=MSO_ANCHOR.MIDDLE, zero_margins=True,
    )

    tb = slide.shapes.add_textbox(
        Inches(left + 0.24),
        Inches(top + 0.86),
        Inches(width - 0.48),
        Inches(height - 1.00),
    )
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)

    for i, item in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        if isinstance(item, tuple):
            lead, rest = item
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = FONT_MAIN
            r1.font.size = Pt(body_size)
            r1.font.bold = True
            r1.font.color.rgb = accent
            r2 = p.add_run()
            r2.text = rest
            r2.font.name = FONT_MAIN
            r2.font.size = Pt(body_size)
            r2.font.bold = False
            r2.font.color.rgb = DARK_TEXT
        else:
            r = p.add_run()
            r.text = f"▸ {item}"
            r.font.name = FONT_MAIN
            r.font.size = Pt(body_size)
            r.font.color.rgb = DARK_TEXT


def set_cell_border(cell, color_hex: str = "CBD5E1", sz: str = "6350"):
    tcPr = cell._tc.get_or_add_tcPr()
    for edge in ("lnL", "lnR", "lnT", "lnB"):
        for existing in tcPr.findall(qn(f"a:{edge}")):
            tcPr.remove(existing)
        ln = OxmlElement(f"a:{edge}")
        ln.set("w", sz)
        ln.set("cap", "flat")
        ln.set("cmpd", "sng")
        ln.set("algn", "ctr")
        solidFill = OxmlElement("a:solidFill")
        srgbClr = OxmlElement("a:srgbClr")
        srgbClr.set("val", color_hex)
        solidFill.append(srgbClr)
        ln.append(solidFill)
        tcPr.append(ln)


def add_styled_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float] | None = None,
    header_bg: RGBColor = NAVY,
    font_size: float = 14.5,
    header_size: float = 15.0,
    highlight_cells: dict[tuple[int, int], tuple[RGBColor, RGBColor, bool]] | None = None,
    row_bg_overrides: dict[int, RGBColor] | None = None,
    align_left_cols: set[int] | None = None,
):
    """Build a crisp light-UI table with subtle borders, zebra rows, and selective cell highlighting."""
    n_rows = len(rows) + 1
    n_cols = len(headers)
    tbl_shape = slide.shapes.add_table(n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = tbl_shape.table

    if col_widths is not None:
        total = sum(col_widths)
        for ci, cw in enumerate(col_widths):
            tbl.columns[ci].width = Inches(width * cw / total)

    align_left_cols = align_left_cols or {0}
    highlight_cells = highlight_cells or {}
    row_bg_overrides = row_bg_overrides or {}

    # Header row
    for ci, htxt in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_bg
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.08)
        cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.04)
        cell.margin_bottom = Inches(0.04)
        set_cell_border(cell, "94A3B8", "6350")
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if ci in align_left_cols else PP_ALIGN.CENTER
        r = p.add_run()
        r.text = htxt
        r.font.name = FONT_MAIN
        r.font.size = Pt(header_size)
        r.font.bold = True
        r.font.color.rgb = WHITE

    # Data rows
    for ri, row in enumerate(rows):
        base_bg = row_bg_overrides.get(ri, WHITE if ri % 2 == 0 else BG_LIGHT)
        for ci, val in enumerate(row):
            cell = tbl.cell(ri + 1, ci)
            bg_c, fg_c, is_bold = highlight_cells.get((ri, ci), (base_bg, DEEP_TEXT if ci == 0 else DARK_TEXT, ci == 0))
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg_c
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.03)
            cell.margin_bottom = Inches(0.03)
            set_cell_border(cell, "CBD5E1", "4762")
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if ci in align_left_cols else PP_ALIGN.CENTER
            p.line_spacing = 1.12
            r = p.add_run()
            r.text = val
            r.font.name = FONT_MAIN
            r.font.size = Pt(font_size)
            r.font.bold = is_bold
            r.font.color.rgb = fg_c

    return tbl_shape


# =============================================================================
# Build 22-Slide Deck
# =============================================================================
def build_deck() -> Path:
    prs = Presentation(str(TEMPLATE_PATH))

    # Load runtime_table.csv for Slide 11 & B3
    with open(RES_DIR / "runtime_table.csv", encoding="utf-8") as f:
        runtime_rows = list(csv.DictReader(f))

    # Load midterm_supplements.json for exact cross-checks
    sup = json.load(open(RES_DIR / "midterm_supplements.json", encoding="utf-8"))

    # 22 distinct template slide indices (18 main + 4 appendix)
    # 1=Cover, 6=TOC, 10..24=15 content slides (3..17), 33=End (18), 25,28,29,30=Appendix B1..B4 (19..22)
    keep_indices = [
        1,   # S1: 封面
        6,   # S2: 目录 + 一页看懂
        10,  # S3: 01 研究背景
        11,  # S4: 02 研究目标与研究问题 (RQ1-RQ3)
        12,  # S5: 03 相关工作与本项目定位
        13,  # S6: 04 系统总体架构 (v0 原型 + v1 演进)
        14,  # S7: 04 关键机制 I：确定性诊断工具链
        15,  # S8: 04 关键机制 II：LLM 规划 -> 校验 -> 沙箱执行
        16,  # S9: 05 预研实验设计
        17,  # S10: 06 预研结果 I：主结果表（双层指标）
        18,  # S11: 06 预研结果 II：运行开销、安全测试与 CIC18 真实脏数据
        19,  # S12: 07 问题发现 I：三处反常数据的根因
        20,  # S13: 07 问题发现 II：四个方向性问题
        21,  # S14: 08 技术路线调整：v0 -> v1
        22,  # S15: 08 下一阶段实验设计：可被证伪的假设
        23,  # S16: 09 进度计划（甘特表）
        24,  # S17: 09 分工、交付物与风险应对
        33,  # S18: 总结与致谢
        25,  # S19 (B1): 附录 B1 UNSW-NB15 口径详解
        28,  # S20 (B2): 附录 B2 Clean Ctrl 误触发证据与两级门控验证
        29,  # S21 (B3): 附录 B3 运行证据表与可复现性清单
        30,  # S22 (B4): 附录 B4 补充实证全表 (C1/C2/C10) 与控制面热图
    ]

    # =========================================================================
    # S1: 封面 (idx=1)
    # =========================================================================
    s1 = prs.slides[1]
    for sh in find_shapes_by_substr(s1, "研究生组会文献汇报"):
        sh.left = Inches(1.10)
        sh.top = Inches(3.20)
        sh.width = Inches(11.90)
        sh.height = Inches(3.30)
        set_shape_text(
            sh,
            "基于 LLM 智能体的\n多源安全数据质量协同治理",
            font_size=48,
            bold=True,
            color=WHITE,
            word_wrap=True,
            line_spacing=1.20,
        )
    for sh in find_shapes_by_substr(s1, "基于多模态磁共振"):
        sh.left = Inches(1.10)
        sh.top = Inches(7.32)
        sh.width = Inches(11.90)
        sh.height = Inches(2.20)
        set_shape_text(
            sh,
            "《网络空间安全实训（中级）》期中开题与预研进展汇报\n确定性工具诊断 · LLM 语义编排 · 面向 v0→v1 演进的开题方案",
            font_size=23.5,
            bold=False,
            color=WHITE,
            word_wrap=True,
            line_spacing=1.42,
        )
    for sh in find_shapes_by_substr(s1, "汇报人"):
        sh.left = Inches(2.08)
        sh.top = Inches(10.86)
        sh.width = Inches(11.30)
        sh.height = Inches(0.82)
        set_shape_text(
            sh,
            "汇报人：[请填写成员姓名]    |    指导教师：[请填写]",
            font_size=22.5,
            bold=True,
            color=DARK_TEXT,
            word_wrap=False,
            valign=MSO_ANCHOR.MIDDLE,
        )
    # Shift second footer icon square + inner clock picture together cleanly
    for sh in s1.shapes:
        if sh.top.inches > 10.6 and 5.9 <= sh.left.inches <= 6.5:
            sh.left = Inches(sh.left.inches + 7.87)
    for sh in find_shapes_by_substr(s1, "汇报时间"):
        sh.left = Inches(14.70)
        sh.top = Inches(10.86)
        sh.width = Inches(6.20)
        sh.height = Inches(0.82)
        set_shape_text(
            sh,
            "汇报日期：2026年11月",
            font_size=22.5,
            bold=True,
            color=DARK_TEXT,
            word_wrap=False,
            valign=MSO_ANCHOR.MIDDLE,
        )
    for sh in list(s1.shapes):
        if sh.shape_type.name == "PICTURE" and sh.left.inches > 10.0 and sh.top.inches < 10.0:
            sh._element.getparent().remove(sh._element)
        elif sh.shape_type.name == "LINE":
            sh.left = Inches(1.10)
            sh.top = Inches(6.95)
            sh.width = Inches(11.40)

    # Light rounded card on right with simplified architecture thumbnail
    add_box(s1, 13.35, 3.65, 8.45, 4.95, bg=WHITE, border=BD_BLUE, lw=2.0, radius=0.05)
    cap = s1.shapes.add_textbox(Inches(13.55), Inches(3.78), Inches(8.05), Inches(0.45))
    set_shape_text(cap, "多节点数据面 → 诊断工具 → LLM 语义编排 → 沙箱执行 → IDS 评测",
                   font_size=14.5, bold=True, color=NAVY, align=PP_ALIGN.CENTER, word_wrap=False)
    add_fitted_picture(s1, FIG_DIR / "fig_m1_architecture_v1.png", 13.52, 4.25, 8.10, 4.18)

    # =========================================================================
    # S2: 目录 + 一页看懂本次汇报 (idx=6)
    # =========================================================================
    s2 = prs.slides[6]
    for sh in list(s2.shapes):
        if sh.shape_type.name == "GROUP":
            sh._element.getparent().remove(sh._element)
        elif sh.shape_type.name == "AUTO_SHAPE" and sh.left.inches > 3.5:
            sh.left = Inches(4.45)
            sh.top = Inches(1.76)
            sh.width = Inches(17.25)
            sh.height = Inches(10.22)
        elif sh.shape_type.name == "LINE":
            sh.left = Inches(1.05)
            sh.top = Inches(3.75)
            sh.height = Inches(7.45)
        elif sh.has_text_frame:
            txt = sh.text_frame.text.strip()
            if "目录" in txt:
                sh.left = Inches(0.60)
                sh.top = Inches(0.95)
                sh.width = Inches(3.50)
                sh.height = Inches(1.50)
                set_shape_text(sh, "目录", font_size=74, bold=True, color=WHITE, align=PP_ALIGN.LEFT, word_wrap=False)
            elif "CONTENTS" in txt:
                sh.left = Inches(0.65)
                sh.top = Inches(2.58)
                sh.width = Inches(3.50)
                sh.height = Inches(0.68)
                set_shape_text(sh, "CONTENTS", font_size=26, bold=False, color=WHITE, align=PP_ALIGN.LEFT, word_wrap=False)

    # Left column inside white panel: 01-09 TOC list
    tb_toc_h = s2.shapes.add_textbox(Inches(4.85), Inches(1.94), Inches(7.60), Inches(0.56))
    set_shape_text(tb_toc_h, "汇报提纲（正文 18 页 + 附录 4 页）", font_size=23.5, bold=True, color=NAVY, align=PP_ALIGN.LEFT)

    toc_entries = [
        ("01", "研究背景：多源脏数据如何拖垮 IDS", NAVY),
        ("02", "研究目标与研究问题（RQ1–RQ3）", TEAL),
        ("03", "相关工作与本项目定位", NAVY),
        ("04", "系统架构与两大关键机制（v0 原型）", BLUE),
        ("05", "预研实验设计与数据集口径说明", BLUE),
        ("06", "预研结果：双层指标、运行安全与 CIC18", BLUE),
        ("07", "问题发现：3 处反常根因与 4 个方向性问题", AMBER),
        ("08", "技术路线调整（v0→v1）与可证伪假设", TEAL),
        ("09", "6 周进度甘特表、分工、交付物与风险", TEAL),
        ("B1–4", "附录备份：口径/门控验证/运行表/C1·C2·C10", SLATE_BADGE),
    ]
    for i, (num, title, col) in enumerate(toc_entries):
        ry = 2.62 + i * 0.78
        pill = add_box(s2, 4.85, ry, 1.02, 0.56, bg=col, border=None, radius=0.26)
        set_shape_text(pill, num, font_size=16.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
        tb = s2.shapes.add_textbox(Inches(6.02), Inches(ry), Inches(6.65), Inches(0.56))
        set_shape_text(tb, title, font_size=17.8, bold=(i in (5, 6, 7)), color=DEEP_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)

    # Right column inside white panel: 3 Narrative Cards (A / B / C)
    tb_abc_h = s2.shapes.add_textbox(Inches(13.00), Inches(1.94), Inches(8.30), Inches(0.56))
    set_shape_text(tb_abc_h, "一页看懂本次期中汇报（三段叙事）", font_size=23.5, bold=True, color=NAVY, align=PP_ALIGN.LEFT)

    abc_cards = [
        ("A. 已完成：v0 预研原型跑通（~40%）",
         "• UNSW-NB15 / CICIDS-17 / CICIDS-18 端到端实测跑通\n"
         "• 10 盲测 + 3 健康对照全量 JSONL 日志；安全单测 pytest 9/9\n"
         "• 均值 63.4k tokens，JSON 首次通过 9/10，实测清洗 CIC18 原生脏数据",
         TEAL, BG_TEAL, BD_TEAL),
        ("B. 已暴露：核心问题与根因定位（~30%）",
         "• 3 处反常数据已用 C1/C2/C3 复核：降采样假象 / 健康误报 0/3 / 安全阀\n"
         "• 直面 4 个方向性缺陷：LLM 边界不清、Naive-Static 偏弱、\n"
         "  故障多为受控注入、公网中转 API 与安全定位冲突",
         AMBER, BG_AMBER, BD_AMBER),
        ("C. 下一步：v1 开题技术路线修正（~30%）",
         "• 数值判断下沉为工具，LLM 退守异构 Schema / 未见故障语义编排\n"
         "• 新增 Strong-Static 三档对照（C10 已先行实测）+ 本地开源 LLM\n"
         "• 扩展真实脏数据，围绕可证伪假设 H1–H4 与 6 周计划推进交付",
         BLUE, BG_BLUE, BD_BLUE),
    ]
    for i, (ttl, body, acc, bg, bd) in enumerate(abc_cards):
        cy = 2.62 + i * 2.62
        add_box(s2, 13.00, cy, 8.35, 2.42, bg=bg, border=bd, lw=1.6, radius=0.06)
        hdr = add_box(s2, 13.18, cy + 0.14, 7.99, 0.54, bg=acc, border=None, radius=0.22)
        set_shape_text(hdr, ttl, font_size=18.5, bold=True, color=WHITE, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE)
        tb = s2.shapes.add_textbox(Inches(13.24), Inches(cy + 0.76), Inches(7.88), Inches(1.56))
        set_shape_text(tb, body, font_size=15.5, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.26, zero_margins=True)

    add_conclusion_bar(
        s2,
        "一句话结论：预研原型已真实跑通，关键反常与方向问题已用一手数据定位，v1 开题路线已定向修正。",
        left=4.85, top=10.68, width=16.50, height=0.98, size=19.5,
    )

    # =========================================================================
    # S3: 01 研究背景 (idx=10)
    # =========================================================================
    s3 = prs.slides[10]
    clear_body_keep_header(s3, "01", "研究背景：多源安全数据的「脏」如何拖垮 IDS", status_tag=None)

    # Plain-language analogy strip (top left)
    analogy = add_box(s3, 0.65, 1.82, 12.25, 0.96, bg=BG_BLUE, border=BD_BLUE, lw=1.5, radius=0.14)
    set_shape_text(
        analogy,
        "通俗类比：不同分支/探针汇聚流量，就像不同医院把「毫克」和「克」混在一起合表体检——直接建模必然误诊。",
        font_size=18.5, bold=True, color=NAVY, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE,
    )

    bg_cards = [
        ("① 单位不一致（量纲漂移）",
         "不同设备导出字节/千字节/比特混用（如 1000× / 1024× / 1/8×）。传统整表分位数缩放分不清「单位漂移」与「真实 DDoS 突发」，极易误改健康节点。",
         BLUE, BG_LIGHT, BD_BLUE),
        ("② 字段别名与异构 Schema",
         "跨设备、跨版本同一物理特征列名各异：CICIDS-2017 与 CICIDS-2018 原始精确交集仅 28 列，靠手写正则才对齐至 78 列，换新数据源规则即失效。",
         TEAL, BG_TEAL, BD_TEAL),
        ("③ 局部标签噪声与长尾稀缺误杀",
         "部分节点含 22%–35% 错标或局部作弊列（如采集器编号）；而蠕虫/后门等 Rare-4 高危攻击极稀疏，全局去噪（Global-CL）会直接误杀 26.0%。",
         AMBER, BG_AMBER, BD_AMBER),
    ]
    for i, (ttl, desc, acc, bg, bd) in enumerate(bg_cards):
        cy = 3.00 + i * 2.58
        add_box(s3, 0.65, cy, 12.25, 2.36, bg=bg, border=bd, lw=1.6, radius=0.06)
        bar = add_box(s3, 0.80, cy + 0.22, 0.14, 1.92, bg=acc, border=None, radius=0.5)
        tb_t = s3.shapes.add_textbox(Inches(1.12), Inches(cy + 0.18), Inches(11.50), Inches(0.56))
        set_shape_text(tb_t, ttl, font_size=21.5, bold=True, color=acc, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
        tb_b = s3.shapes.add_textbox(Inches(1.12), Inches(cy + 0.80), Inches(11.50), Inches(1.40))
        set_shape_text(tb_b, desc, font_size=17.2, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.28, zero_margins=True)

    # Right quantitative evidence panel (C9 verified from main_table.csv)
    add_box(s3, 13.20, 1.82, 8.37, 8.70, bg=WHITE, border=BD_SLATE, lw=1.8, radius=0.05)
    rhdr = add_box(s3, 13.42, 2.02, 7.93, 0.72, bg=NAVY, border=None, radius=0.18)
    set_shape_text(rhdr, "v0 实测直观代价（UNSW-NB15 10 场景均值）", font_size=19.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    kpi_blocks = [
        ("−3.28 点", "RF Macro-F1 直接合表损失", "Raw-Merge 0.4857  vs  Oracle-Clean 0.5185", AMBER, BG_AMBER, BD_AMBER),
        ("−3.20 点", "HistGB Macro-F1 直接合表损失", "Raw-Merge 0.4419  vs  Oracle-Clean 0.4739", AMBER, BG_AMBER, BD_AMBER),
        ("0.0000 召回", "传统整表阈值（Naive-Static）误杀崩盘", "RF 跌至 0.4158（−10.27 点），Node D 误改 100 次", RED, BG_RED, BD_RED),
    ]
    for i, (num, lbl, sub, acc, bg, bd) in enumerate(kpi_blocks):
        ky = 2.98 + i * 2.36
        add_box(s3, 13.46, ky, 7.85, 2.12, bg=bg, border=bd, lw=1.5, radius=0.08)
        t1 = s3.shapes.add_textbox(Inches(13.66), Inches(ky + 0.14), Inches(7.45), Inches(0.82))
        set_shape_text(t1, num, font_size=36, bold=True, color=acc, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
        t2 = s3.shapes.add_textbox(Inches(13.66), Inches(ky + 0.98), Inches(7.45), Inches(0.48))
        set_shape_text(t2, lbl, font_size=18.5, bold=True, color=DEEP_TEXT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
        t3 = s3.shapes.add_textbox(Inches(13.66), Inches(ky + 1.48), Inches(7.45), Inches(0.48))
        set_shape_text(t3, sub, font_size=15.0, color=MUTED_TEXT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)

    src_tb = s3.shapes.add_textbox(Inches(13.46), Inches(10.02), Inches(7.85), Inches(0.40))
    set_shape_text(src_tb, "数据来源：course_project/results/main_table.csv（10 盲测 seed 100–109）",
                   font_size=13.5, color=MUTED_TEXT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    add_conclusion_bar(
        s3,
        "一句话结论：多源脏数据直接合表会让 IDS 损失超 3 个 Macro-F1 点，而传统静态阈值在异构节点下甚至导致稀有攻击召回归零。",
    )

    # =========================================================================
    # S4: 02 研究目标与研究问题 (RQ1–RQ3) (idx=11)
    # =========================================================================
    s4 = prs.slides[11]
    clear_body_keep_header(s4, "02", "研究目标与核心研究问题（RQ1–RQ3）", status_tag="v1 计划")

    goal_box = add_box(s4, 0.65, 1.84, 20.92, 1.28, bg=BG_BLUE, border=BLUE, lw=1.8, radius=0.10)
    set_shape_text(
        goal_box,
        "总体研究目标：多源安全数据在汇聚前的质量问题，能否被 自动、安全、可审计 地发现与修复，\n同时守住原始流量不出域与稀有攻击零误杀两条底线？",
        font_size=21.5, bold=True, color=NAVY, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.30,
    )

    rqs = [
        ("RQ1 · 有效性（Effectiveness）",
         "在受控故障与真实脏数据上，协同治理流程的控制面修复精度与下游 IDS 收益如何？",
         [
             ("研究重点：", "验证 Benign 锚点、物理守恒、跨节点 MI 与置信学习协同治理的真实收益。"),
             ("关键防坑：", "避免被单一 F1 的统计假象误导，同步验证控制面精准度与下游检测提升。"),
         ],
         "对应评价指标：控制面修复率（单位/别名/噪声/保稀）+ 下游 RF / HistGB Macro-F1 与 Rare-4 召回",
         BLUE, BG_BLUE, BD_BLUE),
        ("RQ2 · 必要性（LLM 价值边界）",
         "相比共用同一套确定性工具的强静态规则编排（Strong-Static），LLM 在何种条件下不可替代？",
         [
             ("研究重点：", "把数值计算剥离给确定性工具，直面「为何非 LLM 不可」的核心追问。"),
             ("科学态度：", "在已知同构场景预期打平（H1），在异构 Schema / 未见故障验证优势（H2），并设证伪预案。"),
         ],
         "对应评价指标：Naive-Static / Strong-Static / LLM 三档对照控制面差值与配对显著性检验",
         AMBER, BG_AMBER, BD_AMBER),
        ("RQ3 · 安全性（数据不出域与可控）",
         "如何在数据不出本机、动作严格受约束、可防对抗注入的前提下落地 LLM 治理？",
         [
             ("研究重点：", "v1 切换本地开源 LLM（Qwen2.5-7B/14B），执行器禁网且仅放行 7 类白名单算子。"),
             ("新增评测：", "在字段名/取值中植入提示注入指令，并量化本地模型相对云端的能力代价（H4）。"),
         ],
         "对应评价指标：外发敏感信息零命中 + 本地 vs 云端修复率/JSON 合法率差值 + 对抗拦截率",
         TEAL, BG_TEAL, BD_TEAL),
    ]
    cw, cgap = 6.72, 0.38
    for i, (ttl, qtxt, blts, metric, acc, bg, bd) in enumerate(rqs):
        lx = 0.65 + i * (cw + cgap)
        add_box(s4, lx, 3.38, cw, 7.26, bg=WHITE, border=bd, lw=1.8, radius=0.05)
        hdr = add_box(s4, lx + 0.18, 3.56, cw - 0.36, 0.66, bg=acc, border=None, radius=0.20)
        set_shape_text(hdr, ttl, font_size=21.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

        qbox = add_box(s4, lx + 0.22, 4.40, cw - 0.44, 1.62, bg=bg, border=bd, lw=1.2, radius=0.08)
        set_shape_text(qbox, qtxt, font_size=18.0, bold=True, color=DEEP_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.26)

        tb = s4.shapes.add_textbox(Inches(lx + 0.26), Inches(6.18), Inches(cw - 0.52), Inches(2.70))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.TOP
        tf.margin_left = tf.margin_right = Inches(0)
        for bi, (lead, rest) in enumerate(blts):
            p = tf.paragraphs[0] if bi == 0 else tf.add_paragraph()
            p.space_after = Pt(12)
            p.line_spacing = 1.25
            r1 = p.add_run(); r1.text = f"▸ {lead}"; r1.font.name = FONT_MAIN; r1.font.size = Pt(16.8); r1.font.bold = True; r1.font.color.rgb = acc
            r2 = p.add_run(); r2.text = rest; r2.font.name = FONT_MAIN; r2.font.size = Pt(16.5); r2.font.color.rgb = DARK_TEXT

        mbox = add_box(s4, lx + 0.22, 9.04, cw - 0.44, 1.38, bg=BG_LIGHT, border=BD_SLATE, lw=1.2, radius=0.08)
        set_shape_text(mbox, metric, font_size=15.2, bold=True, color=NAVY, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.22)

    add_conclusion_bar(
        s4,
        "一句话结论：三大研究问题紧扣「有效、必要、安全」，尤其通过 RQ2 与强静态基线主动回应「为什么需要 LLM」的核心质疑。",
    )

    # =========================================================================
    # S5: 03 相关工作与本项目定位 (idx=12)
    # =========================================================================
    s5 = prs.slides[12]
    clear_body_keep_header(s5, "03", "相关工作与本项目定位", status_tag=None)

    add_box(s5, 0.65, 1.80, 13.40, 8.85, bg=WHITE, border=BD_SLATE, lw=1.4, radius=0.04)
    add_fitted_picture(s5, FIG_DIR / "fig_m0_positioning_2x2.png", 0.78, 1.92, 13.14, 8.60)

    diff_cards = [
        ("差异 01 · 多源协同诊断",
         "传统清洗工具（Great Expectations 等）与单表 LLM 清洗仅看单表，无法识别跨探针量纲漂移与单节点作弊列；本项目以跨节点统计比对区分真故障与正常业务突发。",
         BLUE, BG_BLUE, BD_BLUE),
        ("差异 02 · 长尾稀缺攻击保护",
         "通用置信学习（Cleanlab）在多源 Non-IID 场景缺乏全局类别视野，无豁免时直接误杀 26.0% Rare-4；本项目将全局稀缺类豁免内建为底层安全阀。",
         TEAL, BG_TEAL, BD_TEAL),
        ("差异 03 · 安全受控执行",
         "区别于自由生成并执行代码的通用 Agent，本项目将 LLM 严格限制在控制面 JSON 规划，零写表权限、白名单算子校验、禁网沙箱执行并全程落盘审计。",
         NAVY, BG_LIGHT, BD_SLATE),
    ]
    for i, (ttl, desc, acc, bg, bd) in enumerate(diff_cards):
        cy = 1.80 + i * 3.02
        add_box(s5, 14.32, cy, 7.25, 2.81, bg=bg, border=bd, lw=1.6, radius=0.06)
        hdr = add_box(s5, 14.50, cy + 0.16, 6.89, 0.56, bg=acc, border=None, radius=0.20)
        set_shape_text(hdr, ttl, font_size=19.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        tb = s5.shapes.add_textbox(Inches(14.54), Inches(cy + 0.84), Inches(6.81), Inches(1.84))
        set_shape_text(tb, desc, font_size=16.2, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.28, zero_margins=True)

    add_conclusion_bar(
        s5,
        "一句话结论：本项目并非宣称「首个」，而是面向多源安全数据场景，将确定性多源工具、LLM 语义编排与保稀沙箱有机组合的治理方案。",
    )

    # =========================================================================
    # S6: 04 系统总体架构（v0 原型 + v1 演进位点） (idx=13)
    # =========================================================================
    s6 = prs.slides[13]
    clear_body_keep_header(s6, "04", "系统总体架构（v0 预研原型与 v1 演进位点）", status_tag="v0 预研结果")

    add_box(s6, 0.65, 1.76, 20.92, 6.42, bg=WHITE, border=BD_SLATE, lw=1.4, radius=0.04)
    add_fitted_picture(s6, FIG_DIR / "fig_m1_architecture_v1.png", 0.78, 1.84, 20.66, 6.26)

    motivs = [
        ("设计动机 ① · 数值判断确定性化",
         "守恒比、Benign 锚点、MI 与置信学习全部在本地 Python 确定性计算，数值零幻觉、可独立复核。",
         TEAL, BG_TEAL, BD_TEAL),
        ("设计动机 ② · LLM 只出主意不碰表",
         "规划层仅接收脱敏列级统计摘要，输出结构化 JSON；v1 替换为本地开源 LLM 解决出域缺陷。",
         BLUE, BG_BLUE, BD_BLUE),
        ("设计动机 ③ · 稀缺豁免兜底安全阀",
         "全局 Rare-4 稀缺攻击强制免删，即使上游控制面偶发误判（如健康对照），也能兜底保住 100% 留存。",
         NAVY, BG_LIGHT, BD_SLATE),
    ]
    mw, mgap = 6.72, 0.38
    for i, (ttl, desc, acc, bg, bd) in enumerate(motivs):
        lx = 0.65 + i * (mw + mgap)
        add_box(s6, lx, 8.36, mw, 2.34, bg=bg, border=bd, lw=1.6, radius=0.06)
        hdr = add_box(s6, lx + 0.16, 8.50, mw - 0.32, 0.52, bg=acc, border=None, radius=0.22)
        set_shape_text(hdr, ttl, font_size=18.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        tb = s6.shapes.add_textbox(Inches(lx + 0.22), Inches(9.10), Inches(mw - 0.44), Inches(1.48))
        set_shape_text(tb, desc, font_size=16.0, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.25, zero_margins=True)

    add_conclusion_bar(
        s6,
        "一句话结论：LLM 只出主意，确定性工具负责计算和动手，每一步处置都有数值依据与 JSONL 审计日志。",
    )

    # =========================================================================
    # S7: 04 关键机制 I：确定性诊断工具链 (idx=14)
    # =========================================================================
    s7 = prs.slides[14]
    clear_body_keep_header(s7, "04", "关键机制 I：确定性诊断工具链（4 大核心算子）", status_tag="v0 预研结果")

    headers_s7 = ["诊断工具", "解决什么问题", "确定性判据（公式 / 逻辑）", "v0 实测实例（可核验）"]
    rows_s7 = [
        [
            "Benign 锚点\n单位推断",
            "1000× / 1024× / 1/8×\n跨节点量纲漂移",
            "以各节点 Benign（正常流）为分布锚点，结合物理守恒比值 sbytes / (spkts × smean) 推断精确缩放因子",
            "seed 102 Role B 守恒比 0.125（精确 1/8），还原因子 8.0；CIC17 准确放行 65.9× DDoS 突发",
        ],
        [
            "跨节点互信息\n(MI) 检测",
            "单节点局部作弊列\n与同义字段错位",
            "计算各节点特征与标签的归一化互信息 (mi_norm)，跨节点比对 robust_z 离群度（非全局特征即作弊列）",
            "seed 102 flow_audit_tag：单节点 1.0002 vs 同行 0.0013–0.0046（robust_z = 49.81）",
        ],
        [
            "置信学习 (CL)\n噪声估计",
            "局部节点 22%–35%\n标签翻转 / 投毒",
            "3 折交叉验证估计 suspected_noise_rate、高置信冲突率与平均自置信度（CL = 用模型置信度找可疑错标）",
            "seed 102 屏蔽作弊列后 Role C 噪声率 0.2258（自置信 0.408）vs 健康同行 0.04（0.82）",
        ],
        [
            "Rare-4\n稀缺类豁免",
            "防止去噪误删高危\n长尾稀缺攻击",
            "汇总全网类别计数识别极罕见类（Analysis / Backdoor / Shellcode / Worms），强制移出删除候选集",
            "Global-CL 无豁免误杀 26.0%；健康对照 seed 200–202 触发误清洗时靠豁免保住 100% 留存",
        ],
    ]
    add_styled_table(
        s7, left=0.65, top=1.82, width=20.92, height=6.92,
        headers=headers_s7, rows=rows_s7,
        col_widths=[2.6, 3.0, 7.6, 7.7],
        header_bg=NAVY, font_size=15.8, header_size=17.5,
        align_left_cols={0, 1, 2, 3},
        highlight_cells={
            (0, 0): (BG_TEAL, TEAL, True),
            (1, 0): (BG_BLUE, BLUE, True),
            (2, 0): (BG_AMBER, AMBER_DARK, True),
            (3, 0): (BG_TEAL, TEAL, True),
        },
    )

    # Amber self-critique foreshadowing box
    foreshadow = add_box(s7, 0.65, 9.00, 20.92, 1.66, bg=BG_AMBER, border=AMBER, lw=2.0, radius=0.08)
    set_shape_text(
        foreshadow,
        "主动自我批判（伏笔，详见第 13–14 页）：以上 4 项判据本质上都是确定性公式，并不依赖 LLM 才能计算。\n"
        "因此 v1 将它们完整工具化，同时交给强静态基线（Strong-Static）与 LLM 公平共用，以此客观检验 LLM 的不可替代边界！",
        font_size=18.2, bold=True, color=AMBER_DARK, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.32,
    )

    add_conclusion_bar(
        s7,
        "一句话结论：4 大确定性诊断算子确保数值精准可复核，也为 v1 构建「同工具强静态对照」打下公平底座。",
    )

    # =========================================================================
    # S8: 04 关键机制 II：LLM 规划 -> 校验 -> 沙箱执行 (idx=15)
    # =========================================================================
    s8 = prs.slides[15]
    clear_body_keep_header(s8, "04", "关键机制 II：LLM 规划 → 白名单校验 → 沙箱执行", status_tag="v0 预研结果")

    # Left: vertical swimlane diagram
    add_box(s8, 0.65, 1.78, 11.10, 8.92, bg=WHITE, border=BD_SLATE, lw=1.4, radius=0.04)
    add_fitted_picture(s8, FIG_DIR / "fig_m2_planning_swimlane.png", 0.78, 1.88, 10.84, 8.72)

    # Right: Real JSON plan snippet from runs/seed_102/plan_Ours-Full.json (light gray monospace!)
    add_box(s8, 12.00, 1.78, 9.57, 6.72, bg=BG_CODE, border=BD_SLATE, lw=1.6, radius=0.05)
    jhdr = add_box(s8, 12.18, 1.94, 9.21, 0.56, bg=NAVY, border=None, radius=0.20)
    set_shape_text(jhdr, "真实计划片段（来源：runs/seed_102/plan_Ours-Full.json）",
                   font_size=17.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    json_snippet = (
        '{\n'
        '  "globally_rare_classes": ["Analysis", "Backdoor", "Shellcode", "Worms"],\n'
        '  "actions": [\n'
        '    {\n'
        '      "action": "drop_column",        // ① 白名单动作名\n'
        '      "col": "flow_audit_tag",        // ② 目标字段\n'
        '      "evidence": "node_2 mi_norm=1.0002 vs peers 0.0013-0.0046 (z=49.81)"\n'
        '    },\n'
        '    {\n'
        '      "action": "local_cl_clean",     // 局部去噪 + 稀缺豁免\n'
        '      "node": "node_2",               // ② 目标节点\n'
        '      "exempt_classes": ["Analysis", "Backdoor", "Shellcode", "Worms"],\n'
        '      "evidence": "noise=0.2258, self_conf=0.4082 vs peers ~0.04 / 0.82"\n'
        '    },\n'
        '    {\n'
        '      "action": "rescale",\n'
        '      "node": "node_4", "cols": ["sbytes", "dbytes", "sload", "dload"],\n'
        '      "factor": 8.0,                  // ③ 精确守恒因子\n'
        '      "evidence": "conservation ratio=0.125 (bytes vs bits), factor=8"\n'
        '    }\n'
        '  ]\n'
        '}'
    )
    tb_code = s8.shapes.add_textbox(Inches(12.22), Inches(2.60), Inches(9.15), Inches(5.78))
    set_shape_text(
        tb_code, json_snippet, font_size=13.2, bold=False, color=DEEP_TEXT,
        align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, line_spacing=1.18, zero_margins=True, font_name=FONT_MONO,
    )

    # Bottom-right: 3 security test categories (numbers on Slide 11)
    add_box(s8, 12.00, 8.68, 9.57, 2.02, bg=BG_TEAL, border=BD_TEAL, lw=1.6, radius=0.06)
    shdr = s8.shapes.add_textbox(Inches(12.22), Inches(8.78), Inches(9.15), Inches(0.46))
    set_shape_text(shdr, "配套三类安全单元验证（离线 pytest，实测数字见第 11 页）",
                   font_size=17.5, bold=True, color=TEAL, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
    tests_txt = (
        "• 越权拦截测试：验证禁止跨节点读取原始行、禁止白名单外任意代码/算子执行\n"
        "• 提示词防泄漏测试：验证系统提示与节点摘要隔离，杜绝注入真值或跨节点泄露\n"
        "• 执行器参数校验测试：验证缩放因子范围、目标列名存在性与空计划回退机制"
    )
    tb_t = s8.shapes.add_textbox(Inches(12.22), Inches(9.26), Inches(9.15), Inches(1.36))
    set_shape_text(tb_t, tests_txt, font_size=14.8, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.24, zero_margins=True)

    add_conclusion_bar(
        s8,
        "一句话结论：LLM 仅在 Schema 白名单约束下签发带数值 evidence 的计划，失败带错重试或回退 no_op，由禁网沙箱确定性执行。",
    )

    # =========================================================================
    # S9: 05 预研实验设计 (idx=16)
    # =========================================================================
    s9 = prs.slides[16]
    clear_body_keep_header(s9, "05", "预研实验设计：数据集口径、节点角色、基线与双层指标", status_tag="v0 预研结果")

    # Left Top: Dataset Table
    ds_headers = ["数据集", "预研用途", "规模", "边界与备注"]
    ds_rows = [
        ["UNSW-NB15", "主实验：4 节点联邦池\n+ 留出测试（10 类）", "池 82,332\n测 175,341", "两官方分区互不重叠；\n10 故障 + 3 健康对照"],
        ["CICIDS-2017", "跨库泛化（含周二带 IP\n与周五 DDoS 9 分片）", "7 正常分片\n+ 2 故障分片", "提示词零改动跨库；\n故障=1000×漂移+25%错标"],
        ["CICIDS-2018", "真实原生脏数据接入与\n跨版本列对齐清洗", "8,397 行\n样本文件", "v0 仅完成清洗验证；\n跨年下游评测列入 v1"],
    ]
    add_styled_table(
        s9, left=0.65, top=1.82, width=10.60, height=4.48,
        headers=ds_headers, rows=ds_rows,
        col_widths=[2.1, 3.1, 2.2, 3.2],
        header_bg=NAVY, font_size=14.5, header_size=15.5,
        align_left_cols={0, 1, 2, 3},
    )

    # Left Bottom: Prominent Amber UNSW Split Note (C8 exact numbers)
    unsw_note = add_box(s9, 0.65, 6.52, 10.60, 4.18, bg=BG_AMBER, border=AMBER, lw=2.0, radius=0.06)
    u_hdr = add_box(s9, 0.85, 6.68, 10.20, 0.54, bg=AMBER, border=None, radius=0.20)
    set_shape_text(u_hdr, "⚠ 关键口径主动说明：UNSW-NB15 训测分区方向（C8 核对）",
                   font_size=17.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    u_body = (
        "1. 互不重叠无泄漏：82,332 行与 175,341 行为 UNSW 官方独立分区。\n"
        "2. 科研目的：本项目评测「数据治理质量」而非刷 IDS 榜单。大分区作测试集使 Rare-4 测试样本达 5,009 条（训练集仅 1,682 条，约 3.0×；如 Worms 130 vs 44），大幅降低稀疏召回的估计方差（详见附录 B1）。\n"
        "3. v1 必做对照：将补跑官方原方向（175k 训练 / 82k 测试），双向报告以证明结论不依赖切分方向。"
    )
    tb_u = s9.shapes.add_textbox(Inches(0.90), Inches(7.32), Inches(10.10), Inches(3.26))
    set_shape_text(tb_u, u_body, font_size=15.2, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.28, zero_margins=True)

    # Right Top: 4-Node Roles Card
    add_header_card(
        s9, left=11.55, top=1.82, width=10.02, height=3.62,
        title="4 节点联邦角色（每局随机打乱节点 ID 与故障参数）",
        bullets=[
            ("Role A（健康基准，25,777 行 / 6 类）：", "仅含常见 6 类（含 Generic），无故障。"),
            ("Role B（量纲/别名，23,936 行 / 6 类）：", "注入单位漂移（1000×/1024×/1/8×）+ 3 别名 + 1.2% 脏行。"),
            ("Role C（错标/捷径，23,935 行 / 6 类）：", "注入 22%–35% 标签翻转 + 单节点伪特征作弊列。"),
            ("Node D（保稀硬负例，8,684 行 / 9 类）：", "不含 Generic，独占全部 1,682 条 Rare-4，本身零故障！"),
        ],
        accent=BLUE, bg=WHITE, border=BD_BLUE, title_size=18.5, body_size=15.0, space_after=6.0,
    )

    # Right Mid: Baselines Card
    add_header_card(
        s9, left=11.55, top=5.64, width=10.02, height=2.56,
        title="对照基线与命名修正（新增 C10 Strong-Static）",
        bullets=[
            ("传统基线：", "Raw-Merge · IForest · Global-CL · Naive-Static（原 Static-Pipeline，整表分位数阈值，非 Benign 锚点）。"),
            ("强静态基线：", "Strong-Static（C10 先行实测：与 LLM 共用同一套诊断工具，固定规则编排）。"),
            ("消融与上界：", "w/o Coordinator · w/o Anchor · w/o RareExempt · Ours (Full) · Oracle-Clean。"),
        ],
        accent=NAVY, bg=BG_LIGHT, border=BD_SLATE, title_size=18.0, body_size=14.8, space_after=5.0,
    )

    # Right Bottom: Dual-Layer Metrics Card
    add_header_card(
        s9, left=11.55, top=8.38, width=10.02, height=2.32,
        title="双层评测体系（10 盲测 seed 100–109 + 3 健康对照 seed 200–202）",
        bullets=[
            ("控制面指标：", "单位修复率 · 别名修复率 · 噪声检出 · Node D 误处置 · 场景级健康特异度。"),
            ("下游 IDS 指标：", "RF + HistGB（默认 & balanced 加权）10 类 Macro-F1 与 Rare-4 召回率。"),
        ],
        accent=TEAL, bg=BG_TEAL, border=BD_TEAL, title_size=18.0, body_size=15.0, space_after=6.0,
    )

    add_conclusion_bar(
        s9,
        "一句话结论：采用严格盲测种子隔离与「控制面 + 下游」双层评测，主动披露 UNSW 分区口径并将旧基线正名为 Naive-Static。",
    )

    # =========================================================================
    # S10: 06 预研结果 I：主结果表（双层指标 + Strong-Static 实测） (idx=17)
    # =========================================================================
    s10 = prs.slides[17]
    clear_body_keep_header(s10, "06", "预研结果 I：UNSW-NB15 主结果表（双层指标 + C10 强静态对照）", status_tag="v0 预研结果", title_size=26.5)

    headers_s10 = [
        "指标层 / 评价指标", "Raw-\nMerge", "Naive-\nStatic*", "Global-\nCL",
        "w/o\nCoord ①", "w/o\nRareEx", "Strong-Static\n(C10 实测)", "Ours\n(Full)", "Oracle\n(上界)",
    ]
    rows_s10 = [
        ["控制面｜单位修复率", "—", "0.608", "—", "0.000", "1.000", "1.000", "1.000", "1.000"],
        ["控制面｜别名修复率", "—", "0.000", "—", "0.000", "1.000", "0.883", "1.000", "1.000"],
        ["控制面｜Node D 误处置(10局)", "0", "100 ⚠", "误杀26%", "5", "0", "0", "0", "0"],
        ["控制面｜健康场景特异度(3局)", "—", "0/3", "—", "0/3", "0/3", "3/3", "0/3 ②", "3/3"],
        ["下游｜RF Macro-F1", "0.4857", "0.4158", "0.4799", "0.5269 ①", "0.5173", "0.5164", "0.5173", "0.5185"],
        ["下游｜RF Rare-4 召回", "0.2186", "0.0000", "0.2003", "0.2966 ①", "0.2224", "0.2232", "0.2224", "0.2256"],
        ["下游｜HistGB Macro-F1(默认)", "0.4419", "0.4131", "0.4398", "0.4726", "0.4700", "0.4707", "0.4700", "0.4739"],
        ["下游｜HistGB Rare-4 (默认)", "0.2153", "0.0156", "0.2030", "0.1985", "0.1719 ③", "0.1785", "0.1719 ③", "0.1812"],
        ["下游｜HistGB Balanced(C2 F1/R4)", "0.423/0.494", "—", "—", "—", "—", "0.541/0.487", "0.544/0.468", "0.549/0.451"],
    ]
    hl_s10 = {
        # Control plane highlights
        (0, 4): (BG_AMBER, AMBER_DARK, True),
        (1, 4): (BG_AMBER, AMBER_DARK, True),
        (1, 6): (BG_AMBER, AMBER_DARK, True),
        (1, 7): (BG_TEAL, TEAL, True),
        (2, 2): (BG_RED, RED, True),
        (2, 3): (BG_RED, RED, True),
        (3, 6): (BG_TEAL, TEAL, True),
        (3, 7): (BG_AMBER, AMBER_DARK, True),
        # Downstream highlights
        (4, 2): (BG_RED, RED, True),
        (4, 4): (BG_AMBER, AMBER_DARK, True),
        (4, 7): (BG_BLUE, BLUE, True),
        (5, 2): (BG_RED, RED, True),
        (5, 4): (BG_AMBER, AMBER_DARK, True),
        (7, 7): (BG_AMBER, AMBER_DARK, True),
        (8, 7): (BG_TEAL, TEAL, True),
        (8, 6): (BG_BLUE, BLUE, True),
    }
    add_styled_table(
        s10, left=0.65, top=1.74, width=20.92, height=4.74,
        headers=headers_s10, rows=rows_s10,
        col_widths=[4.2, 1.85, 1.85, 1.85, 2.0, 1.85, 2.45, 2.35, 2.0],
        header_bg=NAVY, font_size=13.2, header_size=13.5,
        highlight_cells=hl_s10, align_left_cols={0},
    )

    fn_tb = s10.shapes.add_textbox(Inches(0.65), Inches(6.50), Inches(20.92), Inches(0.38))
    set_shape_text(
        fn_tb,
        "注：① w/o Coord 虚高属降采样假象（见第 12 页）；② 健康对照误报（见第 12 页）；③ HistGB 默认无权重（C2 加权后 Full 达 0.5444）；* Naive-Static 整表阈值（见第 13 页）。",
        font_size=13.2, bold=True, color=AMBER_DARK, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, zero_margins=True,
    )

    add_box(s10, 0.65, 6.90, 20.92, 3.92, bg=WHITE, border=BD_SLATE, lw=1.2, radius=0.04)
    add_fitted_picture(s10, FIG_DIR / "fig_m3_dual_layer_comparison.png", 0.78, 6.96, 20.66, 3.80)

    add_conclusion_bar(
        s10,
        "一句话结论：Ours(Full) 控制面全 1.00、下游紧贴 Oracle；Strong-Static 追平数值项但语义别名仅 0.883，且单一 F1 存在假象必须双层同看。",
        size=19.5,
    )

    # =========================================================================
    # S11: 06 预研结果 II：运行开销、安全测试与 CIC18 真实脏数据 (idx=18)
    # =========================================================================
    s11 = prs.slides[18]
    clear_body_keep_header(s11, "06", "预研结果 II：运行开销、安全单测与 CIC18 真实脏数据", status_tag="v0 预研结果")

    # Left Top: C4 Runtime & Security table
    c4_headers = ["运行 / 安全指标", "v0 实测值（精确核对）", "口径与来源"]
    c4_rows = [
        ["平均 Token / 场景", "63,362（10 故障）\n60,481（全 13 场景）", "runs/*/llm_meta\n均值 10.3 次调用"],
        ["平均耗时 / 场景", "136.35 s 端到端墙钟\n= 79.62 s API + 56.73 s 工具", "C4 核对：API 纯延迟\n+ 本地 Python 诊断"],
        ["JSON 首次通过率", "9/10（全 13 场景 12/13）\n重试后 100% 合法", "仅 seed 102 重试 1 次\n其余全部 0 重试"],
        ["安全单元单测\n(pytest 9/9)", "越权拦截 4/4 · 防泄漏 2/2\n执行器参数校验 3/3", "单元级预设用例\n对抗注入列入 v1"],
    ]
    add_styled_table(
        s11, left=0.65, top=1.80, width=10.55, height=3.88,
        headers=c4_headers, rows=c4_rows,
        col_widths=[2.8, 4.4, 3.35],
        header_bg=NAVY, font_size=14.0, header_size=15.0,
        align_left_cols={0, 1, 2},
        highlight_cells={
            (2, 1): (BG_TEAL, TEAL, True),
            (3, 1): (BG_TEAL, TEAL, True),
        },
    )

    # Left Mid: 10-cell dot matrix for json_retries [0,0,1,0,0,0,0,0,0,0]
    add_box(s11, 0.65, 5.84, 10.55, 1.38, bg=BG_LIGHT, border=BD_SLATE, lw=1.4, radius=0.08)
    dm_lbl = s11.shapes.add_textbox(Inches(0.85), Inches(5.92), Inches(10.15), Inches(0.40))
    set_shape_text(dm_lbl, "10 盲测场景（seed 100–109）JSON 重试次数点阵：9 绿（0 重试）· 1 黄（1 重试）",
                   font_size=14.8, bold=True, color=NAVY, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
    retries_10 = [0, 0, 1, 0, 0, 0, 0, 0, 0, 0]
    for i, rcnt in enumerate(retries_10):
        dx = 0.88 + i * 1.01
        col = TEAL if rcnt == 0 else AMBER
        cell_box = add_box(s11, dx, 6.40, 0.88, 0.66, bg=col, border=None, radius=0.18)
        set_shape_text(cell_box, f"s{100+i}\n({rcnt})", font_size=12.5, bold=True, color=WHITE,
                       align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, zero_margins=True, line_spacing=1.0)

    # Left Bottom: Compact Run Evidence Table (replacing old dark terminal screenshot!)
    ev_hdr_tb = s11.shapes.add_textbox(Inches(0.65), Inches(7.36), Inches(10.55), Inches(0.40))
    set_shape_text(ev_hdr_tb, "运行证据表缩略（10+3 场景真实 JSONL 日志，完整 13 行见附录 B3）",
                   font_size=15.0, bold=True, color=NAVY, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
    ev_headers = ["Seed", "场景类型", "Tokens", "API/端到端", "重试", "审计日志文件"]
    ev_rows = [
        ["100", "fault_eval", "56,873", "63.0 / 139.5s", "0", "transcripts/seed_100/Ours-Full.jsonl"],
        ["102", "fault_eval", "77,063", "100.9 / 166.5s", "1", "transcripts/seed_102/Ours-Full.jsonl"],
        ["109", "fault_eval", "58,759", "73.4 / 133.4s", "0", "transcripts/seed_109/Ours-Full.jsonl"],
        ["200–202", "clean_ctrl×3", "50,879均", "47.4 / 98.5s", "0", "transcripts/seed_200..202/Ours-Full.jsonl"],
    ]
    add_styled_table(
        s11, left=0.65, top=7.78, width=10.55, height=2.92,
        headers=ev_headers, rows=ev_rows,
        col_widths=[1.1, 1.55, 1.35, 1.85, 0.75, 3.95],
        header_bg=BLUE, font_size=12.0, header_size=13.0,
        align_left_cols={5},
        highlight_cells={(1, 4): (BG_AMBER, AMBER_DARK, True)},
    )

    # Right Top: CIC18 Cleaning Funnel
    add_box(s11, 11.45, 1.80, 10.12, 6.26, bg=WHITE, border=BD_SLATE, lw=1.4, radius=0.04)
    add_fitted_picture(s11, FIG_DIR / "fig_m4_cic18_funnel.png", 11.58, 1.88, 9.86, 6.10)

    # Right Bottom: CICIDS-2017 FPR Granularity Clarification (C9)
    add_header_card(
        s11, left=11.45, top=8.24, width=10.12, height=2.46,
        title="CICIDS-2017 跨库结果与误报粒度统一定义（C9 核对）",
        bullets=[
            ("跨库表现：", "9 时序分片（含周二带 IP）故障检出 2/2 (100%)，正常分片误报 0/7 (0.0%)，对比 Naive-Static 误报 5/7 (71.4%)。"),
            ("粒度区分：", "此处 FPR=0.0% 为混合场景内的「分片级特异度」，与 UNSW 全健康池的「场景级特异度 (0/3)」属不同统计粒度。"),
        ],
        accent=TEAL, bg=BG_TEAL, border=BD_TEAL, title_size=16.8, body_size=14.2, space_after=6.0,
    )

    add_conclusion_bar(
        s11,
        "一句话结论：每场景均值 6.3 万 Token、136.35s 端到端，JSON 首次通过 9/10、安全单测 9/9，且已实测清洗 CIC18 原生脏数据。",
    )

    # =========================================================================
    # S12: 07 问题发现 I：三处反常数据的根因 (idx=19)
    # =========================================================================
    s12 = prs.slides[19]
    clear_body_keep_header(s12, "07", "问题发现 I：三处反常数据的根因剖析与实证闭环", status_tag="问题发现")

    anomalies = [
        ("① w/o Coord 下游反超 Oracle",
         [
             ("现象：", "去掉协调者后 RF Macro-F1 达 0.5269（Rare-4 0.2966），反超 Full (0.5173) 甚至零故障 Oracle (0.5185)。"),
             ("根因：", "w/o Coord 控制面修复率全 0.00，Role B（23.9k 多数类）1000× 漂移未修使其偏离测试分布，在 RF(balanced_subsample) 下等效降采样 30% 多数类。"),
             ("一手证据（C1 实证）：", "在 Oracle 上整弃 Role B → RF 0.5244 / R4 0.2566；不修 Role B 漂移 → RF 0.5231 / R4 0.2635，均直接反超 Oracle！"),
             ("v1 整改：", "坚持「控制面 + 下游」双层指标并报，并同步报告 10 类逐类 F1。"),
         ]),
        ("② 健康对照场景特异度 0/3",
         [
             ("现象：", "在全健康对照 seed 200–202 中，3/3 场景均对健康的 Node D 误触发 local_cl_clean。"),
             ("根因：", "Node D 实为 9 类（不含最易类 Generic，8,684 行），同行 A/B/C 为 6 类（~24k 行），其基线噪声率天然偏高（0.108–0.110 vs 0.040–0.045），相对离群必成「矮子里拔高个」。"),
             ("一手证据（C3 离线验证）：", "虽靠豁免保住 100% 留存（F1 0.495–0.504），但仍属误报；改用「绝对门槛 + 同构标签分组」两级门控后特异度 0/3 → 3/3，故障检出保持 10/10！"),
             ("v1 整改：", "固化两级门控、同构分组与默认 no_op 先验（详见附录 B2）。"),
         ]),
        ("③ RareEx 差值 0 / HistGB 召回降",
         [
             ("现象：", "消融 w/o RareEx 差值 +0.0000；默认 HistGB Rare-4 召回在 Full (17.19%) / Oracle (18.12%) 均低于 Raw (21.53%)。"),
             ("根因：", "故障局控制面已 10/10 放行 Node D，安全阀未触发；HistGB 默认无类别权重，修复多数类后偏向 98% 多数类（但 Macro-F1 净升 +2.81 点）。"),
             ("一手证据（C2 实证）：", "Global-CL 无豁免误杀 26.0%、健康局靠豁免保住 100%；C2 加 class_weight='balanced' 后 Full Macro-F1 跃升 0.5444 / R4 0.4675（远超 Raw 0.4228）。"),
             ("v1 整改：", "新增健康节点误处置压力测试验证安全阀；HistGB 统一报告加权口径。"),
         ]),
    ]
    cw, cgap = 6.72, 0.38
    for i, (ttl, items) in enumerate(anomalies):
        lx = 0.65 + i * (cw + cgap)
        add_box(s12, lx, 1.80, cw, 8.88, bg=WHITE, border=BD_AMBER, lw=1.8, radius=0.05)
        hdr = add_box(s12, lx + 0.16, 1.96, cw - 0.32, 0.64, bg=AMBER, border=None, radius=0.20)
        set_shape_text(hdr, ttl, font_size=19.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

        row_colors = [(BG_LIGHT, DEEP_TEXT), (BG_AMBER, AMBER_DARK), (BG_BLUE, BLUE), (BG_TEAL, TEAL)]
        row_ys = [2.74, 4.38, 6.46, 8.94]
        row_hs = [1.50, 1.94, 2.34, 1.58]
        for j, ((lead, rest), (rbg, rcol), ry, rh) in enumerate(zip(items, row_colors, row_ys, row_hs)):
            add_box(s12, lx + 0.18, ry, cw - 0.36, rh, bg=rbg, border=BD_SLATE if j == 0 else None, lw=0.8, radius=0.08)
            tb = s12.shapes.add_textbox(Inches(lx + 0.30), Inches(ry + 0.06), Inches(cw - 0.60), Inches(rh - 0.12))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            p = tf.paragraphs[0]
            p.line_spacing = 1.20
            r1 = p.add_run(); r1.text = lead; r1.font.name = FONT_MAIN; r1.font.size = Pt(15.2); r1.font.bold = True; r1.font.color.rgb = rcol
            r2 = p.add_run(); r2.text = rest; r2.font.name = FONT_MAIN; r2.font.size = Pt(14.8); r2.font.color.rgb = DARK_TEXT

    add_conclusion_bar(
        s12,
        "一句话结论：三个反常均能追溯到具体日志并用 C1/C2/C3 独立复现验证——我们没有修饰数据，改的是评测体系与判据方法。",
    )

    # =========================================================================
    # S13: 07 问题发现 II：四个方向性问题 (idx=20)
    # =========================================================================
    s13 = prs.slides[20]
    clear_body_keep_header(s13, "07", "问题发现 II：四个方向性问题（决定 v1 路线重塑）", status_tag="问题发现")

    quads = [
        ("方向问题 ① · LLM 不可替代边界不清",
         "• 我们承认什么：单位守恒比 (0.125)、跨节点 MI、CL 噪声率本质上是确定性公式；v0 将其混入 LLM 决策链，稀释了 LLM 的真实贡献。\n"
         "• 为什么重要：若 50 行规则就能完成主体判断，引入 LLM 将面临「高开销套壳」质疑。\n"
         "• v1 去向（→ 第 14 页）：数值判断全部下沉工具，LLM 退守异构 Schema 对齐 / 单位语义 / 未见故障编排。",
         AMBER, BG_AMBER, BD_AMBER),
        ("方向问题 ② · 静态基线偏弱（疑似稻草人）",
         "• 我们承认什么：v0 的 Naive-Static 用整表分位数阈值，导致 Node D 误改 100 次；而共用同一诊断工具的强静态规则其实能追平大部分数值项。\n"
         "• 为什么重要：C10 先行实测已证明 Strong-Static RF 达 0.5164、健康 3/3，但语义别名仅 0.8833 < Full 1.0000。\n"
         "• v1 去向（→ 第 14 页）：正式采用 Naive-Static / Strong-Static / LLM 三档公平对照。",
         AMBER, BG_AMBER, BD_AMBER),
        ("方向问题 ③ · 故障注入太「干净」，缺真实脏污",
         "• 我们承认什么：UNSW 的量纲漂移、作弊列与标签翻转均为受控脚本注入（便于取真值），除 CIC18 坏表头/Inf 外尚未覆盖复杂现网脏数据。\n"
         "• 为什么重要：受控注入难以检验模型在非典型异常组合下的鲁棒性。\n"
         "• v1 去向（→ 第 14–15 页）：扩展 NAT/流不对称、探针截断丢包、CIC17 跨日与 CIC17→18 跨年概念漂移。",
         BLUE, BG_BLUE, BD_BLUE),
        ("方向问题 ④ · 公网中转 API 与安全定位冲突",
         "• 我们承认什么：v0 为快速验证调用第三方公网中转站 api.openai-next.com（deepseek-v4-1-flash-261017）。\n"
         "• C6 隐私审计：核查全部 40 份 JSONL（412 条外发记录），IPv4 / 原始行 / 时间戳命中均为 0；但中转方不可信，仅属「缓解」而非「合规」。\n"
         "• v1 去向（→ 第 14 页）：切换本地开源 LLM（Qwen2.5-7B/14B）+ 禁网沙箱，量化安全-能力权衡。",
         RED, BG_RED, BD_RED),
    ]
    qw, qh, qgap_x, qgap_y = 10.26, 4.28, 0.40, 0.34
    for i, (ttl, body, acc, bg, bd) in enumerate(quads):
        r, c = divmod(i, 2)
        lx = 0.65 + c * (qw + qgap_x)
        ty = 1.80 + r * (qh + qgap_y)
        add_box(s13, lx, ty, qw, qh, bg=bg, border=bd, lw=1.8, radius=0.05)
        hdr = add_box(s13, lx + 0.18, ty + 0.16, qw - 0.36, 0.62, bg=acc, border=None, radius=0.20)
        set_shape_text(hdr, ttl, font_size=20.0, bold=True, color=WHITE, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE)
        tb = s13.shapes.add_textbox(Inches(lx + 0.24), Inches(ty + 0.90), Inches(qw - 0.48), Inches(qh - 1.06))
        set_shape_text(tb, body, font_size=16.0, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.30, zero_margins=True)

    add_conclusion_bar(
        s13,
        "一句话结论：这四个方向性问题无法靠调参补救，它们直接定义了 v1 开题方案的四大技术转向。",
    )

    # =========================================================================
    # S14: 08 技术路线调整：v0 -> v1 (idx=21)
    # =========================================================================
    s14 = prs.slides[21]
    clear_body_keep_header(s14, "08", "技术路线调整：v0 预研原型 → v1 开题方案", status_tag="v1 计划")

    add_box(s14, 0.65, 1.78, 20.92, 8.92, bg=WHITE, border=BD_SLATE, lw=1.4, radius=0.04)
    add_fitted_picture(s14, FIG_DIR / "fig_m5_v0_to_v1_roadmap.png", 0.78, 1.86, 20.66, 8.76)

    add_conclusion_bar(
        s14,
        "一句话结论：确定性计算交给规则工具，开放语义编排交给 LLM，敏感流量数据与模型推理全部留在本地。",
    )

    # =========================================================================
    # S15: 08 下一阶段实验设计：可被证伪的假设 (idx=22)
    # =========================================================================
    s15 = prs.slides[22]
    clear_body_keep_header(s15, "08", "下一阶段实验设计：实验矩阵与可证伪假设（H1–H4）", status_tag="v1 计划")

    # Left Top: Experiment Matrix Table
    m_headers = ["方法 \\ 评测场景", "已知故障\n同构 Schema", "未见故障\n组合", "异构 Schema\n(17/18/UNSW)", "全健康\n对照池", "真实脏数据\n& 提示注入"]
    m_rows = [
        ["Naive-Static", "弱基准", "弱基准", "不适用", "0/3", "弱基准"],
        ["Strong-Static\n(同工具固定规则)", "预期打平\n(检验 H1)", "验证规则\n覆盖短板", "手写正则\n换源受限", "3/3\n(已验证)", "对照基线"],
        ["LLM-Agent\n(本地 7B/14B)", "预期打平\n(检验 H1)", "验证优势\n(检验 H2)", "验证优势\n(检验 H2)", "目标 3/3\n(检验 H3)", "重点评测\n+ 对抗防御"],
        ["LLM-Agent\n(云端对照)", "能力上限\n对照", "量化差距\n(检验 H4)", "量化差距\n(检验 H4)", "对照", "量化代价\n(检验 H4)"],
    ]
    add_styled_table(
        s15, left=0.65, top=1.82, width=10.75, height=4.76,
        headers=m_headers, rows=m_rows,
        col_widths=[2.45, 1.65, 1.65, 1.85, 1.45, 1.70],
        header_bg=NAVY, font_size=13.5, header_size=13.8,
        align_left_cols={0},
        highlight_cells={
            (1, 1): (BG_BLUE, BLUE, True),
            (2, 2): (BG_TEAL, TEAL, True),
            (2, 3): (BG_TEAL, TEAL, True),
            (2, 4): (BG_TEAL, TEAL, True),
            (3, 5): (BG_AMBER, AMBER_DARK, True),
        },
    )

    # Left Bottom: Real dirty data + UNSW reverse-direction + Prompt injection
    add_header_card(
        s15, left=0.65, top=6.80, width=10.75, height=3.88,
        title="v1 真实脏数据构造与补充对照（全部可取真值）",
        bullets=[
            ("NAT / 流不对称：", "基于 CIC17 带 IP 版本（cic2017_tuesday_withIP.csv）按网段聚合交换/截断上下行，原始流作真值。"),
            ("探针截断 / 丢包：", "按包数上限截断 Fwd/Bwd Packets 并重算派生流特征，检验非典型漂移治理。"),
            ("跨日与跨年漂移：", "CIC17 周一训 → 周二至周五测；CIC17 → CIC18 跨年概念漂移下游评测。"),
            ("对抗与原方向对照：", "字段名/取值植入提示注入测越权防御；补跑 UNSW 官方原方向（175k 训 / 82k 测）。"),
        ],
        accent=NAVY, bg=BG_LIGHT, border=BD_SLATE, title_size=17.5, body_size=14.6, space_after=6.0,
    )

    # Right: 4 Hypotheses + Falsification Fallback Plan
    hyps = [
        ("H1 · 同构已知打平", "已知故障 + 同构 Schema 下，Strong-Static ≈ LLM（差距小于预设阈值）→ 预期成立并如实报告（C10 已现雏形）。", BLUE, BG_BLUE, BD_BLUE),
        ("H2 · 异构未见优势", "在异构 Schema（跨数据集列对齐）与未见故障组合上，LLM 控制面修复率显著高于 Strong-Static（多 seed 配对检验）。", TEAL, BG_TEAL, BD_TEAL),
        ("H3 · 健康门控闭环", "启用两级门控与同构分组后，全健康场景特异度 ≥ 2/3（目标 3/3），且不损失故障场景检出率。", TEAL, BG_TEAL, BD_TEAL),
        ("H4 · 本地能力代价", "本地 Qwen2.5-7B/14B 相对云端的 JSON 合法率与控制面修复率降幅在可接受范围内，定量刻画安全-能力权衡。", BLUE, BG_BLUE, BD_BLUE),
    ]
    for i, (ht, hb, acc, bg, bd) in enumerate(hyps):
        hy = 1.82 + i * 1.72
        add_box(s15, 11.68, hy, 9.89, 1.56, bg=bg, border=bd, lw=1.5, radius=0.06)
        pill = add_box(s15, 11.84, hy + 0.16, 2.75, 1.24, bg=acc, border=None, radius=0.14)
        set_shape_text(pill, ht, font_size=16.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, word_wrap=True)
        tb = s15.shapes.add_textbox(Inches(14.76), Inches(hy + 0.12), Inches(6.65), Inches(1.32))
        set_shape_text(tb, hb, font_size=15.0, color=DARK_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.24, zero_margins=True)

    # Falsification contingency box
    fb = add_box(s15, 11.68, 8.76, 9.89, 1.92, bg=BG_AMBER, border=AMBER, lw=2.0, radius=0.06)
    set_shape_text(
        fb,
        "★ 科学证伪预案（若 H2 最终不成立）：\n"
        "若异构/未见场景下 LLM 未显著超越 Strong-Static，则如实得出结论——「LLM 在安全数据治理中更适合作为可审计解释层与交互层，而非核心数值决策层」，同样作为严谨研究结论汇报。",
        font_size=15.4, bold=True, color=AMBER_DARK, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.26,
    )

    add_conclusion_bar(
        s15,
        "一句话结论：实验矩阵围绕 H1–H4 可证伪假设设计，且预先写明 H2 不成立时的科研结论预案，坚持实证而非包装。",
    )

    # =========================================================================
    # S16: 09 进度计划（甘特表） (idx=23)
    # =========================================================================
    s16 = prs.slides[23]
    clear_body_keep_header(s16, "09", "进度计划（6 周里程碑甘特图）", status_tag="v1 计划")

    add_box(s16, 0.65, 1.78, 20.92, 8.92, bg=WHITE, border=BD_SLATE, lw=1.4, radius=0.04)
    add_fitted_picture(s16, FIG_DIR / "fig_m6_gantt.png", 0.78, 1.88, 20.66, 8.72)

    add_conclusion_bar(
        s16,
        "一句话结论：按 6 周里程碑推进，优先保住第 1–3 周核心闭环（反常修复 + Strong-Static + 本地开源化），确保高质量结题。",
    )

    # =========================================================================
    # S17: 09 分工、交付物与风险应对 (idx=24)
    # =========================================================================
    s17 = prs.slides[24]
    clear_body_keep_header(s17, "09", "团队分工、核心交付物与风险应对", status_tag="v1 计划")

    # Left: Team Division
    add_header_card(
        s17, left=0.65, top=1.82, width=6.55, height=8.86,
        title="团队分工（4 模块并行协作）",
        bullets=[
            ("成员 A [请填写姓名]\n", "负责确定性诊断工具化、两级门控（C3）落地与 Strong-Static 强静态基线工程化。"),
            ("成员 B [请填写姓名]\n", "负责 LLM 语义编排层优化、JSON 约束解码与本地 Qwen2.5-7B/14B (Ollama/vLLM) 部署。"),
            ("成员 C [请填写姓名]\n", "负责真实脏数据构造（NAT/截断/跨年漂移）、CIC18 下游与 UNSW 原方向对照评测。"),
            ("成员 D [请填写姓名]\n", "负责安全单元测试、提示注入对抗评测、隐私审计脚本及结题报告与演示文档。"),
        ],
        accent=NAVY, bg=WHITE, border=BD_SLATE, title_size=19.0, body_size=15.8, line_spacing=1.28, space_after=14.0,
    )

    # Mid: Deliverables
    add_header_card(
        s17, left=7.48, top=1.82, width=6.60, height=8.86,
        title="结题核心交付物清单（5 项可核验）",
        bullets=[
            ("① 可复现代码仓库：", "一键运行脚本、依赖锁定、README 与完整单元测试套件。"),
            ("② 全量审计日志集：", "全部实验场景与三档基线的 JSONL 原始执行与对话轨迹。"),
            ("③ 实证实验报告：", "双层指标主表、H1–H4 假设检验与配对统计显著性分析。"),
            ("④ 安全专项评测报告：", "越权拦截、防泄漏日志审计、本地化代价与提示注入对抗结果。"),
            ("⑤ 结题答辩与现场演示：", "终版汇报 PPT + 现场随机抽检 JSONL 与本地沙箱实跑演示。"),
        ],
        accent=TEAL, bg=BG_TEAL, border=BD_TEAL, title_size=19.0, body_size=15.8, line_spacing=1.28, space_after=12.0,
    )

    # Right: Risks & Mitigations Table
    add_box(s17, 14.36, 1.82, 7.21, 8.86, bg=WHITE, border=BD_AMBER, lw=1.6, radius=0.05)
    rh = add_box(s17, 14.54, 1.98, 6.85, 0.60, bg=AMBER, border=None, radius=0.20)
    set_shape_text(rh, "关键风险识别与应对预案", font_size=19.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    r_headers = ["潜在风险", "低成本应对预案"]
    r_rows = [
        ["本地小模型\nJSON 合法率低", "采用约束解码 / 语法引导输出 + 带错重试；必要时升至 14B 量化模型"],
        ["H2 假设\n最终不成立", "严格执行科学预案，将结论调整为「解释与审计层」，不改变工程交付"],
        ["本地推理\n算力不足", "优先采用 7B Q4/Q8 量化版；适当精简场景数，但保留多 seed 检验"],
        ["真实脏数据\n缺少真值", "以原始洁净流量为真值，仅施加物理可逆变换（NAT / 截断 / 跨日）"],
    ]
    add_styled_table(
        s17, left=14.54, top=2.74, width=6.85, height=7.76,
        headers=r_headers, rows=r_rows,
        col_widths=[2.35, 4.50],
        header_bg=NAVY, font_size=15.0, header_size=16.0,
        align_left_cols={0, 1},
        highlight_cells={
            (0, 0): (BG_AMBER, AMBER_DARK, True),
            (1, 0): (BG_AMBER, AMBER_DARK, True),
            (2, 0): (BG_BLUE, BLUE, True),
            (3, 0): (BG_BLUE, BLUE, True),
        },
    )

    add_conclusion_bar(
        s17,
        "一句话结论：4 模块并行分工、5 项硬核交付物与 4 类风险预案齐备，保证下一阶段按期高质量交付。",
    )

    # =========================================================================
    # S18: 总结与致谢 (idx=33)
    # =========================================================================
    s18 = prs.slides[33]
    for sh in find_shapes_by_substr(s18, "敬请老师批评指正"):
        sh.top = Inches(2.86)
        sh.height = Inches(1.06)
        set_shape_text(sh, "恳请各位老师批评指正", font_size=62, bold=True, color=NAVY, align=PP_ALIGN.CENTER, word_wrap=False, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)
    for sh in find_shapes_by_substr(s18, "基于多模态磁共振"):
        sh.top = Inches(4.12)
        sh.height = Inches(0.62)
        set_shape_text(
            sh,
            "基于 LLM 智能体的多源安全数据质量协同治理 · 期中开题与预研进展汇报",
            font_size=23.5, bold=True, color=BLUE, align=PP_ALIGN.CENTER, word_wrap=False, valign=MSO_ANCHOR.MIDDLE, zero_margins=True,
        )
    for sh in list(s18.shapes):
        if sh.shape_type.name == "GROUP" and 9.0 <= sh.top.inches <= 10.8:
            sh._element.getparent().remove(sh._element)

    # 3 crisp A/B/C summary strips cleanly inside gray border frame
    sum_strips = [
        ("A. 预研跑通", "UNSW / CIC17 / CIC18 端到端实测，13 场景 JSONL 日志可查，安全单测 9/9", TEAL, BG_TEAL, BD_TEAL),
        ("B. 问题看清", "3 处反常数据 C1/C2/C3 实证闭环，4 项方向边界坦诚直面并定位根因", AMBER, BG_AMBER, BD_AMBER),
        ("C. 路线修正", "计算下沉工具、LLM 专注语义编排、强静态对照、本地开源防出域", BLUE, BG_BLUE, BD_BLUE),
    ]
    for i, (tag, txt, acc, bg, bd) in enumerate(sum_strips):
        sy = 5.10 + i * 1.06
        add_box(s18, 2.35, sy, 17.52, 0.90, bg=bg, border=bd, lw=1.5, radius=0.14)
        tp = add_box(s18, 2.55, sy + 0.14, 2.60, 0.62, bg=acc, border=None, radius=0.26)
        set_shape_text(tp, tag, font_size=19.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        tb = s18.shapes.add_textbox(Inches(5.40), Inches(sy + 0.08), Inches(14.20), Inches(0.74))
        set_shape_text(tb, txt, font_size=19.0, bold=True, color=DEEP_TEXT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, zero_margins=True)

    footer_pill = add_box(s18, 1.85, 9.52, 18.52, 0.96, bg=NAVY, border=None, radius=0.35)
    set_shape_text(
        footer_pill,
        "《网络空间安全实训（中级）》期中开题汇报   ·   汇报人：[请填写成员姓名]   ·   指导教师：[请填写]   ·   2026年11月",
        font_size=21.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, zero_margins=True,
    )

    # =========================================================================
    # S19 (B1): 附录 B1 — UNSW-NB15 口径详解 (idx=25)
    # =========================================================================
    sb1 = prs.slides[25]
    clear_body_keep_header(sb1, "B1", "附录 B1：UNSW-NB15 分区口径与 4 节点类别分布（C8）", status_tag="附录备份", title_size=27.5)

    c8 = sup["C8_unsw_partition_counts"]
    b1_headers = ["攻击类别", "训练池 (82k)", "占比", "留出测试 (175k)", "占比", "测/训比", "类别属性"]
    b1_rows = []
    b1_hl = {}
    for ri, (cls_name, info) in enumerate(c8["all_10_classes"].items()):
        is_r4 = info["is_rare4"]
        b1_rows.append([
            cls_name,
            f"{info['unsw_train_82k']:,}",
            f"{info['unsw_train_pct']:.2f}%",
            f"{info['unsw_test_175k']:,}",
            f"{info['unsw_test_pct']:.2f}%",
            f"{info['test_to_train_ratio']:.2f}×",
            "Rare-4 稀缺" if is_r4 else "常见 6 类",
        ])
        if is_r4:
            for ci in range(7):
                b1_hl[(ri, ci)] = (BG_AMBER, AMBER_DARK, ci in (0, 3, 6))
    b1_rows.append(["Rare-4 合计", "1,682", "2.04%", "5,009", "2.86%", "2.98×", "核心保稀目标"])
    for ci in range(7):
        b1_hl[(10, ci)] = (BG_TEAL, TEAL, True)

    add_styled_table(
        sb1, left=0.65, top=1.80, width=11.75, height=8.88,
        headers=b1_headers, rows=b1_rows,
        col_widths=[2.2, 1.65, 1.25, 1.85, 1.25, 1.35, 2.2],
        header_bg=NAVY, font_size=14.2, header_size=14.8,
        highlight_cells=b1_hl, align_left_cols={0, 6},
    )

    # Right Top: 4-Node Split Table
    n_headers = ["节点角色", "行数", "类别数", "含 Generic?", "Rare-4 数", "实验角色"]
    n_rows = [
        ["Role A", "25,777", "6 类", "是", "0", "健康基准"],
        ["Role B", "23,936", "6 类", "是", "0", "漂移+别名+脏行"],
        ["Role C", "23,935", "6 类", "是", "0", "错标+作弊列"],
        ["Node D", "8,684", "9 类", "否", "1,682 (100%)", "健康稀缺硬负例"],
    ]
    add_styled_table(
        sb1, left=12.68, top=1.80, width=8.89, height=3.35,
        headers=n_headers, rows=n_rows,
        col_widths=[1.25, 1.25, 1.0, 1.25, 1.85, 2.29],
        header_bg=BLUE, font_size=13.8, header_size=14.0,
        align_left_cols={0, 5},
        highlight_cells={(3, 0): (BG_AMBER, AMBER_DARK, True), (3, 2): (BG_AMBER, AMBER_DARK, True), (3, 4): (BG_TEAL, TEAL, True)},
    )

    # Right Bottom: Rationale & v1 Reverse-Direction Plan
    add_header_card(
        sb1, left=12.68, top=5.38, width=8.89, height=5.30,
        title="分区选择依据与 v1 原方向对照计划",
        bullets=[
            ("零数据泄漏：", "82,332 行与 175,341 行为 UNSW-NB15 官方预设独立分区，记录完全不重叠。"),
            ("稀疏方差控制：", "Worms 在 82k 分区仅 44 条、在 175k 分区达 130 条；Rare-4 总测试量达 5,009 条（约 2.98×），显著提升长尾召回估计稳定性。"),
            ("精准纠偏事实：", "经 C8 核查，Node D 实际含 9 类（不含 Generic，8,684 行），这也是其在健康对照中基线噪声率偏高的结构性根源之一。"),
            ("v1 双向验证：", "第 6 周按官方原方向（175k 训练 / 82k 测试）补跑下游评测并双向报告。"),
        ],
        accent=NAVY, bg=BG_LIGHT, border=BD_SLATE, title_size=18.0, body_size=15.0, space_after=10.0,
    )

    add_conclusion_bar(
        sb1,
        "附录 B1 结论：大分区留出测试使 Rare-4 样本扩大近 3 倍（5,009 vs 1,682）且无泄漏，Node D 实为 9 类（不含 Generic），v1 将补原方向对照。",
        size=19.5,
    )

    # =========================================================================
    # S20 (B2): 附录 B2 — Clean Ctrl 误触发证据与两级门控验证 (idx=28)
    # =========================================================================
    sb2 = prs.slides[28]
    clear_body_keep_header(sb2, "B2", "附录 B2：健康对照误触发证据与两级门控离线验证（C3）", status_tag="附录备份", title_size=27.0)

    # Left: Detailed C3 comparison table
    b2_headers = ["对照分组 / 节点", "类别数 K", "样本行数", "原始噪声率", "冲突率", "平均自置信", "1−1/K 归一", "两级门控结果"]
    b2_rows = [
        ["seed 200 · Node D (健康)", "9 (无Gen)", "8,684", "0.1091", "0.0671", "0.6455", "0.1227", "不触发 (放行)"],
        ["seed 201 · Node D (健康)", "9 (无Gen)", "8,684", "0.1079", "0.0640", "0.6461", "0.1214", "不触发 (放行)"],
        ["seed 202 · Node D (健康)", "9 (无Gen)", "8,684", "0.1094", "0.0670", "0.6453", "0.1231", "不触发 (放行)"],
        ["seed 200–202 · 同行 A/B/C", "6 (含Gen)", "~24,000", "0.040–0.045", "0.021–0.024", "0.814–0.819", "0.048–0.055", "不触发 (放行)"],
        ["seed 100–109 · 真噪声 Role C", "6 (含Gen)", "23,935", "0.197–0.231", "0.107–0.132", "0.382–0.476", "0.237–0.277", "触发 10/10 ✓"],
    ]
    b2_hl = {
        (0, 3): (BG_AMBER, AMBER_DARK, True), (1, 3): (BG_AMBER, AMBER_DARK, True), (2, 3): (BG_AMBER, AMBER_DARK, True),
        (0, 7): (BG_TEAL, TEAL, True), (1, 7): (BG_TEAL, TEAL, True), (2, 7): (BG_TEAL, TEAL, True),
        (4, 3): (BG_RED, RED, True), (4, 5): (BG_RED, RED, True), (4, 7): (BG_BLUE, BLUE, True),
    }
    add_styled_table(
        sb2, left=0.65, top=1.80, width=12.60, height=5.05,
        headers=b2_headers, rows=b2_rows,
        col_widths=[3.0, 1.35, 1.25, 1.45, 1.25, 1.35, 1.35, 1.60],
        header_bg=NAVY, font_size=13.2, header_size=13.5,
        highlight_cells=b2_hl, align_left_cols={0},
    )

    # Left Bottom: C3 key structural finding & two-stage gate design
    add_header_card(
        sb2, left=0.65, top=7.08, width=12.60, height=3.60,
        title="C3 核心结构性发现与两级门控设计（离线验证 3/3 + 10/10）",
        bullets=[
            ("为何单靠标量 K 归一不够：", "Node D 缺失最易类 Generic（准确率 ~98%）且承载全部 4 个高难 Rare-4、样本量仅同行 1/3，单纯除以 1−1/K 或 log K 仅略微缩小差距。"),
            ("两级门控规则：", "① 绝对门槛底线（noise ≥ 0.15 且 conflict ≥ 0.09 且 self_conf ≤ 0.60）；② 仅在标签集同构组（Jaccard ≥ 0.8，A/B/C 为 1.0 vs D 为 0.50）内做相对离群比对。"),
            ("离线验证结果：", "健康对照 seed 200–202 场景特异度从 0/3 提升至 3/3（FPR = 0.0%），且 10 个故障局真噪声节点检出保持 10/10 零漏检！"),
        ],
        accent=TEAL, bg=BG_TEAL, border=BD_TEAL, title_size=17.5, body_size=14.6, space_after=7.0,
    )

    # Right: Real seed_200 JSON snippet + downstream non-degradation note
    add_box(sb2, 13.52, 1.80, 8.05, 6.25, bg=BG_CODE, border=BD_SLATE, lw=1.6, radius=0.05)
    b2_jh = add_box(sb2, 13.70, 1.96, 7.69, 0.54, bg=AMBER, border=None, radius=0.20)
    set_shape_text(b2_jh, "seed_200 误触发原始记录（plan_Ours-Full.json）",
                   font_size=16.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    s200_snip = (
        '{\n'
        '  "action": "local_cl_clean",\n'
        '  "node": "node_2",  // 实际为健康 Node D\n'
        '  "exempt_classes": [\n'
        '    "Analysis", "Backdoor",\n'
        '    "Shellcode", "Worms"\n'
        '  ],\n'
        '  "evidence":\n'
        '    "suspected_noise_rate 0.110\n'
        '     vs peer 0.0414-0.0446,\n'
        '     conflict 0.0684 vs ~0.023,\n'
        '     self_conf 0.644 vs ~0.816"\n'
        '}'
    )
    tb_s200 = sb2.shapes.add_textbox(Inches(13.76), Inches(2.64), Inches(7.58), Inches(5.26))
    set_shape_text(tb_s200, s200_snip, font_size=14.2, color=DEEP_TEXT, align=PP_ALIGN.LEFT,
                   valign=MSO_ANCHOR.TOP, line_spacing=1.22, zero_margins=True, font_name=FONT_MONO)

    add_header_card(
        sb2, left=13.52, top=8.24, width=8.05, height=2.44,
        title="缓解事实（豁免兜底下游无损）",
        bullets=[
            ("Rare-4 留存率：", "seed 200–202 全部为 100.0%（零误删）。"),
            ("下游 RF Macro-F1：", "0.4950 / 0.5039 / 0.5043 vs Oracle 0.498，下游未受损但控制面误报必须根治。"),
        ],
        accent=NAVY, bg=BG_LIGHT, border=BD_SLATE, title_size=16.8, body_size=14.2, space_after=6.0,
    )

    add_conclusion_bar(
        sb2,
        "附录 B2 结论：健康 Node D（噪声 0.109 / 置信 0.645）与真噪声 Role C（0.21 / 0.43）边界清晰，两级门控已离线验证 3/3 闭环。",
        size=19.5,
    )

    # =========================================================================
    # S21 (B3): 附录 B3 — 全量运行证据表与可复现性清单 (idx=29)
    # =========================================================================
    sb3 = prs.slides[29]
    clear_body_keep_header(sb3, "B3", "附录 B3：全量运行证据表（10+3 场景）与可复现性清单", status_tag="附录备份", title_size=27.0)

    b3_headers = ["Seed", "场景", "运行起止时间 (2026-11-22)", "Calls", "Tokens", "API(s)", "端到端(s)", "重试", "JSONL 日志文件"]
    b3_rows = []
    b3_hl = {}
    for ri, r in enumerate(runtime_rows):
        st = r["start_ts"].split("T")[1]
        et = r["end_ts"].split("T")[1]
        stype = "故障盲测" if r["scenario_type"] == "fault_eval" else "健康对照"
        b3_rows.append([
            r["seed"],
            stype,
            f"{st}–{et}",
            r["llm_calls"],
            f"{int(r['total_tokens']):,}",
            f"{float(r['api_latency_s']):.1f}",
            f"{float(r['llm_elapsed_s']):.1f}",
            r["json_retries"],
            r["transcript_file"],
        ])
        if int(r["json_retries"]) > 0:
            b3_hl[(ri, 7)] = (BG_AMBER, AMBER_DARK, True)
        if r["scenario_type"] == "clean_control":
            b3_hl[(ri, 1)] = (BG_BLUE, BLUE, True)

    b3_rows.append(["10 故障均值", "10 局", "deepseek-v4-1-flash", "10.3", "63,362", "79.62", "136.35", "9/10首过", "工具均值 56.73s"])
    b3_rows.append(["全 13 均值", "13 局", "deepseek-v4-1-flash", "10.2", "60,481", "72.18", "127.61", "12/13首过", "工具均值 55.42s"])
    for ci in range(9):
        b3_hl[(13, ci)] = (BG_TEAL, TEAL, True)
        b3_hl[(14, ci)] = (BG_BLUE, NAVY, True)

    add_styled_table(
        sb3, left=0.65, top=1.78, width=14.65, height=8.92,
        headers=b3_headers, rows=b3_rows,
        col_widths=[1.2, 1.15, 2.35, 0.72, 1.25, 0.95, 1.10, 1.05, 4.88],
        header_bg=NAVY, font_size=11.4, header_size=12.2,
        highlight_cells=b3_hl, align_left_cols={8},
    )

    # Right: Reproducibility Checklist
    add_header_card(
        sb3, left=15.54, top=1.78, width=6.03, height=8.92,
        title="可复现性与审计核查清单",
        bullets=[
            ("模型与随机性：\n", "deepseek-v4-1-flash-261017，温度 T=0；Prompt SHA256 哈希冻结（见 stats.json）。"),
            ("日志目录结构：\n", "• course_project/runs/（计划与指标）\n• course_project/transcripts/（40 份对话）\n• course_project/results/（汇总 CSV/JSON）"),
            ("C6 隐私全量审计：\n", "40 份 JSONL（412 条外发记录）中 IPv4 / 原始行 / 时间戳 / 密钥命中均为 0。"),
            ("离线单测命令：\n", "pytest course_project/tests/\n（无外网密钥环境 9/9 全绿，验证安全边界不依赖 API）。"),
            ("现场抽检支持：\n", "答辩现场可随时打开任意 seed 的 JSONL 逐轮复核。"),
        ],
        accent=BLUE, bg=BG_LIGHT, border=BD_BLUE, title_size=18.0, body_size=14.0, line_spacing=1.24, space_after=10.0,
    )

    add_conclusion_bar(
        sb3,
        "附录 B3 结论：13 组盲测与健康对照全部具备完整时间戳、Token 账单与 JSONL 原始日志，支持答辩现场任意抽检核验。",
        size=19.5,
    )

    # =========================================================================
    # S22 (B4): 附录 B4 — 补充实证全表 (C1/C2/C10) 与控制面热图 (idx=30)
    # =========================================================================
    sb4 = prs.slides[30]
    clear_body_keep_header(sb4, "B4", "附录 B4：关键补充实证全表（C1 / C2 / C10）与控制面热图", status_tag="附录备份", title_size=26.5)

    # Left Top: C1 Downsampling Proof Table
    c1_hdr = sb4.shapes.add_textbox(Inches(0.65), Inches(1.76), Inches(10.50), Inches(0.42))
    set_shape_text(c1_hdr, "C1 降采样假象复现全表（UNSW 10 seed 均值，RF）", font_size=16.5, bold=True, color=NAVY, zero_margins=True)
    c1_headers = ["受控消融 / 降采样设置", "训练行数", "RF Macro-F1", "Rare-4 召回", "结论"]
    c1_rows = [
        ["Oracle-Clean（完整洁净基准）", "75,268", "0.5185", "0.2256", "零故障真值基准"],
        ["Oracle 随机丢弃 30% Role B", "68,198", "0.5218", "0.2376", "轻微抬升，已超基准"],
        ["Oracle 整弃 100% Role B", "51,700", "0.5244", "0.2566", "显著反超 Oracle"],
        ["Oracle 不修 Role B 漂移（仅留漂移）", "75,268", "0.5231", "0.2635", "直接复现漂移降采样"],
        ["Oracle 不修 B 且不洗 C", "82,332", "0.5198", "0.2834", "R4 跃升近 w/o Coord"],
        ["对照：w/o Coordinator（控制面全 0）", "82,332", "0.5269", "0.2966", "确证为统计假象"],
    ]
    add_styled_table(
        sb4, left=0.65, top=2.20, width=10.55, height=4.15,
        headers=c1_headers, rows=c1_rows,
        col_widths=[3.7, 1.3, 1.6, 1.6, 2.35],
        header_bg=NAVY, font_size=13.0, header_size=13.5,
        align_left_cols={0, 4},
        highlight_cells={
            (2, 2): (BG_AMBER, AMBER_DARK, True), (2, 3): (BG_AMBER, AMBER_DARK, True),
            (3, 2): (BG_AMBER, AMBER_DARK, True), (3, 3): (BG_AMBER, AMBER_DARK, True),
            (5, 2): (BG_RED, RED, True), (5, 3): (BG_RED, RED, True),
        },
    )

    # Left Bottom: C2 HistGB Balanced Table
    c2_hdr = sb4.shapes.add_textbox(Inches(0.65), Inches(6.54), Inches(10.50), Inches(0.42))
    set_shape_text(c2_hdr, "C2 HistGB 类别加权重评（10 seed 均值：默认 vs class_weight='balanced'）", font_size=16.0, bold=True, color=NAVY, zero_margins=True)
    c2_headers = ["方法", "默认\nMacro-F1", "默认\nR4 召回", "Balanced\nMacro-F1", "Balanced\nR4 召回", "Balanced\n二分类 F1"]
    c2_rows = [
        ["Raw-Merge", "0.4419", "0.2153", "0.4228", "0.4936", "0.8949"],
        ["Strong-Static (C10)", "0.4707", "0.1785", "0.5411", "0.4874", "—"],
        ["Ours-Full", "0.4700", "0.1719", "0.5444", "0.4675", "0.9504"],
        ["Oracle-Clean", "0.4739", "0.1812", "0.5485", "0.4507", "0.9502"],
    ]
    add_styled_table(
        sb4, left=0.65, top=6.98, width=10.55, height=3.70,
        headers=c2_headers, rows=c2_rows,
        col_widths=[2.3, 1.55, 1.55, 1.85, 1.75, 1.55],
        header_bg=TEAL, font_size=13.5, header_size=13.2,
        align_left_cols={0},
        highlight_cells={
            (2, 3): (BG_TEAL, TEAL, True), (2, 4): (BG_TEAL, TEAL, True), (2, 5): (BG_TEAL, TEAL, True),
            (0, 3): (BG_RED, RED, True),
        },
    )

    # Right Top: Existing fig3 control-plane heatmap
    add_box(sb4, 11.46, 1.80, 10.11, 5.56, bg=WHITE, border=BD_SLATE, lw=1.4, radius=0.04)
    add_fitted_picture(sb4, FIG_DIR / "fig3_ablation_control_plane.png", 11.58, 1.88, 9.87, 5.40)

    # Right Bottom: C10 Strong-Static diagnostic breakdown
    add_header_card(
        sb4, left=11.46, top=7.52, width=10.11, height=3.16,
        title="C10 Strong-Static 逐项拆解（精确锁定 LLM 语义边界）",
        bullets=[
            ("数值项全胜：", "单位修复 1.00、捷径 1.00、噪声 1.00、Node D 误处置 0、健康特异度 3/3；RF 0.5164 / HistGB 0.4707，与 Full 几乎打平（支撑 H1）。"),
            ("语义别名短板：", "仅靠分布分位数匹配别名仅得 0.8833（seed 102: 0.667, seed 105: 0.500, seed 107: 0.667），明显弱于 LLM 语义推断的 1.0000（指向 H2）。"),
        ],
        accent=BLUE, bg=BG_BLUE, border=BD_BLUE, title_size=17.0, body_size=14.4, space_after=8.0,
    )

    add_conclusion_bar(
        sb4,
        "附录 B4 结论：C1 确证降采样假象，C2 证清 HistGB 权重效应，C10 用实测精准定位了强静态规则在语义别名上的真实短板。",
        size=19.5,
    )

    # =========================================================================
    # Reorder & Drop Unused Slides Cleanly (zero duplicate_slide, zero rId mismatch)
    # =========================================================================
    xml_slides = prs.slides._sldIdLst
    sld_ids = list(xml_slides)
    keep_set = set(keep_indices)
    kept_elements = {idx: sld_ids[idx] for idx in keep_indices}
    for idx, el in enumerate(sld_ids):
        if idx not in keep_set:
            prs.part.drop_rel(el.rId)
        xml_slides.remove(el)
    for idx in keep_indices:
        xml_slides.append(kept_elements[idx])

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT_MIDTERM))
    print(f"Saved {len(prs.slides)} slides to {OUT_MIDTERM}")

    return OUT_MIDTERM


if __name__ == "__main__":
    build_deck()
