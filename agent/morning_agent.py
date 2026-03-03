#!/usr/bin/env python3
"""
おはようエージェント 🌅

毎朝「おはよう」と打つだけで：
  - NotionやGoogle Tasksからタスクを自動取得
  - AIが最適な時間割を生成
  - タスクを実行しやすい形に変換

使い方:
    python morning_agent.py

    おはよう          → 今日のスケジュール生成
    タスク追加: XXX   → タスクを追加
    次は？            → 次のタスクを提案
    終わった          → 現在のタスク完了を記録
    コツ教えて        → 生産性アドバイス
    exit / q          → 終了
"""

import os
import sys
from datetime import datetime
from dotenv import load_dotenv

# .envファイルを読み込む
load_dotenv()

from scheduler import TaskScheduler
from display import ScheduleDisplay, console
from integrations.demo import get_demo_tasks

# Notionオプション連携
try:
    from integrations.notion import NotionClient

    NOTION_AVAILABLE = bool(os.getenv("NOTION_API_KEY") and os.getenv("NOTION_DATABASE_ID"))
except ImportError:
    NOTION_AVAILABLE = False


def fetch_tasks() -> tuple[list[dict], str]:
    """タスクを取得してソース名を返す"""
    if NOTION_AVAILABLE:
        try:
            client = NotionClient()
            tasks = client.fetch_today_tasks()
            if tasks:
                return tasks, "Notion"
        except Exception as e:
            console.print(f"[yellow]⚠️  Notionからの取得に失敗しました: {e}[/yellow]")
            console.print("[yellow]   デモデータを使用します。[/yellow]")

    return get_demo_tasks(), "デモ"


def handle_ohayo(scheduler: TaskScheduler, display: ScheduleDisplay, manual_tasks: list[dict]) -> list[dict]:
    """「おはよう」トリガー処理 - タスク取得＋スケジュール生成"""
    with display.show_loading("タスクを取得中..."):
        base_tasks, source = fetch_tasks()
        all_tasks = base_tasks + manual_tasks

    if not all_tasks:
        display.print_info("タスクが見つかりませんでした。「タスク追加: XXX」で手動追加できます。")
        return []

    source_label = "デモデータ" if source == "デモ" else f"Notion（{len(base_tasks)}件）"
    display.print_info(f"{source_label}からタスクを取得しました（合計 {len(all_tasks)} 件）")

    if source == "デモ":
        display.print_info("実際のタスクを使うには .env に Notion APIキーを設定してください（README参照）")

    with display.show_loading("AIがスケジュールを最適化中..."):
        schedule = scheduler.create_schedule(all_tasks)

    display.show_schedule(schedule)
    return all_tasks


def handle_add_task(user_input: str, manual_tasks: list[dict], display: ScheduleDisplay) -> list[dict]:
    """タスク追加コマンド処理"""
    # 「タスク追加: XXX」または「追加: XXX」形式を解析
    for prefix in ["タスク追加:", "タスク追加：", "追加:", "追加："]:
        if prefix in user_input:
            task_name = user_input.split(prefix, 1)[1].strip()
            if task_name:
                manual_tasks.append({"title": task_name})
                display.print_agent(f"「{task_name}」をタスクリストに追加しました！「おはよう」ともう一度入力すると更新されたスケジュールが表示されます。")
            return manual_tasks

    return manual_tasks


def main():
    # APIキー確認
    if not os.getenv("ANTHROPIC_API_KEY"):
        console.print("[bold red]エラー: ANTHROPIC_API_KEY が設定されていません。[/bold red]")
        console.print("1. .env.example を .env にコピーして APIキーを設定してください。")
        console.print("   cp .env.example .env")
        sys.exit(1)

    scheduler = TaskScheduler()
    display = ScheduleDisplay()

    # バナー表示
    display.show_banner()

    console.print("[dim]💡 使い方:[/dim]")
    console.print("[dim]   おはよう          → 今日のスケジュール生成[/dim]")
    console.print("[dim]   タスク追加: XXX   → タスクを手動追加[/dim]")
    console.print("[dim]   次は？            → 次のアクション提案[/dim]")
    console.print("[dim]   exit / q          → 終了[/dim]")
    console.print()

    # 会話履歴・状態管理
    messages = []
    manual_tasks: list[dict] = []
    current_schedule: dict = {}

    while True:
        try:
            from rich.prompt import Prompt
            user_input = Prompt.ask("[bold cyan]あなた[/bold cyan]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]またね！素敵な一日を！ 🌸[/dim]")
            break

        if not user_input:
            continue

        # 終了コマンド
        if user_input.lower() in ["exit", "quit", "q", "bye", "さようなら", "終了"]:
            console.print("[dim]またね！素敵な一日を！ 🌸[/dim]")
            break

        # おはようトリガー
        if any(kw in user_input for kw in ["おはよう", "おはよ", "グッドモーニング", "朝"]):
            today_tasks = handle_ohayo(scheduler, display, manual_tasks)
            if today_tasks:
                current_schedule = {"tasks": today_tasks}
                messages = [
                    {
                        "role": "user",
                        "content": user_input,
                    },
                    {
                        "role": "assistant",
                        "content": f"おはようございます！今日は{len(today_tasks)}件のタスクをスケジュールに変換しました。何か質問や調整があれば気軽に話しかけてください！",
                    },
                ]
            continue

        # タスク追加コマンド
        if any(kw in user_input for kw in ["タスク追加", "追加:"]):
            manual_tasks = handle_add_task(user_input, manual_tasks, display)
            continue

        # 「終わった」「完了」コマンド
        if any(kw in user_input for kw in ["終わった", "完了", "できた", "done", "finish"]):
            display.print_agent(
                "お疲れ様です！タスク完了ですね 🎉\n"
                "次のタスクに進むか、「次は？」と聞いていただければ提案します。"
            )
            messages.append({"role": "user", "content": user_input})
            messages.append({"role": "assistant", "content": "タスク完了を記録しました。次のタスクは何でしょうか？"})
            continue

        # その他の会話 → Claude会話モード
        messages.append({"role": "user", "content": user_input})

        with display.show_loading("考え中..."):
            response = scheduler.chat(messages)

        display.print_agent(response)
        messages.append({"role": "assistant", "content": response})

        # 会話履歴が長くなりすぎないように制限（直近20ターン）
        if len(messages) > 40:
            messages = messages[-40:]


if __name__ == "__main__":
    main()
