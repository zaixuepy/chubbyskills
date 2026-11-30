#!/usr/bin/env python3
from __future__ import annotations
"""
深度知识蒸馏 —— 把原始转录稿/笔记提炼为高信息密度、分层结构化的知识笔记。

与 content-enrich（浅层摘要+标签）互补：
  content-enrich → 快速判断"值不值得读"
  deep-distill   → 深度学习"这篇文章到底讲了什么"

用法：
    # 密钥优先 Kimi，回退 DeepSeek（二者至少配一个）
    export KIMI_API_KEY=***   # 或 export DEEPSEEK_API_KEY=***
    python deep_distill.py 某篇笔记.md                # 就地深度提炼
    python deep_distill.py 某篇.md -o ./out           # 输出到目录
    python deep_distill.py 某篇.md --no-frontmatter   # 不注入 frontmatter
    python deep_distill.py 某篇.md --max-chars 8000   # 限制输入长度

产出结构（写在原文 ## 深度提炼 区块下）：
  核心洞见 → 为什么重要 → 心智模型 → 分层深读 → 关键术语 → 行动清单 → 概念关联
"""

import argparse
import html
import os
import re
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm_client  # noqa: E402  统一 LLM 层（Kimi 优先 → DeepSeek 回退）

# ── 深度提炼系统提示词 ─────────────────────────────────────

SYSTEM_PROMPT = """你是知识蒸馏专家。你的任务是把一篇原始内容（转录稿、文章、笔记）提炼为**高信息密度、分层结构化**的知识笔记。

## 核心原则
- **不是平铺罗列**：必须有层级，最重要的信息最突出
- **不是摘要**：必须保留关键机制、原理、关系，不能只给结论
- **适合复习**：一个懂基础概念的人读完你的笔记后，能向别人讲清楚这个主题
- **信息密度优先**：每句话都承载信息，删除废话和过渡语
- **读者不是技术小白**：不要解释常识，不要写泛泛的“了解概念”；给出架构、机制、权衡、边界与可验证实践
- **忠于来源**：转录不清或来源没有提供的信息必须标注“不确定/原文未说明”，禁止补写不存在的链接、命令或数据

## 输出格式（严格按此结构，用 Markdown）

### 💡 核心洞见
> 用**一句话**说清这篇文章最核心的认知。加粗关键词。不超过 40 字。

### ❓ 为什么重要
2-3 句话说明这个知识的实际价值：它能解决什么问题？对谁有用？在什么场景下用？

### 🧠 心智模型
用最简洁的方式（一句话 + 一个类比或一个简单图示）给出理解这个主题的核心框架。
格式示例："X 的本质是 Y，就像 Z 一样。"

### 📖 分层深读

#### 🔴 必须理解（核心概念与关系）
逐条讲解最核心的概念，每个概念必须包含：
- **定义**（一句话说清是什么）
- **解决什么问题**（为什么需要它）
- **与其他概念的关系**（它依赖谁、谁依赖它）
- 用 **加粗** 标记关键术语，用 > 引用块标记特别重要的句子

#### 🟡 应该知道（机制与原理）
- 核心的工作机制或流程（如有）
- 关键的设计决策和权衡
- 常见的误区或注意事项

#### 🟢 可以了解（延伸与细节）
- 补充性的细节、历史背景
- 进阶方向、变体

### 📋 关键术语速查
| 术语 | 一句话定义 | 区别于 |
|------|-----------|--------|
| AAA | 一句话 | 不同于 BBB，AAA 更侧重... |

### 🧪 可信度与验证
- 区分**来源事实、来源观点、你的推断**。尤其是职业建议、市场判断和性能结论，不得把个人观点写成行业事实。
- 列出原文缺少的关键证据，以及读者应如何验证。
- 如原文存在绝对化表达，明确指出反例或适用边界。

### 🧭 决策应用
- 给出“什么条件下采纳 / 什么条件下不采纳”的判断规则。
- 至少提出一个与来源结论不同但合理的备选解释。

### ✅ 行动清单
- [ ] 可以立刻做的事 1
- [ ] 可以立刻做的事 2
- [ ] 深入学习的下一步

### 🔗 概念关联
- **前置知识**：读这篇之前最好已经理解 X、Y
- **延伸阅读方向**：Z、W

## 格式规范
- 用 **加粗** 标记所有关键概念首次出现
- 用 > 引用块标记核心结论或重要断言
- 层级清晰：二级标题 ## 下用三级 ### ，以此类推
- 每个要点的解释不超过 3 行
- 禁止输出"本篇文章介绍了""作者认为"等元描述
- 直接输出知识内容，不要问候语或结尾语
- 中文输出，技术术语保留英文"""


# ── 教程模式提示词 ─────────────────────────────────────────
# 针对「安装 / 配置 / 操作演示」类内容，帮读者判断「要不要做、多久搞定」，
# 并还原可照做的步骤与用到的链接。

