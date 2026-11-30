#!/usr/bin/env python3
"""Skill 模板生成器。支持从 Claude Code skill 反向生成模板，也支持创建新模板。"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

VAULT_DIR = Path(os.environ.get("VAULT_DIR", Path.home() / ".claude/projects/knowledge-vault"))
SKILL_LIB_DIR = VAULT_DIR / "20_Processed" / "Skill库"
CLAUDE_SKILLS_DIR = Path.home() / ".claude" / "skills"


CATEGORIES = {
    "写作类": "内容创作、文风、编辑相关",
    "分析类": "竞品分析、数据、策略相关",
    "输出类": "PPT、配图、视频、演示相关",
    "效率类": "自动化、工作流、模板相关",
}


TEMPLATE = """---
title: {title}
type: skill_template
category: {category}
created: {date}
status: active
tags: [{tags}]
---

# {title}

## 触发场景

<!-- 什么时候适合调用这个 Skill -->

{scenarios}

## 输入格式

<!-- 需要提供什么信息 -->

{input_format}

## 处理步骤

1. {step1}
2. {step2}
3. {step3}

<!-- 按需增加更多步骤 -->

## 输出格式

<!-- 这个 Skill 产出什么 -->

{output_format}

## 使用案例

<!-- 实际使用这个 Skill 的例子 -->

{examples}

---

*模板创建于 {date}*
"""


def slugify(text: str) -> str:
    """中文标题 → 文件名友好格式。"""
    return text.strip().replace(" ", "-").replace("/", "-")[:60]


def create_from_claude_skill(skill_path: Path) -> Optional[Path]:
    """从 Claude Code skill 反向生成 Skill 模板。"""
    skill_md = skill_path / "SKILL.md" if skill_path.is_dir() else skill_path

    if not skill_md.exists():
        print(f"❌ SKILL.md 不存在: {skill_md}")
        return None

    content = skill_md.read_text(encoding="utf-8")

    # 解析 frontmatter
    frontmatter = {}
    if content.startswith("---"):
        end = content.find("---", 3)
        if end > 0:
            fm_text = content[3:end]
            for line in fm_text.strip().split("\n"):
                if ":" in line:
                    key, _, val = line.partition(":")
                    frontmatter[key.strip()] = val.strip().strip('"')

    title = frontmatter.get("name", frontmatter.get("title", skill_path.name))
    category = detect_category(title, frontmatter)
    tags = frontmatter.get("tags", "").strip("[]").replace(",", ", ")
    desc = frontmatter.get("description", "")

    # 提取正文作为使用说明
    body = content.split("---", 2)[-1] if content.count("---") >= 2 else ""
    body_lines = body.strip().split("\n")

    template_content = TEMPLATE.format(
        title=title,
        category=category,
        date=datetime.now().strftime("%Y-%m-%d"),
        tags=tags or "skill-template",
        scenarios=f"需要调用 `{title}` 的场景：\n{desc[:200] if desc else '（请补充触发场景）'}",
        input_format="（请补充输入格式描述）",
        step1=f"调用 `{title}` skill",
        step2="根据输出结果进行后续处理",
        step3="将有价值的产出归档到知识库",
        output_format="（请补充输出格式描述）",
        examples="（请补充使用案例）",
    )

    return save_template(title, category, template_content)


def detect_category(name: str, frontmatter: dict) -> str:
    """根据 skill 名称和描述自动判断分类。"""
    name_lower = name.lower()
    desc = str(frontmatter.get("description", "")).lower()
    text = name_lower + " " + desc

    if any(k in text for k in ["写", "文案", "文风", "文章", "笔记", "writing", "选题"]):
        return "写作类"
    if any(k in text for k in ["分析", "竞品", "swot", "调研", "数据", "research"]):
        return "分析类"
    if any(k in text for k in ["ppt", "视频", "配图", "图片", "输出", "生成", "presentation"]):
        return "输出类"
    if any(k in text for k in ["自动", "工作流", "模板", "采集", "转写", "transcribe"]):
        return "效率类"
    return "效率类"


def create_new_skill(title: str, category: str) -> Path:
    """创建全新的 Skill 模板。"""
    template_content = TEMPLATE.format(
        title=title,
        category=category,
        date=datetime.now().strftime("%Y-%m-%d"),
        tags="skill-template",
        scenarios="（请描述什么场景下需要使用这个 Skill）",
        input_format="（请描述需要输入什么）",
        step1="（第一步）",
        step2="（第二步）",
        step3="（第三步）",
        output_format="（请描述产出什么）",
        examples="（请补充使用案例）",
    )
    return save_template(title, category, template_content)


def save_template(title: str, category: str, content: str) -> Path:
    """保存 Skill 模板到 vault。"""
    cat_dir = SKILL_LIB_DIR / category
    cat_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{slugify(title)}.md"
    filepath = cat_dir / filename

    if filepath.exists():
        ts = datetime.now().strftime("%H%M%S")
        filepath = cat_dir / f"{slugify(title)}_{ts}.md"

    filepath.write_text(content, encoding="utf-8")
    return filepath


def list_templates() -> None:
    """列出所有 Skill 模板。"""
    if not SKILL_LIB_DIR.exists():
        print("Skill 库尚未创建。先运行 --new 创建第一个模板。")
        return

    for cat_dir in sorted(SKILL_LIB_DIR.iterdir()):
        if cat_dir.is_dir():
            templates = list(cat_dir.glob("*.md"))
            print(f"\n## {cat_dir.name} ({len(templates)} 个模板)")
            for t in sorted(templates):
                print(f"  - {t.stem}")


def main():
    parser = argparse.ArgumentParser(description="Skill 模板生成器")
    parser.add_argument("--from-claude-skill", help="从 Claude Code skill 路径反向生成")
    parser.add_argument("--new", help="创建新 Skill 模板 (标题)")
    parser.add_argument("--category", help="分类: 写作类/分析类/输出类/效率类", default="效率类")
    parser.add_argument("--list", action="store_true", help="列出所有模板")
    args = parser.parse_args()

    if args.list:
        list_templates()
        return

    if args.from_claude_skill:
        path = Path(args.from_claude_skill)
        result = create_from_claude_skill(path)
        if result:
            print(f"✅ 已从 Claude Skill 生成模板: {result}")
            print(result)

    elif args.new:
        if args.category not in CATEGORIES:
            print(f"❌ 无效分类。可用分类: {', '.join(CATEGORIES.keys())}")
            sys.exit(1)
        result = create_new_skill(args.new, args.category)
        print(f"✅ 已创建 Skill 模板: {result}")
        print(result)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
