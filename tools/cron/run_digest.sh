#!/usr/bin/env bash
set -euo pipefail
ROOT="/Users/zhangyuxiang/.claude/projects/chubbyskills"
source "$ROOT/.env"
export VAULT_DIR="/Users/zhangyuxiang/.claude/projects/knowledge-vault"
mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/digest_$(date +\%Y\%m\%d).log"
{
  echo "===== run_digest $(date) ====="
  # 只抓 GitHub 工程趋势；默认禁用生成式解读，避免编造 README 命令。
  python3 "$ROOT/daily-digest/scripts/fetch_news.py" --max-items 10
} >> "$LOG" 2>&1
