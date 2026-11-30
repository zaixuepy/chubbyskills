#!/usr/bin/env python3
from __future__ import annotations
"""GitHub 技术雷达日报。

只关注可学习、可动手的 AI/开发技术趋势，不抓娱乐或泛社会热榜。
数据来自 GitHub Search API；报告包含趋势信号、适合谁、入门路径和今日实验。
"""

import argparse
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import llm_client  # noqa: E402

VAULT_DIR = Path(os.environ.get("VAULT_DIR", Path.home() / ".claude/projects/knowledge-vault"))
GITHUB_API = "https://api.github.com/search/repositories"
USER_AGENT = "knowledge-vault-github-tech-radar/2.0"
TECH_TERMS = (
    "ai", "llm", "agent", "model", "ocr", "inference", "developer", "codebase",
    "programming", "database", "compiler", "language", "security", "red team", "cli",
    "rust", "circuit", "decoding", "documentation",
)

# “新项目爆发”用 created，“成熟项目近期活跃”用 pushed。每组只取少量，最后统一去重。
QUERIES = [
    ("本月新秀", "created:>={since_30} stars:>100", 8),
    ("AI Agent", "pushed:>={since_7} stars:>500 topic:ai-agent", 5),
    ("LLM 工程", "pushed:>={since_7} stars:>500 topic:llm", 5),
    ("开发者工具", "created:>={since_60} stars:>100 topic:developer-tools", 5),
]


def _request_json(url: str) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_projects(now: datetime | None = None) -> list[dict]:
    """抓取并去重 GitHub 项目，保留可验证的原始指标。"""
    now = now or datetime.now(timezone.utc)
    values = {
        "since_7": (now - timedelta(days=7)).date().isoformat(),
        "since_30": (now - timedelta(days=30)).date().isoformat(),
        "since_60": (now - timedelta(days=60)).date().isoformat(),
    }
    seen: set[str] = set()
    projects: list[dict] = []
    for bucket, query_template, count in QUERIES:
        query = query_template.format(**values)
        url = GITHUB_API + "?" + urllib.parse.urlencode({
            "q": query, "sort": "stars", "order": "desc", "per_page": count,
        })
        try:
            payload = _request_json(url)
        except Exception as exc:
            print(f"  ⚠️ GitHub 查询失败 [{bucket}]: {type(exc).__name__} {exc}", file=sys.stderr)
            continue
        for item in payload.get("items", []):
            name = item.get("full_name", "")
            if not name or name in seen:
                continue
            description = html.unescape(item.get("description") or "").strip()
            topics_raw = item.get("topics") or []
            searchable = f"{name} {description} {' '.join(topics_raw)}".lower()
            # 无描述、Fork 异常倒挂或与工程技术无关的仓库不进入学习日报。
            stars = int(item.get("stargazers_count") or 0)
            forks = int(item.get("forks_count") or 0)
            if not description or forks > stars or not any(term in searchable for term in TECH_TERMS):
                continue
            seen.add(name)
            projects.append({
                "bucket": bucket,
                "name": name,
                "url": item.get("html_url", ""),
                "description": description,
                "language": item.get("language") or "未标注",
                "stars": stars,
                "forks": forks,
                "created": (item.get("created_at") or "")[:10],
                "updated": (item.get("pushed_at") or "")[:10],
                "topics": topics_raw,
            })
    return projects


def _clean_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", html.unescape(value or ""))
    return re.sub(r"\s+", " ", value).strip()


def _fallback_analysis(project: dict) -> dict:
    """LLM 不可用时仍生成可读、但不臆测的学习提示。"""
    lang = project["language"]
    topics = "、".join(project["topics"][:4]) or project["description"]
    return {
        "why": f"{project['created']} 创建后已获 {project['stars']:,} Star；仓库自述方向为：{project['description']}",
        "for_whom": f"适合需要评估 {topics} 的 {lang} 开发者或技术产品经理。",
        "start": "先读 README 的 Overview、Quick Start、Architecture 与 Limitations；命令只采用仓库原文。",
        "experiment": "按 README 的官方最小示例验证一个核心能力，并记录环境、输入、输出、延迟和失败条件。",
    }


