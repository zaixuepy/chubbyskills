#!/usr/bin/env python3
"""Obsidian Markdown 质量门禁：发现乱码、HTML 泄漏和学习笔记排版倒置。"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ALLOWED_HTML = re.compile(r"</?(?:details|summary|br)\s*/?>\s*$", re.I)
HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
LITERAL_ESCAPE = re.compile(r"\\u[0-9a-fA-F]{4}")


def check_file(path: Path) -> list[str]:
    issues: list[str] = []
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["不是有效 UTF-8"]
    if "�" in text:
        issues.append("含 Unicode replacement character（疑似乱码）")
    if LITERAL_ESCAPE.search(text):
        issues.append("含未解码的 \\uXXXX")
    # Markdown 中代码示例常包含 XML/HTML 风格 token；只检查代码块/行内代码之外的正文。
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    prose = re.sub(r"`[^`\n]*`", "", prose)
    bad_tags = [m.group(0) for m in HTML_TAG.finditer(prose) if not ALLOWED_HTML.fullmatch(m.group(0))]
    if bad_tags:
        issues.append(f"含 HTML 泄漏，如 {bad_tags[0][:50]}")
    learning = text.find("## 💎 学习笔记")
    raw = text.find("## 📎 原始材料")
    if learning >= 0 and raw >= 0 and learning > raw:
        issues.append("学习笔记未置顶")
    if "## 视频文字稿" in text and "<details>" not in text:
        issues.append("视频文字稿未折叠")
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 1200 and not line.startswith("source:"):
            issues.append(f"第 {number} 行过长（{len(line)} 字符，疑似未排版转录）")
            break
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="扫描 Obsidian Markdown 质量问题")
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    files = [args.path] if args.path.is_file() else sorted(args.path.rglob("*.md"))
    failed = 0
    for path in files:
        issues = check_file(path)
        if issues:
            failed += 1
            print(f"❌ {path}")
            for issue in issues:
                print(f"   - {issue}")
    print(f"扫描 {len(files)} 篇：{failed} 篇需要处理")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
