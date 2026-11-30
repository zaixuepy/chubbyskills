#!/usr/bin/env python3
"""
采集媒体残留清理 —— 安全删除 ~/Downloads 里由采集流水线产生的视频/音频临时文件。

背景：pipeline 把视频/音频下载到 ~/Downloads 转录成 .md 后并不删除，长期累积
高度占用磁盘。本脚本只删「采集命名 + 媒体扩展名」双重匹配的文件，绝不动 .md、
不递归到子目录、**不触碰废纸篓**，最大限度避免误删用户自己的文件。

删除条件（两者同时满足才删）：
  1) 扩展名 ∈ 媒体白名单（.mp4/.m4a/.mp3/.wav/.webm/.flv/.aac）
  2) 文件名匹配采集命名模式（xhs_ / dy_ / douyin_ / bili_ / bilibili_ / *_transcribe.*）

用法：
    python cleanup_media.py --dry-run          # 预览将删除的文件，不实际删
    python cleanup_media.py                     # 清理 ~/Downloads
    python cleanup_media.py /path/a /path/b     # 清理指定目录（仅顶层）
"""

import argparse
import os
import re
import sys
import time
from pathlib import Path

DOWNLOADS = Path.home() / "Downloads"
CHUBBYSKILLS_DIR = Path(__file__).resolve().parent.parent
VAULT_DIR = Path(os.environ.get("VAULT_DIR", Path.home() / ".claude/projects/knowledge-vault"))
LOGS_DIR = CHUBBYSKILLS_DIR / "logs"
DIGEST_DIR = VAULT_DIR / "00_Inbox" / "日报"

# 采集脚本产出的媒体命名特征（与 douyin/xiaohongshu/bilibili transcribe 脚本一致）
NAME_PATTERNS = [
    re.compile(r"^xhs_"),
    re.compile(r"^dy_"),
    re.compile(r"^douyin_"),
    re.compile(r"^bili_"),
    re.compile(r"^bilibili_"),
    re.compile(r"_transcribe\.", re.IGNORECASE),
]

MEDIA_EXTS = {".mp4", ".m4a", ".mp3", ".wav", ".webm", ".flv", ".aac"}


def is_capture_media(p: Path) -> bool:
    """判断一个文件是否为采集残留媒体（命名 + 扩展名双重匹配）。"""
    if not p.is_file():
        return False
    if p.suffix.lower() not in MEDIA_EXTS:
        return False
    return any(pat.search(p.name) for pat in NAME_PATTERNS)


def find_residue(dirs) -> list[Path]:
    """扫描给定目录的**顶层**，返回所有采集残留媒体文件。"""
    found = []
    for d in dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for p in d.iterdir():  # 仅顶层，不递归
            if is_capture_media(p):
                found.append(p)
    return found


def _human(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def cleanup(dirs, dry_run: bool = False) -> tuple[int, int]:
    """清理采集残留媒体。返回 (删除数, 释放字节数)。dry_run 时只打印不删。"""
    residue = find_residue(dirs)
    if not residue:
        print("  ✅ 无采集媒体残留")
        return 0, 0

    freed = 0
    deleted = 0
    for p in residue:
        try:
            size = p.stat().st_size
        except OSError:
            size = 0
        if dry_run:
            print(f"  🔍 [dry-run] 将删除: {p}  ({_human(size)})")
            freed += size
            continue
        try:
            p.unlink()
            print(f"  🗑️  已删除: {p.name}  ({_human(size)})")
            freed += size
            deleted += 1
        except OSError as e:
            print(f"  ⚠️  删除失败 {p.name}: {e}")

    tag = "将释放" if dry_run else "已释放"
    print(f"  📊 {tag} {_human(freed)}（{len(residue) if dry_run else deleted} 个文件）")
    return (len(residue) if dry_run else deleted), freed


def _delete_old(files, retain_days: int, label: str, dry_run: bool) -> tuple[int, int]:
    """删除 mtime 早于 retain_days 的文件。返回 (删除数, 释放字节)。"""
    cutoff = time.time() - retain_days * 86400
    freed = deleted = 0
    for p in files:
        try:
            st = p.stat()
        except OSError:
            continue
        if st.st_mtime >= cutoff:
            continue
        if dry_run:
            print(f"  🔍 [dry-run] 将删除{label}: {p.name}  ({_human(st.st_size)})")
            freed += st.st_size
            deleted += 1
            continue
        try:
            p.unlink()
            print(f"  🗑️  已删除{label}: {p.name}  ({_human(st.st_size)})")
            freed += st.st_size
            deleted += 1
        except OSError as e:
            print(f"  ⚠️  删除失败 {p.name}: {e}")
    return deleted, freed


def housekeeping(log_days: int = 14, digest_days: int = 90, dry_run: bool = False) -> None:
    """存储治理：清理旧 cron 日志与旧资讯日报（时效性内容）。
    蒸馏日报（今日蒸馏_*）与知识笔记永久保留，不在清理范围。"""
    print(f"🧹 存储治理：日志保留 {log_days} 天 / 资讯日报保留 {digest_days} 天")
    if LOGS_DIR.is_dir():
        n, f = _delete_old(list(LOGS_DIR.glob("*.log")), log_days, "日志", dry_run)
        print(f"  📊 日志：{'将清理' if dry_run else '已清理'} {n} 个（{_human(f)}）")
    if DIGEST_DIR.is_dir():
        # 清理时效性日报；保留「今日蒸馏_*」等知识沉淀。
        digest_files = list(DIGEST_DIR.glob("资讯日报_*.md"))
        digest_files += list(DIGEST_DIR.glob("GitHub技术雷达_*.md"))
        n, f = _delete_old(digest_files, digest_days, "旧资讯日报", dry_run)
        print(f"  📊 资讯日报：{'将清理' if dry_run else '已清理'} {n} 个（{_human(f)}）")


def main():
    parser = argparse.ArgumentParser(description="清理采集媒体残留 + 存储治理（安全、不碰废纸篓）")
    parser.add_argument("dirs", nargs="*", default=[str(DOWNLOADS)],
                        help="要清理的目录（仅顶层），默认 ~/Downloads")
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不实际删除")
    parser.add_argument("--housekeeping", action="store_true",
                        help="清理旧日志与旧资讯日报（时效内容），不动知识笔记")
    parser.add_argument("--log-days", type=int, default=14, help="日志保留天数（默认14）")
    parser.add_argument("--digest-days", type=int, default=90, help="资讯日报保留天数（默认90）")
    args = parser.parse_args()

    if args.housekeeping:
        housekeeping(args.log_days, args.digest_days, dry_run=args.dry_run)
        return

    dirs = args.dirs or [str(DOWNLOADS)]
    print(f"🧹 清理采集媒体残留：{', '.join(dirs)}")
    cleanup(dirs, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
