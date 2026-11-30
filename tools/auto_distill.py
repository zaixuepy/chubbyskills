#!/usr/bin/env python3
"""
每日知识蒸馏。对 vault 00_Inbox 中的新内容进行 AI 摘要、标签补充，然后归档到 10_Sources。
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 让本模块可 import 同目录 tools 下的 hot_news / llm_client
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
import llm_client

VAULT_DIR = Path(os.environ.get("VAULT_DIR", Path.home() / ".claude/projects/knowledge-vault"))
INBOX_DIR = VAULT_DIR / "00_Inbox"
SOURCES_DIR = VAULT_DIR / "10_Sources"
ENRICH_SCRIPT = Path(__file__).resolve().parent.parent / "content-enrich" / "scripts" / "enrich.py"


def is_structural_note(path: Path) -> bool:
    """日报、索引和 Dashboard 不是待加工知识，绝不能被归档到 Sources。"""
    stem = path.stem
    return (
        stem.lower() in {"readme", "index"}
        or stem.startswith(("今日蒸馏_", "资讯日报_", "GitHub技术雷达_", "周报_"))
        or path.parent.name == "日报"
    )


def find_new_notes(inbox_dir: Path, hours: int = 24) -> list[Path]:
    """找到 inbox 中最近 N 小时内的新 markdown 文件（排除日报和 .gitkeep）。"""
    cutoff = datetime.now() - timedelta(hours=hours)
    notes = []
    for md in inbox_dir.rglob("*.md"):
        if is_structural_note(md):
            continue
        mtime = datetime.fromtimestamp(md.stat().st_mtime)
        if mtime > cutoff:
            # 跳过已加工过的
            content = md.read_text(encoding="utf-8")
            if "enriched: true" not in content:
                notes.append(md)
    return notes


def enrich_notes(notes: list[Path]) -> tuple[int, int]:
    """调用 content-enrich 加工笔记。"""
    if not notes:
        return 0, 0

    success = 0
    failed = 0
    for note in notes:
        if is_structural_note(note):
            continue
        try:
            result = subprocess.run(
                [sys.executable, str(ENRICH_SCRIPT), str(note)],
                capture_output=True, text=True, timeout=120,
            )
            if result.returncode == 0:
                success += 1
                print(f"  ✅ {note.name}")
            else:
                failed += 1
                print(f"  ❌ {note.name}: {result.stderr[:100]}")
        except Exception as e:
            failed += 1
            print(f"  ❌ {note.name}: {e}")
    return success, failed


def archive_notes(notes: list[Path]) -> int:
    """将加工完成的笔记归档到 10_Sources。"""
    archived = 0
    for note in notes:
        if is_structural_note(note):
            continue
        if not note.exists():
            continue
        content = note.read_text(encoding="utf-8")
        if "enriched: true" not in content:
            continue

        # 按平台分类归档
        platform = "other"
        for line in content.splitlines()[:30]:
            if line.startswith("platform:"):
                platform = line.split(":", 1)[1].strip()
                break

        dest_dir = SOURCES_DIR / platform
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / note.name

        if dest.exists():
            # 避免覆盖，加时间戳
            ts = datetime.now().strftime("%H%M%S")
            dest = dest_dir / f"{note.stem}_{ts}{note.suffix}"

        note.rename(dest)
        archived += 1
        print(f"  📦 {note.name} → {dest.relative_to(VAULT_DIR)}")

    return archived


def scan_recent_sources(hours: int = 24) -> list[Path]:
    """扫描今日新归档到 10_Sources 的笔记（近 N 小时 mtime，排除 README）。"""
    cutoff = datetime.now() - timedelta(hours=hours)
    notes: list[Path] = []
    if not SOURCES_DIR.exists():
        return notes
    for md in SOURCES_DIR.rglob("*.md"):
        if is_structural_note(md):
            continue
        try:
            mtime = datetime.fromtimestamp(md.stat().st_mtime)
        except OSError:
            continue
        if mtime > cutoff:
            notes.append(md)
    return notes


def _note_title(content: str, fallback: str) -> str:
    """取正文首个 `# 标题`，否则用 fallback。"""
    for line in content.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def _note_summary(content: str) -> str:
    """从 frontmatter 取 summary 字段。"""
    for line in content.splitlines()[:60]:
        if line.startswith("summary:"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return ""


def _is_action_header(stripped: str) -> bool:
    """判断某行是否为「行动清单 / ✅ 行动清单 / 待办」区块的标题行。"""
    keywords = ("行动清单", "待办")
    if stripped.startswith("#"):
        heading = stripped.lstrip("#").strip()
    elif stripped.startswith("**") and stripped.endswith("**"):
        heading = stripped.strip("*").strip()
    else:
        return False
    return any(k in heading for k in keywords)


def collect_action_items(notes: list[Path], max_items: int = 10) -> list[str]:
    """汇总今日笔记里「行动清单 / 待办」区块下的 `- [ ]` 条目。"""
    items: list[str] = []
    for note in notes:
        try:
            content = note.read_text(encoding="utf-8")
        except OSError:
            continue
        in_section = False
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") or (stripped.startswith("**") and stripped.endswith("**")):
                in_section = _is_action_header(stripped)
                continue
            if in_section and stripped.startswith("- [ ]"):
                text = stripped[5:].strip()
                if text:
                    items.append(text)
                    if len(items) >= max_items:
                        return items
    return items


def pick_best_note(notes: list[Path]) -> str:
    """把今日笔记标题+摘要喂给 LLM，选出最值得看的一条（≤50字）。降级返回占位文案。"""
    entries = []
    for note in notes:
        try:
            content = note.read_text(encoding="utf-8")
        except OSError:
            continue
        title = _note_title(content, note.stem)
        summary = _note_summary(content)
        entries.append(f"- 标题：{title}｜摘要：{summary}")
    if not entries:
        return "今日无新增内容"
    listing = "\n".join(entries)
    system = "你是知识管理助手，从今日归档的笔记里挑出最值得优先看的一条。"
    user = (
        "以下是今日新增笔记：\n"
        f"{listing}\n\n"
        "请选出最值得看的一条，用一句话（不超过 50 字）点明它的标题并说明为什么值得看。"
        "直接输出这句话，不要多余解释。"
    )
    try:
        return llm_client.chat(system, user, temperature=0.4, max_tokens=200, timeout=60).strip()
    except Exception as e:
        print(f"  ⚠️  今日结论 LLM 生成失败，已降级: {type(e).__name__} {e}", file=sys.stderr)
        return "今日无新增内容"


def generate_brief(processed_count: int, date_str: str) -> Path:
    """生成知识蒸馏简报；技术趋势由独立的 GitHub 技术雷达负责。"""
    # 今日新归档笔记（供行动项与结论使用）
    recent = scan_recent_sources(24)

    # 1) 可行动步骤
    actions = collect_action_items(recent, max_items=10)
    if actions:
        action_block = "\n".join(f"- [ ] {a}" for a in actions)
    else:
        action_block = "今日无新增行动项"

    # 2) 今日结论
    conclusion = pick_best_note(recent)

    brief_content = f"""---
