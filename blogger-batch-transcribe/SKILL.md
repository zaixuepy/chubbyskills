---
name: blogger-batch-transcribe
description: >
  博主主页批量采集+转写笔记。输入小红书/抖音/B站博主主页链接，
  自动扫码登录、抓取最近N条内容、逐条转录为 Markdown 笔记。
  支持小红书图文+视频、抖音短视频、B站视频。
category: media
triggers:
  - 用户发送小红书/抖音/B站博主主页链接，且包含"批量""全部""采集""转录"等词
  - "帮我采集这个博主的笔记"
  - "把这个博主的内容都转成文字"
  - "批量转录这个博主"
  - "帮我下载这个UP主的视频转文字"
version: 1.0.0
tags: [media, transcription, batch, blogger, xiaohongshu, douyin, bilibili]
---

# 博主主页批量采集+转写

输入小红书/抖音/B站博主主页链接，自动扫码登录 → 抓取最近 N 条内容 → 逐条转录为统一 frontmatter Markdown 笔记。

## 环境要求

- MediaCrawler 在 `/Users/zhangyuxiang/.claude/projects/MediaCrawler`，venv 已配置
- Playwright Chromium 已安装
- 转写脚本依赖（funasr、ffmpeg、yt-dlp 等，各平台 skill 各自管理）

## 使用方法

```bash
cd /Users/zhangyuxiang/.claude/projects/chubbyskills/blogger-batch-transcribe

# 基本用法：采集前5条
python scripts/orchestrator.py "博主主页URL" --count 5 -o ~/Downloads

# 小红书博主
python scripts/orchestrator.py "https://www.xiaohongshu.com/user/profile/62a9a71a000000001b02692a" --count 10

# 抖音博主
python scripts/orchestrator.py "https://www.douyin.com/user/MS4wLjABAAAATJPY7LAlaa5X-c8uNdWkvz0jUGgpw4eeXIwu_8BhvqE" --count 5

# B站UP主
python scripts/orchestrator.py "https://space.bilibili.com/434377496" --count 10
```

## 流程说明

1. **识别平台**：根据 URL 自动识别 xhs / dy / bili
2. **MediaCrawler 采集**：调用 MediaCrawler creator 模式，浏览器弹出 QR 码供扫码登录，已登录态自动复用
3. **解析 CSV**：从 MediaCrawler 输出的 CSV 中提取内容 URL 列表
4. **并行转写**：ThreadPoolExecutor(max_workers=2) 调用各平台转写脚本
5. **汇总报告**：统一输出到 `~/Downloads/{platform}_blogger_{timestamp}/`

## 前置条件

- MediaCrawler 项目已 clone 到 `/Users/zhangyuxiang/.claude/projects/MediaCrawler`
- `browser_data/` 目录下的登录态有效则自动跳过扫码
- 首次使用需在浏览器窗口扫码登录（QR 码有效期约5分钟）

## 输出位置

```
~/Downloads/
  xiaohongshu_blogger_20260712_173000/
    标题1.md
    标题2.md
    ...
  douyin_blogger_20260712_180000/
    标题1.md
    标题2.md
    ...
  bilibili_blogger_20260712_183000/
    标题1.md
    标题2.md
    ...
```

每条笔记输出统一 frontmatter Markdown：
```yaml
---
title: <视频/笔记标题>
type: note
platform: <xiaohongshu|douyin|bilibili>
note_type: <video|image>
source: <原始URL>
author: <作者名>
tags: [...]
created: <日期>
---
```

## 已知限制

- 小红书创作者模式需 `xsec_token`（从浏览器复制完整 URL）
- 抖音部分视频可能因反爬失败
- 首次使用需扫码登录一至两次，后续自动复用登录态
- SenseVoice 模型首次使用需下载（约 936MB）

## 合规声明

仅供个人学习与研究使用。请遵守各平台用户协议与 robots 规则，控制请求频率，不要用于批量抓取或商用场景。
