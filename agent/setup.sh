#!/bin/bash
# おはようエージェント セットアップスクリプト

set -e

echo ""
echo "🌅 おはようエージェント セットアップ"
echo "======================================"
echo ""

# Python バージョン確認
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 が見つかりません。Python 3.10以上をインストールしてください。"
    exit 1
fi

PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "✅ Python $PYTHON_VERSION を検出"

# 仮想環境の作成
if [ ! -d ".venv" ]; then
    echo "📦 仮想環境を作成中..."
    python3 -m venv .venv
    echo "✅ 仮想環境を作成しました (.venv)"
fi

# 仮想環境の有効化
source .venv/bin/activate

# 依存関係のインストール
echo "📥 依存関係をインストール中..."
pip install -q --upgrade pip
pip install -q -r requirements.txt
echo "✅ インストール完了"

# .envファイルの設定
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo ""
    echo "⚠️  .env ファイルを作成しました。ANTHROPIC_API_KEY を設定してください："
    echo "   nano .env  または  vim .env"
    echo ""
else
    echo "✅ .env ファイルを検出"
fi

echo ""
echo "======================================"
echo "🎉 セットアップ完了！"
echo ""
echo "起動方法:"
echo "  source .venv/bin/activate"
echo "  python morning_agent.py"
echo ""
echo "「おはよう」と打って試してみてください！"
echo "======================================"
