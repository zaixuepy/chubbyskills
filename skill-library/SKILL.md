---
name: skill-library
description: >
  Skill 模板库 — 将重复的工作方法、分析框架、输出流程沉淀为可复用的 Skill 模板。
  支持从 Claude Code skill 反向生成模板，也支持直接创建新模板。
  模板存入知识库 20_Processed/Skill库/，供 AI 随时调用。
category: meta
triggers:
  - "沉淀方法"
  - "创建Skill模板"
  - "Skill库"
  - "方法库"
  - "工作流模板"
version: 1.0.0
tags: [skill, template, methodology, knowledge-base]
---

# Skill 库系统

## 核心价值

把任何需要重复三次以上的工作方法，变成随时可调用的 Skill 模板。

## Skill 模板格式

每个 Skill 模板 Markdown 文件包含：
- **frontmatter**: title, type(skill_template), category, triggers
- **触发场景**: 什么时候适合用这个 Skill
- **输入格式**: 需要什么信息
- **处理步骤**: 明确的操作步骤
- **输出格式**: 产出什么
- **案例**: 实际使用例子

## 目录结构

```
vault/20_Processed/Skill库/
  ├── 写作类/       # 文风、选题、编辑相关
  ├── 分析类/       # 竞品、SWOT、数据相关
  ├── 输出类/       # PPT、配图、视频相关
  └── 效率类/       # 自动化、模板相关
```

## 使用方式

```bash
# 从 Claude Code skill 反向生成 Skill 模板
python scripts/create_skill.py --from-claude-skill /path/to/skill

# 创建新 Skill 模板
python scripts/create_skill.py --new "选题价值判断" --category 分析类

# 列出所有 Skill 模板
python scripts/create_skill.py --list
```

## 产出

- 结构化的 Skill 模板 Markdown 文件存入 vault
- 可供 Claude Code 直接调用或参考
- 支持定期回顾和迭代
