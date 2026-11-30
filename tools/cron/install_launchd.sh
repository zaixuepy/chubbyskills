#!/usr/bin/env bash
set -euo pipefail

UID_NUM="$(id -u)"
PLIST_DIR="$HOME/Library/LaunchAgents"
LABELS=(digest daily weekly)

for name in "${LABELS[@]}"; do
  plist="$PLIST_DIR/com.chubbyskills.$name.plist"
  plutil -lint "$plist"
  launchctl bootout "gui/$UID_NUM" "$plist" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$UID_NUM" "$plist"
done

echo "已加载："
launchctl list | grep 'com.chubbyskills' || true