title: 今日知识蒸馏 {date_str}
type: brief
tags: [日报, 知识蒸馏]
created: {date_str}
---

# 今日知识蒸馏 {date_str}

> 自动加工 · 共处理 {processed_count} 条新内容

## 📚 今日新增知识

- 新增归档：{len(recent)} 篇
- 技术趋势请查看：[[日报/GitHub技术雷达_{date_str}]]

## 🪜 可行动步骤

{action_block}

## ✅ 今日结论

{conclusion}

---

*生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}*
"""
    brief_path = INBOX_DIR / f"今日蒸馏_{date_str}.md"
    brief_path.write_text(brief_content, encoding="utf-8")
    return brief_path


def main():
    parser = argparse.ArgumentParser(description="每日知识蒸馏")
    parser.add_argument("--hours", type=int, default=24, help="处理最近 N 小时内的内容")
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不实际处理")
    args = parser.parse_args()

    date_str = datetime.now().strftime("%Y-%m-%d")

    print(f"🔬 每日知识蒸馏 {date_str}")
    print(f"📁 Vault: {VAULT_DIR}")

    notes = find_new_notes(INBOX_DIR, args.hours)
    print(f"📋 发现 {len(notes)} 条未加工内容")

    if not notes:
        print("✅ 没有新的未加工内容；继续检查已加工待归档笔记并更新简报")

    for n in notes:
        print(f"  📄 {n.relative_to(VAULT_DIR)}")

    if args.dry_run:
        print(f"\n🔍 [dry-run] 以上 {len(notes)} 条将被处理")
        return

    # Step 1: Enrich
    print(f"\n🤖 Step 1: AI 摘要+标签...")
    success, failed = enrich_notes(notes)
    processed = [n for n in notes if n.exists() and "enriched: true" in n.read_text(encoding="utf-8")]

    # Step 2: 也找出 Inbox 中已经 enriched 但尚未归档的文件
    already_enriched = []
    for md in INBOX_DIR.rglob("*.md"):
        if is_structural_note(md):
            continue
        content_s = md.read_text(encoding="utf-8")
        if "enriched: true" in content_s:
            already_enriched.append(md)

    if already_enriched:
        print(f"\n📋 发现 {len(already_enriched)} 条已加工待归档")

    # Step 3: Archive
    print(f"\n📦 Step 3: 归档到 Sources...")
    archived = archive_notes(notes)
    archived += archive_notes(already_enriched)

    # Step 3: Generate brief
    print(f"\n📝 Step 3: 生成简报...")
    brief_path = generate_brief(len(processed), date_str)
    print(f"  ✅ {brief_path.relative_to(VAULT_DIR)}")

    print(f"\n{'='*50}")
    print(f"✅ 加工: {success} 成功 / {failed} 失败")
    print(f"📦 归档: {archived} 条")


if __name__ == "__main__":
    main()
