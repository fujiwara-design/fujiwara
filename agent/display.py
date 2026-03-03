"""
リッチな端末UIコンポーネント
Richライブラリを使って美しいスケジュール表示を実現します。
"""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.columns import Columns
from rich import box
from rich.rule import Rule
from rich.align import Align

console = Console()

# カテゴリ別カラー
CATEGORY_COLORS = {
    "仕事": "bold blue",
    "コミュニケーション": "bold cyan",
    "管理": "bold yellow",
    "休憩": "dim green",
    "準備": "dim cyan",
    "学習": "bold magenta",
    "その他": "white",
}

# 優先度別カラー
PRIORITY_COLORS = {
    "高": "bold red",
    "中": "bold yellow",
    "低": "green",
    "-": "dim white",
}

# 優先度別アイコン
PRIORITY_ICONS = {
    "高": "🔴",
    "中": "🟡",
    "低": "🟢",
    "-": "  ",
}

# カテゴリ別アイコン
CATEGORY_ICONS = {
    "仕事": "💼",
    "コミュニケーション": "💬",
    "管理": "📋",
    "休憩": "☕",
    "準備": "📝",
    "学習": "📚",
    "その他": "📌",
}


class ScheduleDisplay:
    def show_banner(self):
        """アプリ起動バナーを表示"""
        banner = Text()
        banner.append("🌅 ", style="bold yellow")
        banner.append("おはようエージェント", style="bold white")
        banner.append(" 🌅", style="bold yellow")

        sub = Text("毎朝「おはよう」と打つだけでタスクを最適スケジュールに変換", style="dim white")

        console.print()
        console.print(Panel(Align.center(banner), border_style="yellow", padding=(0, 2)))
        console.print(Align.center(sub))
        console.print()

    def show_schedule(self, schedule: dict):
        """スケジュール全体を表示"""
        console.print()

        # 挨拶パネル
        greeting = schedule.get("greeting", "おはようございます！")
        console.print(
            Panel(
                f"[bold white]{greeting}[/bold white]",
                border_style="green",
                title="[bold green]🌸 今日も素晴らしい一日を！[/bold green]",
                padding=(0, 2),
            )
        )

        # 今日のサマリー
        self._show_summary(schedule)

        # タイムテーブル
        self._show_timetable(schedule.get("schedule", []))

        # エネルギーマネジメントアドバイス
        energy_tips = schedule.get("energy_tips", [])
        if energy_tips:
            self._show_tips(energy_tips)

        # 夕方のメモ
        evening = schedule.get("evening_note", "")
        if evening:
            console.print(
                Panel(
                    f"[dim]{evening}[/dim]",
                    border_style="dim blue",
                    title="[dim]🌙 夕方の締めくくり[/dim]",
                    padding=(0, 1),
                )
            )

        console.print()
        console.print(Rule("[dim]「次は？」「タスク追加: XXX」「終わった」など話しかけてください[/dim]"))
        console.print()

    def _show_summary(self, schedule: dict):
        """概要パネルを表示"""
        mit = schedule.get("mit", "")
        total_min = schedule.get("total_focus_minutes", 0)
        summary = schedule.get("summary", "")

        hours = total_min // 60
        minutes = total_min % 60
        focus_text = f"{hours}時間{minutes}分" if hours > 0 else f"{minutes}分"

        info_items = []
        if mit:
            info_items.append(f"[bold red]🎯 MIT[/bold red]: {mit}")
        if total_min > 0:
            info_items.append(f"[bold cyan]⏱  総集中時間[/bold cyan]: {focus_text}")
        if summary:
            info_items.append(f"[dim]{summary}[/dim]")

        if info_items:
            content = "\n".join(info_items)
            console.print(
                Panel(content, border_style="cyan", title="[bold cyan]📊 今日の概要[/bold cyan]", padding=(0, 2))
            )

    def _show_timetable(self, schedule_items: list):
        """タイムテーブルを表示"""
        if not schedule_items:
            console.print("[yellow]スケジュールが空です。[/yellow]")
            return

        table = Table(
            box=box.ROUNDED,
            border_style="blue",
            title="[bold blue]📅 今日のタイムテーブル[/bold blue]",
            title_style="bold blue",
            show_header=True,
            header_style="bold white on dark_blue",
            padding=(0, 1),
            expand=True,
        )

        table.add_column("時間", style="bold white", width=13, no_wrap=True)
        table.add_column("タスク", min_width=30)
        table.add_column("カテゴリ", width=14, no_wrap=True)
        table.add_column("優先", width=4, justify="center")
        table.add_column("所要", width=7, justify="right", no_wrap=True)

        for item in schedule_items:
            time_str = f"{item.get('time', '--:--')}〜{item.get('end_time', '--:--')}"
            task_name = item.get("task", "")
            category = item.get("category", "その他")
            priority = item.get("priority", "-")
            minutes = item.get("estimated_minutes", 0)
            is_break = item.get("is_break", False)
            subtasks = item.get("subtasks", [])
            tips = item.get("tips", "")

            # 休憩行のスタイル
            if is_break or category == "休憩":
                time_text = Text(time_str, style="dim")
                task_text = Text(f"  {task_name}", style="dim green")
                cat_text = Text(f"{CATEGORY_ICONS.get('休憩', '')} 休憩", style="dim green")
                pri_text = Text("-", style="dim")
                min_text = Text(f"{minutes}分" if minutes else "-", style="dim")
            else:
                time_text = Text(time_str, style="bold white")

                # タスク名（サブタスクとtipsを含む）
                task_text = Text()
                cat_icon = CATEGORY_ICONS.get(category, "📌")
                task_text.append(f"{cat_icon} ", style="white")
                task_text.append(task_name, style=CATEGORY_COLORS.get(category, "white"))

                if subtasks:
                    for st in subtasks[:3]:  # 最大3つ表示
                        task_text.append(f"\n    • {st}", style="dim white")

                if tips:
                    task_text.append(f"\n    💡 {tips}", style="dim yellow")

                cat_text = Text(
                    f"{cat_icon} {category}",
                    style=CATEGORY_COLORS.get(category, "white"),
                )
                pri_icon = PRIORITY_ICONS.get(priority, "  ")
                pri_text = Text(pri_icon, style=PRIORITY_COLORS.get(priority, "white"))
                min_text = Text(
                    f"{minutes}分" if minutes else "-",
                    style="dim white",
                )

            table.add_row(time_text, task_text, cat_text, pri_text, min_text)

        console.print(table)

    def _show_tips(self, tips: list):
        """エネルギー管理アドバイスを表示"""
        tips_text = "\n".join(f"  ✨ {tip}" for tip in tips)
        console.print(
            Panel(
                tips_text,
                border_style="yellow",
                title="[bold yellow]⚡ エネルギー管理のコツ[/bold yellow]",
                padding=(0, 1),
            )
        )

    def show_loading(self, message: str = "処理中..."):
        """ローディングメッセージ（with文で使用）"""
        return console.status(f"[bold green]{message}[/bold green]")

    def print_agent(self, message: str):
        """エージェントの返答を表示"""
        console.print(f"\n[bold green]エージェント[/bold green]: {message}\n")

    def print_error(self, message: str):
        """エラーメッセージを表示"""
        console.print(f"[bold red]エラー[/bold red]: {message}")

    def print_info(self, message: str):
        """情報メッセージを表示"""
        console.print(f"[dim cyan]ℹ️  {message}[/dim cyan]")
