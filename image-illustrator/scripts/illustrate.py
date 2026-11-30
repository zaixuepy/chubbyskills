#!/usr/bin/env python3
"""
AI 配图生成器。
分析 Markdown 文章，找出适合配图的位置，自动生成配图 prompt 和占位符，
可选调用 AI 绘图 API 实际生成图片。
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"

ANALYSIS_PROMPT = """你是一位视觉设计专家。请分析以下文章，找出 3-5 个最适合配图的位置。

对每个位置，提供：
1. **位置**：应该在哪个段落/小节之后插入
2. **图片类型**：示意图/数据图表/概念图/场景图/流程图
3. **图片描述**（英文，50词以内，适合作为 DALL-E/Midjourney prompt）
4. **图片描述**（中文，30字以内）

输出格式（严格JSON）：
```json
[
  {{
    "after_section": "小节标题或段落关键词",
    "type": "示意图",
    "prompt_en": "English prompt for AI image generation",
    "prompt_cn": "中文配图描述"
  }}
]
```

只输出 JSON，不要其他内容。

---

文章内容：

{content}"""


def parse_frontmatter(text: str) -> tuple[dict, str]:
    meta = {}
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    key, _, val = line.partition(":")
                    meta[key.strip()] = val.strip().strip('"').strip("'")
            body = parts[2]
    return meta, body.strip()


def analyze_article(body: str) -> list[dict]:
    """分析文章，返回配图建议列表。"""
    content = body[:4000]

    if not DEEPSEEK_API_KEY:
        return _fallback_analysis(body)

    prompt = ANALYSIS_PROMPT.format(content=content)

    try:
        data = json.dumps({
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1500,
            "temperature": 0.5,
        }).encode()

        req = Request(
            DEEPSEEK_API_URL,
            data=data,
            headers={
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
        )
        with urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read())
            content_text = result["choices"][0]["message"]["content"]

        # 提取 JSON
        json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", content_text)
        if json_match:
            return json.loads(json_match.group(1))
        return json.loads(content_text)

    except Exception as e:
        print(f"  ⚠️  AI 分析失败: {e}，使用规则兜底", file=sys.stderr)
        return _fallback_analysis(body)


def _fallback_analysis(body: str) -> list[dict]:
    """无 API 时的兜底规则分析。"""
    suggestions = []
    sections = re.split(r"\n##\s+", body)

    for i, section in enumerate(sections):
        section = section.strip()
        if not section or len(section) < 50:
            continue

        title_match = re.match(r"^(.+)", section)
        title = title_match.group(1) if title_match else f"第{i+1}节"

        # 启发式判断配图类型
        if any(k in section for k in ["流程", "步骤", "架构", "系统"]):
            img_type = "流程图"
        elif any(k in section for k in ["数据", "增长", "统计", "%"]):
            img_type = "数据图表"
        elif any(k in section for k in ["对比", "比较", "差异", "vs"]):
            img_type = "对比图"
        elif any(k in section for k in ["场景", "案例", "示例"]):
            img_type = "场景图"
        else:
            img_type = "概念图"

        suggestions.append({
            "after_section": title[:30],
            "type": img_type,
            "prompt_en": f"Illustration for: {title[:50]}",
            "prompt_cn": f"配图：{title[:25]}",
        })

    return suggestions[:5]


def insert_placeholders(text: str, suggestions: list[dict]) -> str:
    """在文章中插入配图占位符。"""
    lines = text.splitlines()
    result = []
    inserted = set()

    for i, line in enumerate(lines):
        result.append(line)

        for j, s in enumerate(suggestions):
            if j in inserted:
                continue
            keyword = s["after_section"]
            if keyword and keyword in line:
                placeholder = (
                    f"\n<!-- AI_IMAGE_{j+1} -->\n"
                    f"> 🖼️ **配图建议 {j+1}** [{s['type']}]\n"
                    f"> 中文: {s['prompt_cn']}\n"
                    f"> English prompt: `{s['prompt_en']}`\n"
                    f"> <!-- 替换此占位符为实际图片: ![]({s['type']}_{j+1}.png) -->\n"
                )
                result.append(placeholder)
                inserted.add(j)

    # 未匹配到的放在末尾
    for j, s in enumerate(suggestions):
        if j not in inserted:
            placeholder = (
                f"\n<!-- AI_IMAGE_{j+1} -->\n"
                f"> 🖼️ **配图建议 {j+1}** [{s['type']}]\n"
                f"> 中文: {s['prompt_cn']}\n"
                f"> English prompt: `{s['prompt_en']}`\n"
                f"> <!-- 替换此占位符为实际图片: ![]({s['type']}_{j+1}.png) -->\n"
            )
            result.append(placeholder)

    return "\n".join(result)


def main():
    parser = argparse.ArgumentParser(description="AI 配图生成器")
    parser.add_argument("input", help="输入 markdown 文件路径")
    parser.add_argument("--output", "-o", help="输出路径 (默认 ~/Downloads/<原名>_配图版.md)")
    parser.add_argument("--inline", action="store_true", help="在原文章中插入占位符（否则只输出配图建议列表）")
    parser.add_argument("--dry-run", action="store_true", help="仅分析，不生成文件")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"❌ 文件不存在: {input_path}")
        sys.exit(1)

    text = input_path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)

    print(f"🖼️  分析配图位置: {meta.get('title', input_path.stem)}")

    suggestions = analyze_article(body)
    print(f"📷 找到 {len(suggestions)} 个配图建议:\n")

    for i, s in enumerate(suggestions):
        print(f"  {i+1}. [{s['type']}] {s['after_section']}")
        print(f"     CN: {s['prompt_cn']}")
        print(f"     EN: {s['prompt_en']}")
        print()

    if args.dry_run:
        print("🔍 [dry-run] 以上为配图建议，未生成文件")
        return

    # 生成配图建议报告
    date_str = datetime.now().strftime("%Y-%m-%d")
    report_lines = [
        f"---",
        f"title: {meta.get('title', '未标题')} — 配图建议",
        f"type: illustration-plan",
        f"source_note: {input_path.name}",
        f"tags: [配图, AI绘图, 插图]",
        f"created: {date_str}",
        f"---",
        f"",
        f"# 🖼️ 配图建议: {meta.get('title', '未标题')}",
        f"",
        f"> AI 自动分析 · {len(suggestions)} 个配图位置",
        f"",
    ]

    for i, s in enumerate(suggestions):
        report_lines.extend([
            f"## 配图 {i+1}: {s['type']}",
            f"",
            f"**插入位置**: {s['after_section']} 之后",
            f"",
            f"**中文描述**: {s['prompt_cn']}",
            f"",
            f"**AI 绘图 Prompt**:",
            f"```",
            f"{s['prompt_en']}",
            f"```",
            f"",
            f"---",
            f"",
        ])

    report_lines.extend([
        "## 🛠 下一步",
        "",
        "- [ ] 选择 AI 绘图工具（DALL-E 3 / Midjourney / Stable Diffusion）",
        "- [ ] 用上方的 English prompt 生成图片",
        "- [ ] 下载图片到 `40_Assets/` 目录",
        "- [ ] 用 `![描述](图片路径)` 替换文章中的占位符",
    ])

    report = "\n".join(report_lines)

    if args.output:
        output_path = Path(args.output)
    else:
        safe_name = re.sub(r"[^\w\s-]", "", input_path.stem)[:40]
        output_path = Path.home() / "Downloads" / f"{safe_name}_配图建议.md"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")
    print(f"✅ 配图建议已保存: {output_path}")

    # inline 模式
    if args.inline:
        inline_output = args.output or (
            Path.home() / "Downloads" / f"{input_path.stem}_配图版.md"
        )
        enriched = insert_placeholders(text, suggestions)
        Path(inline_output).write_text(enriched, encoding="utf-8")
        print(f"✅ 配图版文章已保存: {inline_output}")

    print(output_path)


if __name__ == "__main__":
    main()
