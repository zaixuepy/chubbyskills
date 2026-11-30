#!/usr/bin/env bash
set -euo pipefail
ROOT="/Users/zhangyuxiang/.claude/projects/chubbyskills"
source "$ROOT/.env"
export VAULT_DIR="/Users/zhangyuxiang/.claude/projects/knowledge-vault"
mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/daily_$(date +\%Y\%m\%d).log"
{
  echo "===== run_daily $(date) ====="
  python3 "$ROOT/tools/auto_distill.py"
  # 对今日新归档的 Sources 笔记做深度提炼（教程模式，幂等，已提炼的会自动跳过）
  python3 "$ROOT/tools/deep_distill.py" "$VAULT_DIR/10_Sources" --mode auto
  python3 "$ROOT/tools/cleanup_media.py"
  # 存储治理：日志保留14天、资讯日报保留90天（蒸馏/知识笔记永久保留）
  python3 "$ROOT/tools/cleanup_media.py" --housekeeping --log-days 14 --digest-days 90
  # 质量门禁只预警，不阻断下一次定时任务。
  python3 "$ROOT/tools/vault_quality.py" "$VAULT_DIR" || true
} >> "$LOG" 2>&1
