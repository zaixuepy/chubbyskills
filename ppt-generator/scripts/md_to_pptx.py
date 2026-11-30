#!/usr/bin/env python3
"""
Markdown → PPTX 转换器。
读取 frontmatter + 正文，按标题层级自动生成幻灯片。
每个 ## 标题 = 一张内容幻灯片，### = 子要点。
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

# ── 默认配色 ─────────────────────────────────────────────

ACCENT = RGBColor(0x4F, 0x46, 0xE5)       # 靛蓝
DARK = RGBColor(0x1E, 0x1B, 0x4B)         # 深紫黑
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT_BG = RGBColor(0xF8, 0xF7, 0xFF)     # 浅紫白
GRAY = RGBColor(0x6B, 0x72, 0x80)

# ── 解析 frontmatter ─────────────────────────────────────


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """解析 YAML frontmatter，返回 (meta, body)。"""
    meta = {}
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    key, _, val = line.partition(":")
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    # 处理列表值
                    if val.startswith("[") and val.endswith("]"):
                        val = [v.strip().strip('"').strip("'") for v in val[1:-1].split(",")]
                    meta[key] = val
            body = parts[2]
    return meta, body.strip()


# ── 幻灯片构建 ───────────────────────────────────────────


def add_title_slide(prs: Presentation, meta: dict) -> None:
    """封面幻灯片。"""
    slide_layout = prs.slide_layouts[6]  # blank
    slide = prs.slides.add_slide(slide_layout)

    # 背景色
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = DARK

    # 标题
    title_text = meta.get("title", "未标题")
    txBox = slide.shapes.add_textbox(Inches(1), Inches(2.5), Inches(8), Inches(1.5))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title_text
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = WHITE
    p.alignment = PP_ALIGN.LEFT

    # 副标题
    subtitle_parts = []
    if meta.get("author"):
        subtitle_parts.append(meta["author"])
    if meta.get("platform"):
        platform_names = {"douyin": "抖音", "bilibili": "B站", "xiaohongshu": "小红书"}
        subtitle_parts.append(platform_names.get(meta["platform"], meta["platform"]))
    if meta.get("domain"):
        subtitle_parts.append(meta["domain"])

    if subtitle_parts:
        txBox2 = slide.shapes.add_textbox(Inches(1), Inches(4.2), Inches(8), Inches(0.8))
        tf2 = txBox2.text_frame
        p2 = tf2.paragraphs[0]
        p2.text = " · ".join(subtitle_parts)
        p2.font.size = Pt(16)
        p2.font.color.rgb = GRAY

    # 日期
    txBox3 = slide.shapes.add_textbox(Inches(1), Inches(5.2), Inches(8), Inches(0.5))
    tf3 = txBox3.text_frame
    p3 = tf3.paragraphs[0]
    p3.text = datetime.now().strftime("%Y-%m-%d")
    p3.font.size = Pt(12)
    p3.font.color.rgb = GRAY


def add_section_slide(prs: Presentation, title: str) -> None:
    """章节分隔页。"""
    slide_layout = prs.slide_layouts[6]  # blank
    slide = prs.slides.add_slide(slide_layout)

    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = ACCENT

    txBox = slide.shapes.add_textbox(Inches(1), Inches(2.8), Inches(8), Inches(1.5))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(32)
    p.font.bold = True
    p.font.color.rgb = WHITE


def add_content_slide(prs: Presentation, title: str, bullets: list[str], level2: list[str] = None) -> None:
    """内容幻灯片：标题 + 要点列表。"""
    slide_layout = prs.slide_layouts[6]  # blank
    slide = prs.slides.add_slide(slide_layout)

    # 顶部 accent 线
    line = slide.shapes.add_shape(
        1,  # MSO_SHAPE.RECTANGLE
        Inches(0), Inches(0), Inches(10), Inches(0.06),
    )
    line.fill.solid()
    line.fill.fore_color.rgb = ACCENT
    line.line.fill.background()

    # 标题
    txBox = slide.shapes.add_textbox(Inches(0.8), Inches(0.5), Inches(8.4), Inches(0.8))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = DARK

    # 分隔线
    line2 = slide.shapes.add_shape(
        1, Inches(0.8), Inches(1.4), Inches(2), Inches(0.03),
    )
    line2.fill.solid()
    line2.fill.fore_color.rgb = ACCENT
    line2.line.fill.background()

    # 要点
    if bullets:
        txBox2 = slide.shapes.add_textbox(Inches(0.8), Inches(1.8), Inches(8.4), Inches(4.5))
        tf2 = txBox2.text_frame
        tf2.word_wrap = True

        for i, bullet in enumerate(bullets):
            if i == 0:
                p = tf2.paragraphs[0]
            else:
                p = tf2.add_paragraph()
            p.text = bullet
            p.font.size = Pt(16)
            p.font.color.rgb = DARK
            p.space_after = Pt(8)
            p.level = 0

        # 二级要点（可选）
        if level2:
            for item in level2:
                p = tf2.add_paragraph()
                p.text = item
                p.font.size = Pt(13)
                p.font.color.rgb = GRAY
                p.space_after = Pt(4)
                p.level = 1


def add_summary_slide(prs: Presentation, meta: dict) -> None:
    """结尾总结页。"""
    slide_layout = prs.slide_layouts[6]  # blank
    slide = prs.slides.add_slide(slide_layout)

    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = DARK

    txBox = slide.shapes.add_textbox(Inches(1), Inches(2.5), Inches(8), Inches(1))
    tf = txBox.text_frame
    p = tf.paragraphs[0]
    p.text = "感谢阅读"
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = WHITE
    p.alignment = PP_ALIGN.CENTER

    if meta.get("source"):
        txBox2 = slide.shapes.add_textbox(Inches(1), Inches(4), Inches(8), Inches(0.5))
        tf2 = txBox2.text_frame
        p2 = tf2.paragraphs[0]
        p2.text = f"来源: {meta['source']}"
        p2.font.size = Pt(11)
        p2.font.color.rgb = GRAY
        p2.alignment = PP_ALIGN.CENTER

    txBox3 = slide.shapes.add_textbox(Inches(1), Inches(4.5), Inches(8), Inches(0.5))
    tf3 = txBox3.text_frame
    p3 = tf3.paragraphs[0]
    p3.text = f"生成于 {datetime.now().strftime('%Y-%m-%d %H:%M')} · Powered by Claude Code"
    p3.font.size = Pt(10)
    p3.font.color.rgb = GRAY
    p3.alignment = PP_ALIGN.CENTER


# ── Markdown 解析 ─────────────────────────────────────────


def parse_markdown_body(body: str) -> list[dict]:
    """解析正文为幻灯片结构。"""
    slides = []
    current_slide = None
    current_bullets = []
    current_level2 = []

    for line in body.splitlines():
        line = line.strip()

        # 跳过空行和纯分隔线
        if not line or re.match(r"^[-*_]{3,}$", line):
            continue

        # H1 = 章节分隔页
        if line.startswith("# ") and not line.startswith("## "):
            if current_slide:
                current_slide["bullets"] = current_bullets
                current_slide["level2"] = current_level2
                slides.append(current_slide)
            current_slide = {"type": "section", "title": line[2:].strip()}
            current_bullets = []
            current_level2 = []
            continue

        # H2 = 内容页标题
        if line.startswith("## "):
            if current_slide:
                current_slide["bullets"] = current_bullets
                current_slide["level2"] = current_level2
                slides.append(current_slide)
            current_slide = {"type": "content", "title": line[3:].strip()}
            current_bullets = []
            current_level2 = []
            continue

        # H3 = 子标题（作为要点）
        if line.startswith("### "):
            current_bullets.append(line[4:].strip())
            continue

        # 列表项
        if re.match(r"^[-*]\s", line):
            text = re.sub(r"^[-*]\s+", "", line)
            # 过滤掉纯标记行
            if text and not text.startswith("---"):
                if current_slide and current_slide.get("type") == "content":
                    current_level2.append(text)
                else:
                    current_bullets.append(text)
            continue

        # blockquote
        if line.startswith("> "):
            quote_text = line[2:].strip()
            if quote_text and len(quote_text) < 150:
                current_level2.append(f"「{quote_text}」")
            continue

        # 普通段落
        if len(line) > 5 and not line.startswith("!"):
            # 清除 markdown 格式
            clean = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
            clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
            if len(clean) < 200:
                current_bullets.append(clean)
            else:
                current_bullets.append(clean[:200] + "…")

    # 最后一个 slide
    if current_slide:
        current_slide["bullets"] = current_bullets
        current_slide["level2"] = current_level2
        slides.append(current_slide)

    return slides


# ── 主入口 ────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="Markdown → PPTX 转换器")
    parser.add_argument("input", help="输入 markdown 文件路径")
    parser.add_argument("--output", "-o", help="输出 pptx 路径 (默认 ~/Downloads/<标题>.pptx)")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"❌ 文件不存在: {input_path}")
        sys.exit(1)

    text = input_path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)
    slides = parse_markdown_body(body)

    print(f"📄 标题: {meta.get('title', '未标题')}")
    print(f"📊 幻灯片: 封面 + {len(slides)} 张内容 + 结尾")

    # 创建 PPT
    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)

    # 封面
    add_title_slide(prs, meta)

    # 摘要页（如果有）
    summary = meta.get("summary", "")
    if summary:
        add_content_slide(prs, "摘要", [summary])

    # 内容页
    for s in slides:
        if s["type"] == "section":
            add_section_slide(prs, s["title"])
        else:
            add_content_slide(prs, s["title"], s.get("bullets", []), s.get("level2", []))

    # 结尾
    add_summary_slide(prs, meta)

    # 输出
    if args.output:
        output_path = Path(args.output)
    else:
        safe_title = re.sub(r"[^\w\s-]", "", meta.get("title", "output"))
        safe_title = re.sub(r"[-\s]+", "-", safe_title).strip("-")[:50]
        output_path = Path.home() / "Downloads" / f"{safe_title}.pptx"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    print(f"✅ PPT 已保存: {output_path}")
    print(output_path)


if __name__ == "__main__":
    main()
