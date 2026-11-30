#!/usr/bin/env bash
set -euo pipefail
ROOT="/Users/zhangyuxiang/.claude/projects/chubbyskills"
source "$ROOT/.env"
export VAULT_DIR="/Users/zhangyuxiang/.claude/projects/knowledge-vault"
mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/weekly_$(date +\%Y\%m\%d).log"
{
  echo "===== run_weekly $(date) ====="
  python3 "$ROOT/tools/weekly_review.py"
} >> "$LOG" 2>&1
