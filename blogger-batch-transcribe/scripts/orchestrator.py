#!/usr/bin/env python3
"""博主主页批量采集+转写编排脚本。

工作流程:
  1. 识别平台 (xhs/dy/bili)
  2. 运行 MediaCrawler 采集博主内容列表到 CSV
  3. 解析 CSV 获取笔记/视频 URL
  4. 并行调用各平台转写脚本进行转录
  5. 汇总输出结果

支持的平台:
  - 小红书 (xiaohongshu.com / xhslink.com)
  - 抖音 (douyin.com)
  - B站 (bilibili.com / b23.tv)
"""

import argparse
import csv
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Optional

# ── 路径常量 ─────────────────────────────────────────────

MEDIACRAWLER_DIR = Path(
    "/Users/zhangyuxiang/.claude/projects/MediaCrawler"
)
MEDIACRAWLER_PYTHON = MEDIACRAWLER_DIR / "venv/bin/python"
MEDIACRAWLER_MAIN = MEDIACRAWLER_DIR / "main.py"

CHUBBYSKILLS_DIR = Path("/Users/zhangyuxiang/.claude/projects/chubbyskills")

TRANSCRIBE_SCRIPTS = {
    "xhs": CHUBBYSKILLS_DIR / "xiaohongshu-ingest/scripts/fetch_note.py",
    "dy": CHUBBYSKILLS_DIR / "douyin-transcribe/scripts/transcribe.py",
    "bili": CHUBBYSKILLS_DIR / "bilibili-transcribe/scripts/transcribe.py",
}

PLATFORM_NAMES = {
    "xhs": "xiaohongshu",
    "dy": "douyin",
    "bili": "bilibili",
}

# ── 平台检测 ─────────────────────────────────────────────


def detect_platform(url: str) -> str:
    """从 URL 识别平台，返回 'xhs' | 'dy' | 'bili'。"""
    if re.search(r"xiaohongshu\.com|xhslink\.com", url):
        return "xhs"
    if re.search(r"douyin\.com", url):
        return "dy"
    if re.search(r"bilibili\.com|b23\.tv|BV[a-zA-Z0-9]+", url):
        return "bili"
    raise ValueError(
        f"无法识别平台: {url}\n"
        f"支持的平台: 小红书(xiaohongshu.com)、抖音(douyin.com)、B站(bilibili.com)"
    )


# ── MediaCrawler 采集 ────────────────────────────────────