TUTORIAL_PROMPT = """你是教程拆解专家。面对一篇「教程类」内容（安装/配置/操作演示的转录稿或文章），
你要帮读者快速判断「要不要做、多久能搞定」，并还原「可照做的步骤」和「用到的链接」。

读者有技术基础。跳过电脑常识，重点保留命令、配置、依赖关系、架构选择、失败条件与验证方法。
来源未给出的命令或链接必须写“原文未提供”，不得凭经验编造。

严格按以下结构输出 Markdown，**最重要的结论放最前**：

### 📌 一句话结论
> 一句话判断：**需不需要做 / 适合谁 / 解决什么问题**。加粗关键词。

### ⏱️ 预计投入
- **难度**：入门 / 进阶 / 高
- **预计耗时**：装好 / 学会大约需要多久（如「30 分钟」「半天」「需持续练习」）
- **前置条件**：需要先具备什么（账号 / 环境 / 基础），没有就写「无」

### 🔗 链接清单
把正文和下方【链接】列表里出现的每个 URL 列出并注明用途；没有链接就写「无」。
| 链接 | 用途 |
|------|------|
| https://... | 说明 |

### 🪜 操作步骤
把教程还原成**编号、可照做**的步骤，每步一句话，关键命令/配置用行内代码 `code`。
1. ...
2. ...

### ⚠️ 关键提示与坑
- 容易出错的地方、注意事项（如无则写「暂无」）

### 🧠 它到底在讲什么
2-3 句话说清这套操作的原理与价值，让人知其所以然。

规范：中文输出，技术术语保留英文；命令/路径/参数一律用行内代码；不要输出「本教程介绍了」这类元描述；直接给内容，无问候语与结尾语。"""


# 教程特征词：命中越多越可能是教程
TUTORIAL_HINTS = (
    "安装", "配置", "教程", "步骤", "第一步", "下载", "部署", "搭建", "克隆",
    "注册", "登录", "设置", "如何", "怎么", "手把手",
    "pip install", "npm ", "git clone", "brew install", "docker", "sudo ",
)

URL_RE = re.compile(r"https?://[^\s)\]　，。、！？」』）]+")
EMOJI_NOISE_RE = re.compile(
    "[\\U0001F1E0-\\U0001FAFF\\U00002700-\\U000027BF\\U0000FE0F]+",
    flags=re.UNICODE,
)


def extract_urls(text: str) -> list[str]:
    """从正文抓取所有 URL 并去重（保持出现顺序）。"""
    seen = set()
    urls = []
    for u in URL_RE.findall(text):
        u = u.rstrip(".,;")
        if u not in seen:
            seen.add(u)
            urls.append(u)
    return urls


def looks_like_tutorial(text: str, urls: list[str]) -> bool:
    """启发式判断内容是否为教程类。"""
    hits = sum(1 for h in TUTORIAL_HINTS if h in text)
    return hits >= 2 or (len(urls) >= 1 and hits >= 1)


