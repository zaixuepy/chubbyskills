---
name: image-illustrator
description: >
  分析 Markdown 文章，自动找出适合配图的位置，生成 DALL-E/Midjourney 绘图 prompt，
  可输出配图建议报告或在文章中插入占位符。
category: output
triggers:
  - "配图"
  - "生成配图"
  - "文章插图"
  - "帮我的文章配图"
  - "加图片"
version: 1.0.0
tags: [output, image, illustration, dalle, midjourney]
---

# AI 配图生成器

分析 Markdown 文章内容，找出 3-5 个最适合配图的位置，自动生成中英文绘图 prompt。

## 环境要求

```bash
export DEEPSEEK_API_KEY="your-api-key"   # 可选，无 API 时用规则兜底
```

## 使用方法

```bash
cd /Users/zhangyuxiang/.claude/projects/chubbyskills/image-illustrator

# 分析文章，生成配图建议报告
python scripts/illustrate.py "vault/10_Sources/douyin/某笔记.md"

# 在原文章中插入配图占位符
python scripts/illustrate.py "笔记.md" --inline

# 仅预览，不生成文件
python scripts/illustrate.py "笔记.md" --dry-run
```

## 配图类型

| 类型 | 触发条件 |
|------|---------|
| 流程图 | 内容含"流程/步骤/架构/系统" |
| 数据图表 | 含"数据/增长/统计/%" |
| 对比图 | 含"对比/比较/差异/vs" |
| 场景图 | 含"场景/案例/示例" |
| 概念图 | 其他内容 |

## 输出

- **报告模式**（默认）：`~/Downloads/<标题>_配图建议.md`，含 prompt + 制作清单
- **inline 模式**：在原文章副本中插入 `<!-- AI_IMAGE -->` 占位符

生成的 prompt 可直接复制到 DALL-E 3 / Midjourney / Stable Diffusion 使用。
