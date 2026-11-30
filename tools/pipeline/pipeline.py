#!/usr/bin/env python3
from __future__ import annotations
"""
统一采集流水线。
输入任意平台链接 → 自动识别 → 采集 → content-enrich 加工 → 推入 vault Inbox。

一条命令替代：手动采集 + 手动加工 + 手动归档。
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# ── 路径常量 ─────────────────────────────────────────────

CHUBBYSKILLS_DIR = Path("/Users/zhangyuxiang/.claude/projects/chubbyskills")
VAULT_DIR = Path(os.environ.get("VAULT_DIR", Path.home() / ".claude/projects/knowledge-vault"))
VAULT_INBOX = VAULT_DIR / "00_Inbox"
DOWNLOADS = Path.home() / "Downloads"
ASR_PYTHON = Path(os.environ.get("ASR_PYTHON", "/opt/anaconda3/bin/python"))

# 采集脚本映射
CAPTURE_SCRIPTS = {
    "douyin": CHUBBYSKILLS_DIR / "douyin-transcribe" / "scripts" / "transcribe.py",
    "bilibili": CHUBBYSKILLS_DIR / "bilibili-transcribe" / "scripts" / "transcribe.py",
    "xiaohongshu": CHUBBYSKILLS_DIR / "xiaohongshu-ingest" / "scripts" / "fetch_note.py",
}

ENRICH_SCRIPT = CHUBBYSKILLS_DIR / "content-enrich" / "scripts" / "enrich.py"
DEEP_DISTILL_SCRIPT = CHUBBYSKILLS_DIR / "tools" / "deep_distill.py"

# 复用 cleanup_media 的清理函数（入库后删本次媒体残留）
sys.path.insert(0, str(CHUBBYSKILLS_DIR / "tools"))
import cleanup_media  # noqa: E402

# MediaCrawler 兜底
MEDIACRAWLER_DIR = Path("/Users/zhangyuxiang/.claude/projects/MediaCrawler")
MEDIACRAWLER_PYTHON = MEDIACRAWLER_DIR / "venv" / "bin" / "python"
MEDIACRAWLER_MAIN = MEDIACRAWLER_DIR / "main.py"

# ── 平台识别 ─────────────────────────────────────────────


def detect_platform(url: str) -> str:
    if re.search(r"douyin\.com", url):
        return "douyin"
    if re.search(r"xiaohongshu\.com|xhslink\.com", url):
        return "xiaohongshu"
    if re.search(r"bilibili\.com|b23\.tv|BV[a-zA-Z0-9]+", url):
        return "bilibili"
    raise ValueError(f"无法识别平台: {url}")


# ── 采集 ─────────────────────────────────────────────────


def capture(url: str, platform: str, output_dir: Path, skip_video_transcript: bool = False) -> Path | None:
    """调用对应采集脚本。返回输出文件路径。"""
    script = CAPTURE_SCRIPTS.get(platform)
    if not script or not script.is_file():
        print(f"  ❌ 采集脚本不存在: {script}")
        return None

    print(f"  📡 调用 {script.name} ...")
    python_bin = str(ASR_PYTHON) if platform == "xiaohongshu" and ASR_PYTHON.is_file() else sys.executable
    cmd = [python_bin, str(script), url, "-o", str(output_dir)]
    if platform == "xiaohongshu" and skip_video_transcript:
        cmd.append("--no-video")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        print(f"  ❌ 采集超时 (600s)")
        return None

    if result.returncode != 0:
        print(f"  ❌ 采集失败 (exit={result.returncode})")
        if result.stderr:
            err = result.stderr.strip().splitlines()
            for line in err[-3:]:
                print(f"     {line[:120]}")
        return None

    # 从 stdout 找输出文件路径
    for line in reversed(result.stdout.strip().splitlines()):
        line = line.strip()
        if line and Path(line).exists():
            return Path(line)

    # 兜底：找 output_dir 中最新的文件
    try:
        return max((p for p in output_dir.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime)
    except Exception:
        return None


def capture_via_mediacrawler(url: str, platform: str, output_dir: Path) -> Path | None:
    """兜底方案：通过 MediaCrawler detail 模式抓取。"""
    if not MEDIACRAWLER_MAIN.is_file():
        print(f"  ⚠️  MediaCrawler 不可用")
        return None

    print(f"  🔄 回退 MediaCrawler detail 模式 ...")
    cmd = [
        str(MEDIACRAWLER_PYTHON), str(MEDIACRAWLER_MAIN),
        "--platform", {"xiaohongshu": "xhs", "douyin": "dy", "bilibili": "bili"}.get(platform, platform),
        "--type", "detail",
        "--specified_id", url,
        "--lt", "qrcode",
        "--headless", "false",
        "--save_data_option", "csv",
        "--get_comment", "no",
    ]

    try:
        result = subprocess.run(cmd, cwd=str(MEDIACRAWLER_DIR), capture_output=False, timeout=300)
    except subprocess.TimeoutExpired:
        print(f"  ❌ MediaCrawler 超时 (300s)")
        return None

    if result.returncode != 0:
        print(f"  ❌ MediaCrawler 失败 (exit={result.returncode})")
        return None

    # MediaCrawler CSV 输出路径：data/{platform}/csv/
    csv_dir = MEDIACRAWLER_DIR / "data" / {"xiaohongshu": "xhs", "douyin": "dy", "bilibili": "bili"}.get(platform, platform) / "csv"
    if csv_dir.is_dir():
        try:
            return max(csv_dir.glob("*.csv"), key=lambda p: p.stat().st_mtime)
        except Exception:
            pass
    return None


# ── 加工 ─────────────────────────────────────────────────


def enrich(note_path: Path) -> Path | None:
    """对采集产物运行 content-enrich。"""
    if not note_path.exists():
        return None

    # 跳过非 markdown
    if note_path.suffix.lower() != ".md":
        print(f"  ⏭️  非 markdown，跳过加工: {note_path.name}")
        return note_path

    # 已加工跳过
    content = note_path.read_text(encoding="utf-8")
    if "enriched: true" in content:
        print(f"  ⏭️  已加工，跳过: {note_path.name}")
        return note_path

    print(f"  🤖 content-enrich 加工中 ...")
    try:
        result = subprocess.run(
            [sys.executable, str(ENRICH_SCRIPT), str(note_path)],
            capture_output=True, text=True, timeout=180,
        )
        if result.returncode == 0:
            print(f"  ✅ 加工完成")
            return note_path
        else:
            print(f"  ⚠️  加工失败，保留原文件")
            return note_path
    except Exception as e:
        print(f"  ⚠️  加工异常: {e}，保留原文件")
        return note_path


# ── 推入 Vault ───────────────────────────────────────────


def push_to_vault(note_path: Path, platform: str) -> Path | None:
    """将笔记推入 vault Inbox。"""
    if not note_path.exists():
        return None

    # 不移动原文件，复制到 vault inbox
    dest = VAULT_INBOX / note_path.name
    VAULT_INBOX.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        ts = datetime.now().strftime("%H%M%S")
        dest = VAULT_INBOX / f"{note_path.stem}_{ts}{note_path.suffix}"

    shutil.copy2(note_path, dest)
    print(f"  📥 入 Inbox: {dest.relative_to(VAULT_DIR)}")
    return dest


# ── 主入口 ───────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="统一采集流水线")
    parser.add_argument("url", help="目标链接 (抖音/B站/小红书)")
    parser.add_argument("--output", "-o", default=str(DOWNLOADS), help="采集产物临时目录 (默认 ~/Downloads)")
    parser.add_argument("--no-enrich", action="store_true", help="跳过 AI 加工")
    parser.add_argument("--no-vault", action="store_true", help="不推入 vault")
    parser.add_argument("--fallback-mediacrawler", action="store_true", help="采集失败时回退 MediaCrawler")
    parser.add_argument("--keep-media", action="store_true", help="保留采集的视频/音频（默认入库后自动删除）")
    parser.add_argument("--redistill", action="store_true", help="入库后立即深度提炼（教程模式）")
    parser.add_argument("--skip-video-transcript", action="store_true",
                        help="小红书视频只保存元数据，不转录（默认会转录，保证笔记可学习）")
    parser.add_argument("--distill-mode", choices=["auto", "tutorial", "concept"], default="auto",
                        help="深度提炼模式（默认自动判断）")
    args = parser.parse_args()

    platform = detect_platform(args.url)
    print(f"🔍 平台: {platform}")
    print(f"🔗 链接: {args.url[:80]}...")

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ── Step 1: 采集 ──
    print(f"\n📡 Step 1: 采集 ...")
    # 只有用户显式要求时才跳过视频转录；旧实现默认 --no-video 会产出不可学习的空壳笔记。
    note_path = capture(args.url, platform, output_dir, args.skip_video_transcript)

    if not note_path and args.fallback_mediacrawler:
        note_path = capture_via_mediacrawler(args.url, platform, output_dir)

    if not note_path:
        print("\n❌ 采集失败。建议：手动复制内容 → --fallback-text 模式重试。")
        sys.exit(1)

    print(f"  📄 采集产物: {note_path}")

    # ── Step 2: 加工 ──
    if not args.no_enrich:
        print(f"\n🤖 Step 2: AI 加工 ...")
        note_path = enrich(note_path) or note_path

    # ── Step 3: 入 Vault ──
    vault_path = None
    if not args.no_vault:
        print(f"\n📥 Step 3: 推入 Vault ...")
        vault_path = push_to_vault(note_path, platform)
        if vault_path:
            print(f"  ✅ Vault: {vault_path}")

    # ── Step 4: 深度提炼（可选）──
    if args.redistill and vault_path and vault_path.suffix.lower() == ".md":
        print(f"\n🧠 Step 4: 深度提炼（{args.distill_mode} 模式）...")
        try:
            subprocess.run(
                [sys.executable, str(DEEP_DISTILL_SCRIPT), str(vault_path),
                 "--mode", args.distill_mode, "--force"],
                timeout=300,
            )
        except Exception as e:
            print(f"  ⚠️  深度提炼失败: {e}")

    # ── Step 5: 清理本次采集的媒体残留（默认开启）──
    if not args.keep_media:
        print(f"\n🧹 清理采集媒体残留 ...")
        cleanup_media.cleanup([str(output_dir)])

    print(f"\n{'='*50}")
    print(f"✅ 流水线完成")
    print(f"📄 文件: {note_path}")
    if not args.no_vault:
        print(f"📁 Vault: {VAULT_INBOX}/")

    sys.exit(0)


if __name__ == "__main__":
    main()