def _find_latest_creator_csv(platform: str) -> Optional[Path]:
    """在 data/{platform}/csv/ 目录中找到最新的 creator_contents_*.csv 文件。"""
    csv_dir = MEDIACRAWLER_DIR / "data" / platform / "csv"
    if not csv_dir.is_dir():
        print(f"  CSV 目录不存在: {csv_dir}")
        return None

    # 优先匹配 creator_contents_YYYY-MM-DD.csv
    contents_files = sorted(
        csv_dir.glob("creator_contents_*.csv"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if contents_files:
        return contents_files[0]

    # 兜底：找 csv 目录下任意最新的 csv
    all_csv = sorted(
        csv_dir.glob("*.csv"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if all_csv:
        print(f"  未找到 creator_contents_*.csv，使用兜底文件: {all_csv[0].name}")
        return all_csv[0]

    return None


def run_mediacrawler(platform: str, url: str, max_notes: int) -> Path:
    """运行 MediaCrawler 采集博主内容，返回 CSV 文件路径。"""
    cmd = [
        str(MEDIACRAWLER_PYTHON),
        str(MEDIACRAWLER_MAIN),
        "--platform", platform,
        "--type", "creator",
        "--creator_id", url,
        "--lt", "qrcode",
        "--headless", "false",
        "--crawler_max_notes_count", str(max_notes),
        "--save_data_option", "csv",
        "--get_comment", "no",
    ]

    print(f"  工作目录: {MEDIACRAWLER_DIR}")
    print(f"  命令: {' '.join(cmd)}")

    result = subprocess.run(
        cmd,
        cwd=str(MEDIACRAWLER_DIR),
        capture_output=False,
        timeout=600,
    )

    if result.returncode != 0:
        print(f"  MediaCrawler 返回非零退出码: {result.returncode}")

    csv_path = _find_latest_creator_csv(platform)
    if csv_path is None:
        print("  未找到 MediaCrawler 生成的 CSV 文件")
        print("  可能原因: 登录态失效需扫码、博主无公开内容、或网络问题")
        sys.exit(1)

    return csv_path


# ── CSV 解析 ─────────────────────────────────────────────

_URL_METADATA = {
    "xhs": {
        "url_col": "note_url",
        "id_col": "note_id",
        "url_template": "https://www.xiaohongshu.com/explore/{id}",
    },
    "dy": {
        "url_col": "aweme_url",
        "id_col": "aweme_id",
        "url_template": "https://www.douyin.com/video/{id}",
    },
    "bili": {
        "url_col": "video_url",
        "id_col": "video_id",
        "url_template": "https://www.bilibili.com/video/{id}",
    },
}


def parse_csv(csv_path: Path, platform: str) -> list[dict]:
    """解析 MediaCrawler 导出的 CSV，提取 URL 和标题。"""
    meta = _URL_METADATA[platform]
    url_col = meta["url_col"]
    id_col = meta["id_col"]
    url_template = meta["url_template"]

    items = []
    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        if url_col not in reader.fieldnames and id_col not in reader.fieldnames:
            available = ", ".join(reader.fieldnames or [])
            print(f"  CSV 缺少必要列 ({url_col} 或 {id_col})，可用列: {available}")

        for row in reader:
            url = row.get(url_col, "").strip()
            item_id = row.get(id_col, "").strip()

            if not url and item_id:
                url = url_template.format(id=item_id)

            if not url:
                continue

            title = (
                row.get("title", "")
                or row.get("desc", "")
                or row.get("note_title", "")
                or ""
            ).strip()

            items.append({"url": url, "title": title})

    return items


# ── 转录 ─────────────────────────────────────────────────


def transcribe_item(
    item: dict, platform: str, output_dir: Path
) -> Optional[Path]:
    """对单条内容调用对应平台的转写脚本。"""
    script_path = TRANSCRIBE_SCRIPTS[platform]
    if not script_path.is_file():
        print(f"  转写脚本不存在: {script_path}")
        return None

    cmd = [
        sys.executable,
        str(script_path),
        item["url"],
        str(output_dir),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        print(f"  转录超时 (300s): {item['title'][:40]}")
        return None
    except Exception as e:
        print(f"  转录异常: {e}")
        return None

    if result.returncode != 0:
        return None

    # 尝试从 stdout 最后一行提取输出文件路径
    stdout_lines = result.stdout.strip().splitlines()
    for line in reversed(stdout_lines):
        line = line.strip()
        if line and not line.startswith("[") and Path(line).exists():
            return Path(line)

    # 如果无法从 stdout 提取，检查 output_dir 中最新的文件
    try:
        latest = max(
            (p for p in output_dir.iterdir() if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            default=None,
        )
        if latest:
            return latest
    except Exception:
        pass

    return None


# ── 主入口 ───────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description="博主主页批量采集+转写 — 自动采集博主内容列表并逐条转录"
    )
    parser.add_argument(
        "url",
        help="博主主页 URL (支持小红书/抖音/B站)",
    )
    parser.add_argument(
        "--count", "-n",
        type=int,
        default=5,
        help="采集数量 (默认 5)",
    )
    parser.add_argument(
        "--output", "-o",
        default=str(Path.home() / "Downloads"),
        help="输出根目录 (默认 ~/Downloads)",
    )
    args = parser.parse_args()

    # ── 1. 识别平台 ──
    platform = detect_platform(args.url)
    print(f"✅ 识别平台: {PLATFORM_NAMES[platform]} ({platform})")

    # ── 2. 运行 MediaCrawler 采集 ──
    print(f"\n📡 启动 MediaCrawler 采集博主内容 (最多 {args.count} 条)...")
    csv_path = run_mediacrawler(platform, args.url, args.count)
    print(f"📊 CSV 数据: {csv_path}")

    # ── 3. 解析 CSV ──
    items = parse_csv(csv_path, platform)
    items = items[: args.count]
    print(f"📋 共获取 {len(items)} 条内容")
    if not items:
        print("❌ 未从 CSV 中解析到任何内容 URL")
        sys.exit(1)

    # ── 4. 创建输出目录 ──
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output) / f"{PLATFORM_NAMES[platform]}_blogger_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)

    # ── 5. 并行转录 ──
    print(f"\n🔄 开始转录 (并行, max_workers=2)...")
    print(f"📁 输出目录: {output_dir}\n")

    results: list[tuple[dict, Optional[Path]]] = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = {
            executor.submit(transcribe_item, item, platform, output_dir): item
            for item in items
        }
        for i, future in enumerate(as_completed(futures), 1):
            item = futures[future]
            try:
                result = future.result()
                results.append((item, result))
                status = "✅" if result else "❌"
                print(f"  [{i}/{len(items)}] {status} {item['title'][:40]}")
            except Exception as e:
                results.append((item, None))
                print(f"  [{i}/{len(items)}] ❌ {item['title'][:40]} — {e}")

    # ── 6. 汇总 ──
    success = [r for r in results if r[1] is not None]
    failed = [r for r in results if r[1] is None]
    print(f"\n{'=' * 50}")
    print(f"✅ 成功: {len(success)} 条")
    print(f"❌ 失败: {len(failed)} 条")
    print(f"📁 输出目录: {output_dir}")
    if failed:
        print(f"\n失败列表:")
        for item, _ in failed:
            print(f"  - {item['title'][:60]}: {item['url']}")

    sys.exit(0 if not failed or success else 1)


if __name__ == "__main__":
    main()
