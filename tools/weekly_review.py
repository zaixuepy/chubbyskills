#!/usr/bin/env python3
"""
每周知识复盘。扫描一周内的 Sources 和 Processed，去重检查、提炼方法、生成周报。
"""

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

VAULT_DIR = Path(os.environ.get("VAULT_DIR", Path.home() / ".claude/projects/knowledge-vault"))
SOURCES_DIR = VAULT_DIR / "10_Sources"
PROCESSED_DIR = VAULT_DIR / "20_Processed"
DASHBOARD_DIR = VAULT_DIR / "30_Dashboards"


def find_week_notes(since_date: datetime) -> list[Path]:
    """找到指定日期之后的笔记。"""
    notes = []
    for directory in [SOURCES_DIR, PROCESSED_DIR]:
        if not directory.exists():
            continue
        for md in directory.rglob("*.md"):
            mtime = datetime.fromtimestamp(md.stat().st_mtime)
            if mtime > since_date:
                notes.append(md)
    return notes


def check_duplicates(notes: list[Path]) -> list[tuple[Path, Path]]:
    """检查重复笔记（基于父目录 + 标题 + 内容长度组合）。

    排除结构性 / 非内容文件（README、index、周报_ / 今日蒸馏_ / 资讯日报_ 前缀），
    避免不同平台目录下的同名 README 等被误判为重复。
    """
    from collections import defaultdict

    def is_structural(stem: str) -> bool:
        low = stem.lower()
        if low in ("readme", "index"):
            return True
        return stem.startswith(("周报_", "今日蒸馏_", "资讯日报_"))

    seen = defaultdict(list)
    for note in notes:
        if is_structural(note.stem):
            continue
        title = note.stem.lower().strip()[:50]
        # 纳入父目录名，避免不同平台目录下同名文件互撞
        parent = note.parent.name.lower().strip()
        try:
            content_len = note.stat().st_size
        except OSError:
            content_len = 0
        key = (parent, title, content_len)
        seen[key].append(note)
    return [(v[0], v[1]) for v in seen.values() if len(v) > 1]


def extract_insights(notes: list[Path]) -> list[str]:
    """从本周笔记中提炼关键洞察。"""
    all_tags = set()
    all_titles = []

    for note in notes:
        try:
            content = note.read_text(encoding="utf-8")
            for line in content.splitlines()[:40]:
                if line.startswith("title:"):
                    all_titles.append(line.split(":", 1)[1].strip().strip('"'))
                if line.startswith("auto_tags:") or line.startswith("tags:"):
                    tags_str = line.split(":", 1)[1].strip()
                    for tag in tags_str.strip("[]").split(","):
                        tag = tag.strip().strip("'\"")
                        if tag:
                            all_tags.add(tag)
        except Exception:
            pass

    insights = [
        f"本周共处理 {len(notes)} 条内容",
        f"热门标签: {', '.join(sorted(all_tags)[:10])}",
    ]

    if all_titles:
        insights.append(f"代表性内容: {all_titles[0][:60]}")

    return insights


def generate_weekly_report(
    notes: list[Path],
    duplicates: list,
    insights: list[str],
    week_start: str,
    week_end: str,
) -> str:
    """生成周报 Markdown。"""
    lines = [
        f"---",
        f"title: 知识库周报 {week_start} ~ {week_end}",
        f"type: weekly_review",
        f"tags: [周报, 复盘]",
        f"created: {week_end}",
        f"---",
        f"",
        f"# 知识库周报",
        f"",
        f"> {week_start} ~ {week_end}",
        f"",
        f"## 统计概览",
        f"",
    ]

    lines.extend(f"- {insight}" for insight in insights)

    lines.extend([
        f"",
        f"## 重复内容检查",
        f"",
    ])

    if duplicates:
        for a, b in duplicates:
            lines.append(f"- ⚠️ 疑似重复: `{a.name}` ↔ `{b.name}`")
    else:
        lines.append("- ✅ 未发现重复内容")

    lines.extend([
        f"",
        f"## 本周内容清单",
        f"",
    ])

    for note in sorted(notes, key=lambda p: p.stat().st_mtime, reverse=True)[:20]:
        rel = note.relative_to(VAULT_DIR)
        mtime = datetime.fromtimestamp(note.stat().st_mtime).strftime("%m-%d %H:%M")
        lines.append(f"- [{note.stem[:60]}]({rel}) — {mtime}")

    if len(notes) > 20:
        lines.append(f"- ... 以及另外 {len(notes) - 20} 条")

    lines.extend([
        f"",
        f"---",
        f"*周报生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
    ])

    return "\n".join(lines)


def main():
    today = datetime.now()
    # 本周一
    week_start = today - timedelta(days=today.weekday())
    week_start_str = week_start.strftime("%Y-%m-%d")
    week_end_str = today.strftime("%Y-%m-%d")

    print(f"📊 知识库周报")
    print(f"📅 周期: {week_start_str} ~ {week_end_str}")
    print(f"📁 Vault: {VAULT_DIR}")

    notes = find_week_notes(week_start)
    print(f"📋 本周内容: {len(notes)} 条")

    if not notes:
        print("这周还没有新内容。")
        return

    duplicates = check_duplicates(notes)
    if duplicates:
        print(f"⚠️ 疑似重复: {len(duplicates)} 对")

    insights = extract_insights(notes)

    report = generate_weekly_report(notes, duplicates, insights, week_start_str, week_end_str)

    report_filename = f"周报_{week_start_str}_{week_end_str}.md"
    report_path = DASHBOARD_DIR / report_filename
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"✅ 周报已生成: {report_path.relative_to(VAULT_DIR)}")
    print(report_path)


if __name__ == "__main__":
    main()
