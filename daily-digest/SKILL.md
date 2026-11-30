---
name: daily-digest
description: >
  资讯日报自动抓取 — 从 RSS 源聚合信息，AI 去重评分，生成结构化日报存入知识库 Inbox。
  覆盖 AI、科技创投、产品管理三大领域，支持自定义 RSS 源和 AI 筛选开关。
category: media
triggers:
  - "日报"
  - "抓新闻"
  - "资讯汇总"
  - "每日简报"
  - "RSS"
  - "今天有什么新闻"
  - "帮我看看今天的热点"
version: 1.0.0
tags: [news, rss, digest, automation, daily]
---

# 资讯日报（Daily Digest）

从预设 RSS 源自动抓取当日资讯，AI 去重评分，生成结构化日报，存入知识库 Inbox。

## 环境要求

```bash
# 零 pip 依赖（仅 Python 标准库）
export DEEPSEEK_API_KEY="your-api-key"   # 可选，用于 AI 评分筛选（无 key 时取前 15 条）
export VAULT_DIR="/path/to/vault"        # 可选，日报默认存入 vault/00_Inbox/日报/
```

## 使用方法

```bash
python scripts/fetch_news.py                        # 生成今天的日报
python scripts/fetch_news.py --date 2026-01-15      # 指定日期
python scripts/fetch_news.py --max-items 20          # 最多 20 条
python scripts/fetch_news.py --no-ai                 # 跳过 AI 筛选，直接取前 N 条
python scripts/fetch_news.py -o ./my-digest          # 输出到指定目录
```

## 产出

- 存入 `vault/00_Inbox/日报/资讯日报_YYYY-MM-DD.md`
- 结构化 Markdown：frontmatter + 按分类（AI / 创投 / 产品设计 / 开发 / 安全 / 其他）排列的条目列表
- 每条包含标题链接 + 摘要摘要

## 数据源

| 分类 | RSS 源 |
|------|--------|
| AI | Hacker News / artificialintelligence-news / OpenAI 官方 / HN RSS |
| 科技创投 | TechCrunch / The Verge |
| 产品管理 | Product Hunt / SVPG |

可在脚本 `DEFAULT_FEEDS` 字典中自定义。

## 工作流

```
daily-digest（抓取 RSS + AI 筛选 + 生成日报）
  → content-enrich（对日报内的单条资讯补摘要 + 标签）
  → knowledge-base-management 入库（聚合检索）
```

## 为什么有用

- **日拱一卒**：每天自动生成一份今日必读清单，省去刷信息流时间
- **AI 筛选**：从上百条 RSS 中选出最重要的 15 条，按重要性排序
- **结构化沉淀**：日报进入知识库，可回溯检索历史资讯
- **纯标准库**：零 pip 依赖，仅需 Python 3.8+