def analyze_projects(projects: list[dict]) -> dict[str, dict]:
    """批量生成学习导向解读；只允许基于元数据，不得编造命令或功能。"""
    fallback = {p["name"]: _fallback_analysis(p) for p in projects}
    if not projects or not (os.environ.get("KIMI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")):
        return fallback
    compact = [{k: p[k] for k in ("name", "description", "language", "stars", "created", "updated", "topics")}
               for p in projects[:15]]
    system = """你是面向有技术基础读者的 GitHub 技术雷达编辑。不要写娱乐新闻，不要把读者当技术小白。
仅依据给定仓库元数据判断，不得编造安装命令、性能数字或仓库不存在的能力。
为每个项目输出 JSON：why（为什么近期值得关注，1句）、for_whom（适合谁，1句）、start（如何入门，1句）、experiment（30-90分钟可完成的验证任务，1句）。
输出格式必须是以仓库全名为 key 的 JSON 对象。"""
    try:
        raw = llm_client.chat(system, json.dumps(compact, ensure_ascii=False), temperature=0.2,
                              max_tokens=3000, timeout=120,
                              response_format={"type": "json_object"})
        parsed = json.loads(raw)
        for name, value in parsed.items():
            if name in fallback and isinstance(value, dict):
                fallback[name].update({k: _clean_text(str(value[k])) for k in fallback[name] if value.get(k)})
    except Exception as exc:
        print(f"  ⚠️ 批量解读解析失败，改用逐项目可靠格式: {type(exc).__name__} {exc}", file=sys.stderr)
        # JSON 模式偶尔会因项目描述内引号产生无效 JSON。逐项目用固定前缀重试，
        # 即使某一个失败也不会影响整份日报。
        one_system = """你是技术雷达编辑，读者有技术基础。仅基于给定 GitHub 元数据回答，不编造命令或能力。
严格输出四行，每行一个字段：
WHY: 为什么近期值得关注
WHO: 适合谁
START: 应先读什么、理解什么
TRY: 30-90分钟可验证的具体任务"""
        for project in projects:
            try:
                raw_one = llm_client.chat(one_system, json.dumps(project, ensure_ascii=False),
                                          temperature=0.2, max_tokens=400, timeout=60)
                values = {}
                for line in raw_one.splitlines():
                    match = re.match(r"^(WHY|WHO|START|TRY)\s*[:：]\s*(.+)$", line.strip(), re.I)
                    if match:
                        values[match.group(1).upper()] = _clean_text(match.group(2))
                if len(values) == 4:
                    fallback[project["name"]] = {
                        "why": values["WHY"], "for_whom": values["WHO"],
                        "start": values["START"], "experiment": values["TRY"],
                    }
            except Exception as one_exc:
                print(f"  ⚠️ {project['name']} 解读失败，保留确定性提示: {one_exc}", file=sys.stderr)
    return fallback


def generate_report(projects: list[dict], analysis: dict[str, dict], date_str: str, max_items: int) -> str:
    selected = projects[:max_items]
    lines = [
        "---", f"title: GitHub 技术雷达 {date_str}", "type: tech_digest",
        "platform: github", "tags: [日报, GitHub, AI工程, 开发者工具]",
        f"created: {date_str}", "source: github-search-api", "---", "",
        f"# GitHub 技术雷达 · {date_str}", "",
        "> 面向有技术基础的读者：只看 AI 工程、开发者工具与可验证的新项目。", "",
        "## 先看结论", "",
    ]
    if selected:
        top = selected[0]
        lines += [
            f"- **今日优先研究**：[{top['name']}]({top['url']}) — {analysis[top['name']]['why']}",
            f"- **筛选口径**：近 30–60 天新项目的 Star 增长 + 成熟项目近 7 天活跃度；共展示 {len(selected)} 个。",
            "- **阅读方式**：先判断是否与你的工作相关，再做最小实验，不追逐所有热点。", "",
        ]
    else:
        lines += ["- GitHub 数据暂时不可用；本次不使用娱乐热榜填充。", ""]

    buckets: dict[str, list[dict]] = {}
    for project in selected:
        buckets.setdefault(project["bucket"], []).append(project)
    for bucket, items in buckets.items():
        lines += [f"## {bucket}", ""]
        for i, p in enumerate(items, 1):
            a = analysis[p["name"]]
            topics = " · ".join(p["topics"][:5]) or "暂无 topics"
            lines += [
                f"### {i}. [{p['name']}]({p['url']})", "",
                f"> {_clean_text(p['description'])}", "",
                f"- **信号**：⭐ {p['stars']:,} · Fork {p['forks']:,} · {p['language']} · 创建 {p['created']} · 最近推送 {p['updated']}",
                f"- **方向**：{topics}",
                f"- **为什么值得看**：{a['why']}",
                f"- **适合谁**：{a['for_whom']}",
                f"- **入门路径**：{a['start']}",
                f"- **今日动手**：{a['experiment']}", "",
            ]
    lines += [
        "## 今日学习动作", "",
        "- [ ] 从“今日优先研究”进入 README，写下它解决的问题、核心抽象和边界。",
        "- [ ] 跑通一个最小示例；若 README 无法在 30 分钟内跑通，记录阻塞点而非继续堆时间。",
        "- [ ] 用一句话判断：它是短期热点、可复用基础设施，还是与你无关。", "",
        "---", f"*生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} · 数据源：GitHub Search API*", "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 GitHub 技术雷达日报")
    parser.add_argument("--date", help="YYYY-MM-DD，默认今天")
    parser.add_argument("--output", "-o", help="输出目录")
    parser.add_argument("--max-items", type=int, default=10)
    parser.add_argument("--ai-analysis", action="store_true",
                        help="允许 LLM 解读元数据（默认关闭，避免补写 README 未提供的命令）")
    args = parser.parse_args()
    date_str = args.date or datetime.now().strftime("%Y-%m-%d")
    output_dir = Path(args.output) if args.output else VAULT_DIR / "00_Inbox" / "日报"
    output_dir.mkdir(parents=True, exist_ok=True)
    print("📡 抓取 GitHub 最新技术趋势...")
    projects = fetch_projects()[:max(1, args.max_items)]
    analysis = (analyze_projects(projects) if args.ai_analysis
                else {p["name"]: _fallback_analysis(p) for p in projects})
    report = generate_report(projects, analysis, date_str, max(1, args.max_items))
    filepath = output_dir / f"GitHub技术雷达_{date_str}.md"
    filepath.write_text(report, encoding="utf-8")
    print(f"✅ 技术雷达已保存: {filepath}（{min(len(projects), args.max_items)} 个项目）")
    print(filepath)


if __name__ == "__main__":
    main()
