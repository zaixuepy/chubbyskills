#!/usr/bin/env bash
# 用法: redistill.sh <笔记.md> [--mode tutorial|concept|auto]
# 一行重新生成深度提炼：加载项目根 .env 后强制重跑 deep_distill.py。
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "用法: redistill.sh <笔记.md> [--mode tutorial|concept|auto]" >&2
  exit 1
fi

TOOLS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$TOOLS_DIR")"

# 加载项目根 .env（KIMI_API_KEY / DEEPSEEK_API_KEY 等）
if [[ -f "$PROJECT_ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_ROOT/.env"
  set +a
fi

python3 "$TOOLS_DIR/deep_distill.py" "$1" --force "${@:2}"