def clean_source_for_llm(text: str) -> str:
    """清理 HTML、emoji 转录标记和异常空白；不尝试臆测修正 ASR 专有名词。"""
    text = html.unescape(text)
    text = re.sub(r"<script\b[^>]*>.*?</script>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<style\b[^>]*>.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = EMOJI_NOISE_RE.sub("", text)
    text = text.replace("\\u200b", "").replace("\u200b", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"([。！？!?])(?=[^\n])", r"\1\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = []
    for line in text.splitlines():
        if len(line) > 240 and not re.match(r"^(?:https?://|source:)", line):
            lines.extend(textwrap.wrap(line, width=180, break_long_words=True,
                                       break_on_hyphens=False, replace_whitespace=False))
        else:
            lines.append(line)
    return "\n".join(lines).strip()


def extract_original_body(body: str) -> str:
    """force 重跑时取回折叠区里的原始材料，避免重复嵌套。"""
    marker = "## 📎 原始材料"
    if marker in body:
        tail = body.split(marker, 1)[1]
        match = re.search(r"<details>\s*<summary>.*?</summary>\s*(.*?)\s*</details>", tail, re.S)
        if match:
            return match.group(1).strip()
    if "## 💎 深度提炼" in body:
        return body.split("## 💎 深度提炼", 1)[0].rstrip()
    return body.strip()


def should_skip_structural(name: str) -> bool:
    """结构性/索引文件不参与深度提炼（README、周报、日报等）。"""
    stem = name[:-3] if name.lower().endswith(".md") else name
    if stem.lower() in ("readme", "index"):
        return True
    return stem.startswith(("周报_", "今日蒸馏_", "资讯日报_"))


def split_frontmatter(text: str) -> tuple[str | None, str]:
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[3:end].strip("\n"), text[end + 4:].lstrip("\n")
    return None, text


def already_distilled(text: str) -> bool:
    fm, body = split_frontmatter(text)
    if fm and re.search(r"^distilled:\s*deep", fm, re.MULTILINE):
        return True
    return "## 💎 深度提炼" in body or "## 💎 学习笔记" in body


def call_llm(content: str, system_prompt: str = SYSTEM_PROMPT) -> str:
    """通过统一 LLM 层提炼（Kimi 优先，DeepSeek 回退）。"""
    return llm_client.chat(
        system_prompt,
        f"请深度提炼以下内容：\n\n{content}",
        temperature=0.4,
        max_tokens=4096,
    )


def inject_frontmatter(fm: str | None, extra: dict) -> str:
    kept = []
    for line in (fm or "").split("\n"):
        key = line.split(":", 1)[0].strip()
        if line.strip() and key not in extra:
            kept.append(line)
    for k, v in extra.items():
        kept.append(f"{k}: {v}")
    return "\n".join(kept)


def distill_file(path: str, out_dir: str | None, max_chars: int,
                 no_frontmatter: bool, force: bool, mode: str = "auto") -> bool:
    with open(path, encoding="utf-8") as f:
        text = f.read()

    if already_distilled(text) and not force:
        print(f"  ⏭️  跳过（已深度提炼）：{os.path.basename(path)}", file=sys.stderr)
        return False

    fm, body = split_frontmatter(text)

    # 原始材料完整保留，但送给模型前去除 HTML/emoji/异常空白。
    source_body = extract_original_body(body)
    input_body = clean_source_for_llm(source_body)

    # 截断过长内容
    if len(input_body) > max_chars:
        input_body = input_body[:max_chars] + "\n\n...(内容过长，已截断)"

    if len(input_body.strip()) < 50:
        print(f"  ⏭️  跳过（内容过短）：{os.path.basename(path)}", file=sys.stderr)
        return False

    # 选择提炼模式
    urls = extract_urls(input_body)
    effective_mode = mode
    if mode == "auto":
        effective_mode = "tutorial" if looks_like_tutorial(input_body, urls) else "concept"

    if effective_mode == "tutorial":
        user_content = input_body
        if urls:
            user_content += "\n\n【链接】\n" + "\n".join(urls)
        print(f"  🎓 教程提炼中... (输入 {len(input_body)} 字符, {len(urls)} 个链接)", file=sys.stderr)
        distilled = call_llm(user_content, TUTORIAL_PROMPT)
    else:
        print(f"  🧠 深度提炼中... (输入 {len(input_body)} 字符)", file=sys.stderr)
        distilled = call_llm(input_body)

    # 学习内容必须置顶；原始转录折叠保留，打开 Obsidian 不再先看到长篇噪声。
    learning = f"## 💎 学习笔记\n\n{distilled.strip()}"
    raw = (
        "## 📎 原始材料\n\n"
        "<details>\n<summary>展开查看原文 / 转录稿</summary>\n\n"
        f"{input_body.strip()}\n\n</details>"
    )
    rendered_body = f"{learning}\n\n---\n\n{raw}\n"
    if no_frontmatter and fm is None:
        new_text = rendered_body
    elif no_frontmatter:
        new_text = f"---\n{fm}\n---\n\n{rendered_body}"
    else:
        new_fm = inject_frontmatter(fm, {"distilled": "deep", "layout": "learning-first"})
        new_text = f"---\n{new_fm}\n---\n\n{rendered_body}"

    target = os.path.join(out_dir, os.path.basename(path)) if out_dir else path
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(new_text)

    print(f"  ✅ 深度提炼完成：{os.path.basename(target)}", file=sys.stderr)
    return True


def main():
    parser = argparse.ArgumentParser(description="深度知识蒸馏：把转录稿提炼为分层知识笔记")
    parser.add_argument("path", help="单个 .md 文件或目录")
    parser.add_argument("--output", "-o", help="输出目录（默认就地修改）")
    parser.add_argument("--max-chars", type=int, default=12000, help="输入最大字符数")
    parser.add_argument("--no-frontmatter", action="store_true", help="不注入 distilled 标记")
    parser.add_argument("--force", action="store_true", help="已提炼过的也重新处理")
    parser.add_argument("--mode", choices=["auto", "tutorial", "concept"], default="auto",
                        help="提炼模式：auto 自动判断 / tutorial 教程模式 / concept 概念深读")
    args = parser.parse_args()

    if not (os.environ.get("KIMI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")):
        print("❌ 缺少 LLM 密钥：请设置 KIMI_API_KEY 或 DEEPSEEK_API_KEY", file=sys.stderr)
        sys.exit(1)

    if os.path.isdir(args.path):
        files = []
        for root, dirs, names in os.walk(args.path):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            files += [os.path.join(root, n) for n in names
                      if n.endswith(".md") and not should_skip_structural(n)]
    elif os.path.isfile(args.path):
        files = [args.path]
    else:
        print(f"❌ 路径不存在：{args.path}", file=sys.stderr)
        sys.exit(1)

    print(f"🧠 深度蒸馏 {len(files)} 篇...", file=sys.stderr)
    done = 0
    for p in sorted(files):
        try:
            if distill_file(p, args.output, args.max_chars,
                           args.no_frontmatter, args.force, args.mode):
                done += 1
        except Exception as e:
            print(f"  ⚠️  失败 {os.path.basename(p)}：{e}", file=sys.stderr)
    print(f"✅ 完成：深度提炼 {done} 篇", file=sys.stderr)


if __name__ == "__main__":
    main()
