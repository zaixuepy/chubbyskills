---
name: video-summary
description: >
  将 vault 中的笔记/转录稿一键转为视频口播脚本。
  自动生成开场钩子、分段口播稿、字幕叠加文本、画面提示、时长估算。
category: output
triggers:
  - "生成视频脚本"
  - "转成视频"
  - "做视频摘要"
  - "视频口播稿"
  - "帮我写视频脚本"
version: 1.0.0
tags: [output, video, script, summary]
---

# 视频摘要 / 口播脚本生成器

将 vault 中的 Markdown 笔记转为可直接用于视频制作的脚本：
开场钩子 + 分段口播稿 + 字幕 + 画面提示 + 时长估算。

## 环境要求

```bash
export DEEPSEEK_API_KEY="your-api-key"   # 必需
```

## 使用方法

```bash
cd /Users/zhangyuxiang/.claude/projects/chubbyskills/video-summary

# 基础用法
python scripts/generate_script.py "vault/10_Sources/douyin/某笔记.md"

# 指定输出
python scripts/generate_script.py "笔记.md" -o ~/Downloads/脚本.md
```

## 产出结构

```markdown
## 🎯 开场钩子
## 🎤 口播稿
  ### 第1段（约X秒）— 口播 / 字幕 / 画面
  ### 第2段 ...
## ⏱ 总时长
```

末尾附带制作清单（录制→素材→字幕→剪辑→发布）。

## 输出位置

默认 `~/Downloads/<标题>_视频脚本.md`
