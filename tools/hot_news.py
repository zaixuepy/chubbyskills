#!/usr/bin/env python3
"""
热榜采集层 —— 封装 orz.ai 免费热榜 REST API（MIT 许可）。

设计目标：
- 单一入口 fetch_hot(platforms, top_n)，逐平台单独请求。
- 任一平台失败（超时/非 200/解析错）降级跳过，不抛异常、不阻塞其它平台。
- 零 pip 依赖，仅标准库 urllib（沿用仓库既有写法）。

用法：
    from hot_news import fetch_hot, format_hot_block
    data = fetch_hot(["weibo", "zhihu"], top_n=5)
    md = format_hot_block(data)

    # 命令行自测：
    python hot_news.py weibo zhihu

可用平台：
    weibo 知乎zhihu bilibili douyin baidu 36kr juejin github hackernews
"""

import json
import sys
import urllib.request

API_URL = "https://orz.ai/api/v1/dailynews/?platform={platform}"
TIMEOUT = 10  # 秒

# 平台代码 → 中文显示名
PLATFORM_NAMES = {
    "weibo": "微博",
    "zhihu": "知乎",
    "bilibili": "B站",
    "douyin": "抖音",
    "baidu": "百度",
    "36kr": "36氪",
    "juejin": "掘金",
    "github": "GitHub Trending",
    "hackernews": "Hacker News",
}


def _fetch_one(platform: str, top_n: int) -> list[dict]:
    """请求单个平台，返回前 top_n 条 [{title, url}, ...]。失败抛异常。"""
    url = API_URL.format(platform=platform)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        if resp.status != 200:
            raise ValueError(f"HTTP {resp.status}")
        payload = json.loads(resp.read())
    if str(payload.get("status")) != "200":
        raise ValueError(f"API status {payload.get('status')}")
    items = payload.get("data") or []
    result = []
    for it in items[:top_n]:
        title = (it.get("title") or "").strip()
        if not title:
            continue
        result.append({"title": title, "url": (it.get("url") or "").strip()})
    return result


def fetch_hot(platforms: list[str], top_n: int = 5) -> dict[str, list[dict]]:
    """逐平台采集热榜。任一平台失败降级跳过，返回 {platform: [{title, url}, ...]}。"""
    out: dict[str, list[dict]] = {}
    for platform in platforms:
        try:
            items = _fetch_one(platform, top_n)
            if items:
                out[platform] = items
        except Exception as e:
            print(f"  ⚠️  热榜 {platform} 获取失败，已跳过: {type(e).__name__} {e}",
                  file=sys.stderr)
            continue
    return out


def format_hot_block(data: dict, top_n: int = 5) -> str:
    """把 fetch_hot 结果渲染为分平台 Markdown 列表（标题带链接）。"""
    if not data:
        return "（热点获取失败，已跳过）"
    lines: list[str] = []
    for platform, items in data.items():
        name = PLATFORM_NAMES.get(platform, platform)
        lines.append(f"**{name}**")
        for it in items[:top_n]:
            title = it.get("title", "").strip()
            url = it.get("url", "").strip()
            if url:
                lines.append(f"- [{title}]({url})")
            else:
                lines.append(f"- {title}")
        lines.append("")  # 平台间空行
    return "\n".join(lines).rstrip()


def _main() -> None:
    platforms = sys.argv[1:] or ["weibo"]
    data = fetch_hot(platforms, top_n=5)
    print(format_hot_block(data))


if __name__ == "__main__":
    _main()
