#!/bin/bash
# Threads自動運用 メイン実行スクリプト
# 毎朝1回実行: フェッチャー → アナリスト → リサーチャー → ライター
# 投稿はcronで別途呼び出す (poster.py)

set -e

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="$BASE_DIR/logs"
mkdir -p "$LOG_DIR"

# 環境変数チェック
required_vars=("ANTHROPIC_API_KEY" "THREADS_USER_ID" "THREADS_ACCESS_TOKEN")
for var in "${required_vars[@]}"; do
    if [ -z "${!var}" ]; then
        echo "[ERROR] 環境変数 $var が設定されていません"
        exit 1
    fi
done

echo "========================================"
echo "Threads自動運用 起動: $(date '+%Y-%m-%d %H:%M:%S')"
echo "========================================"

# KILL_SWITCHチェック
if [ -f "$BASE_DIR/data/KILL_SWITCH" ]; then
    echo "[WARN] KILL_SWITCHが有効です。処理を中止します。"
    echo "解除するには: rm $BASE_DIR/data/KILL_SWITCH"
    exit 0
fi

cd "$BASE_DIR"

echo ""
echo "[1/5] スーパーバイザー起動..."
python3 agents/supervisor.py
echo "[1/5] 完了"

echo ""
echo "[2/5] フェッチャー起動 (昨日の投稿データ取得)..."
python3 agents/fetcher.py
echo "[2/5] 完了"

echo ""
echo "[3/5] アナリスト起動 (パフォーマンス分析)..."
python3 agents/analyst.py
echo "[3/5] 完了"

echo ""
echo "[4/5] リサーチャー起動 (ネタ収集)..."
python3 agents/researcher.py
echo "[4/5] 完了"

echo ""
echo "[5/5] ライター起動 (投稿生成)..."
python3 agents/writer.py
echo "[5/5] 完了"

echo ""
echo "========================================"
echo "デイリーバッチ完了: $(date '+%Y-%m-%d %H:%M:%S')"
echo "========================================"
echo ""
echo "投稿はcronが自動実行します。"
echo "手動投稿する場合: python3 agents/poster.py"
