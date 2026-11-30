#!/usr/bin/env python3
"""
视频摘要 / 口播脚本生成器。
输入 vault 中的笔记（转录稿或文章），输出可直接用于视频制作的脚本：
口播稿 + 字幕叠加文本 + 画面提示 + 时长估算。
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

PROMPT_TEMPLATE = """你是一位资深视频内容策划。请根据以下文章/笔记，生成一份视频脚本。

要求：
1. **开场钩子**（5秒内抓注意力，一句话）
2. **口播稿**：分3-5段，每段50-100字，口语化、短句，适合朗读
3. **字幕要点**：每段提取1句关键字幕（15字以内，适合叠加在画面）
4. **画面提示**：每段建议配什么画面/动画
5. **时长估算**：每段估算秒数

输出格式（严格按此结构，不要多余内容）：

## 🎯 开场钩子
（一句话，15字以内）

## 🎤 口播稿

### 第1段（约X秒）
**口播**：（正文）
**字幕**：（关键句，15字以内）
**画面**：（画面描述）

### 第2段（约X秒）
...

## ⏱ 总时长
约 X 秒

---

以下是原文：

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


def clean_markdown(text: str) -> str:
    """移除 markdown 格式标记，保留纯文本。"""
    # 去除图片
    text = re.sub(r"!\[.*?\]\(.*?\)", "", text)
    # 链接 → 只保留文字
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # 粗体/斜体
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    # 行内代码
    text = re.sub(r"`([^`]+)`", r"\1", text)
    # 引用标记
    text = re.sub(r"^>\s?", "", text, flags=re.MULTILINE)
    return text.strip()


def generate_script(meta: dict, body: str) -> str:
    """调用 DeepSeek 生成视频脚本。"""
    title = meta.get("title", "未标题")
    summary = meta.get("summary", "")
    domain = meta.get("domain", "")

    # 构造输入：优先标题+摘要，正文截断到 3000 字
    content = f"标题：{title}\n"
    if summary:
        content += f"摘要：{summary}\n"
    if domain:
        content += f"领域：{domain}\n"
    content += f"\n正文：\n{clean_markdown(body)[:3000]}"

    prompt = PROMPT_TEMPLATE.format(content=content)

    if not DEEPSEEK_API_KEY:
        return f"""## ⚠️ 未配置 DEEPSEEK_API_KEY

请设置环境变量后重试：
```bash
export DEEPSEEK_API_KEY="your-key"
```

## 📋 原文信息

**标题**: {title}
**摘要**: {summary or '无'}
**正文字数**: {len(body)} 字
**前300字预览**:
{clean_markdown(body)[:300]}...
"""

    data = json.dumps({
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 2000,
        "temperature": 0.7,
    }).encode()

    try:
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
            script = result["choices"][0]["message"]["content"]
            return script
    except Exception as e:
        return f"## ❌ 生成失败\n\n错误: {e}\n\n请检查 DEEPSEEK_API_KEY 和网络连接。"


def main():
    parser = argparse.ArgumentParser(description="视频口播脚本生成器")
    parser.add_argument("input", help="输入 markdown 笔记路径")
    parser.add_argument("--output", "-o", help="输出路径 (默认 ~/Downloads/<标题>_视频脚本.md)")
    parser.add_argument("--max-chars", type=int, default=3000, help="正文最大输入长度 (默认3000)")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"❌ 文件不存在: {input_path}")
        sys.exit(1)

    text = input_path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)

    print(f"🎬 生成视频脚本: {meta.get('title', '未标题')}")
    print(f"📝 正文字数: {len(body)} 字")

    script = generate_script(meta, body[: args.max_chars])

    # 组装输出
    date_str = datetime.now().strftime("%Y-%m-%d")
    output = f"""---
title: {meta.get('title', '未标题')} — 视频脚本
type: video-script
source_note: {input_path.name}
platform: {meta.get('platform', 'unknown')}
tags: [视频脚本, 口播稿]
created: {date_str}
generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}
---

# 🎬 {meta.get('title', '未标题')}

> 视频口播脚本 · 自动生成

{script}

---

## 📋 制作清单

- [ ] 录制口播音频
- [ ] 准备画面素材
- [ ] 添加字幕叠加
- [ ] 剪辑合成
- [ ] 导出发布

*脚本生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}*
"""

    if args.output:
        output_path = Path(args.output)
    else:
        safe_title = re.sub(r"[^\w\s-]", "", meta.get("title", "output"))
        safe_title = re.sub(r"[-\s]+", "-", safe_title).strip("-")[:40]
        output_path = Path.home() / "Downloads" / f"{safe_title}_视频脚本.md"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(output, encoding="utf-8")

    print(f"✅ 脚本已保存: {output_path}")
    print(output_path)


if __name__ == "__main__":
    main()
