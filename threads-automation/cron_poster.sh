#!/bin/bash
# ポスター単体実行スクリプト（cronで呼び出す用）
# crontab設定例:
#   0 8  * * * /path/to/threads-automation/cron_poster.sh
#   0 10 * * * /path/to/threads-automation/cron_poster.sh
#   0 12 * * * /path/to/threads-automation/cron_poster.sh
#   0 14 * * * /path/to/threads-automation/cron_poster.sh
#   0 16 * * * /path/to/threads-automation/cron_poster.sh
#   0 18 * * * /path/to/threads-automation/cron_poster.sh
#   0 20 * * * /path/to/threads-automation/cron_poster.sh
#   0 22 * * * /path/to/threads-automation/cron_poster.sh
#  30 23 * * * /path/to/threads-automation/cron_poster.sh
#   0  1 * * * /path/to/threads-automation/cron_poster.sh
# デイリーバッチ（毎朝7時）:
#   0  7 * * * /path/to/threads-automation/run.sh

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"

# 環境変数ロード（.envファイルがあれば）
if [ -f "$BASE_DIR/.env" ]; then
    export $(grep -v '^#' "$BASE_DIR/.env" | xargs)
fi

cd "$BASE_DIR"
python3 agents/poster.py
