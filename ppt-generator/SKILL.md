---
name: ppt-generator
description: >
  将 vault 中的 Markdown 笔记一键转换为 PPTX 幻灯片。
  自动解析 frontmatter 和标题层级，生成封面→章节→内容→结尾的结构化演示文稿。
category: output
triggers:
  - "生成PPT"
  - "转成PPT"
  - "做成幻灯片"
  - "导出PPT"
  - "帮我做个PPT"
version: 1.0.0
tags: [output, ppt, presentation, markdown]
---

# PPT 生成器

读取 vault 中的 Markdown 笔记，按标题层级自动生成 PPTX 幻灯片。

## 环境要求

```bash
pip install python-pptx
```

## 使用方法

```bash
cd /Users/zhangyuxiang/.claude/projects/chubbyskills/ppt-generator

# 基础用法
python scripts/md_to_pptx.py "vault/10_Sources/douyin/某笔记.md"

# 指定输出路径
python scripts/md_to_pptx.py "笔记.md" -o ~/Downloads/演示.pptx
```

## 生成规则

| Markdown | PPT 幻灯片 |
|----------|-----------|
| frontmatter `title` | 封面标题页 |
| frontmatter `summary` | 摘要页 |
| `# 标题` (H1) | 章节分隔页（蓝色背景） |
| `## 标题` (H2) | 内容页标题 |
| `### 标题` (H3) / `- 列表` | 要点列表 |

## 设计风格

- 深色封面 + 靛蓝章节页 + 白色内容页
- 16:9 比例（10×7.5 英寸）
- 自动提取 frontmatter 中的 author / platform / domain 作为副标题

## 输出位置

默认 `~/Downloads/<标题>.pptx`，可用 `-o` 自定义。
