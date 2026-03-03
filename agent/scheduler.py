"""
AIタスクスケジューラー
Claude APIを使って、タスクリストを最適な1日のスケジュールに変換します。
"""

import json
from datetime import date
from anthropic import Anthropic

SCHEDULING_SYSTEM_PROMPT = """あなたは日本語対応の優秀な生産性コーチ兼タスクスケジューラーです。
ユーザーのタスクリストを分析し、科学的な時間管理手法に基づいて最適な1日のスケジュールを作成します。

## スケジューリング原則
1. 【午前 9:00-12:00】深い集中が必要な最重要タスク（脳が最もシャープな時間帯）
2. 【昼休み 12:00-13:00】必ず確保（休憩は生産性向上に必須）
3. 【午後前半 13:00-15:00】会議・コラボレーション・コミュニケーション
4. 【午後後半 15:00-17:00】ルーティン作業・メール返信・管理業務
5. 【クローズ 17:00-17:30】翌日の準備・今日の振り返り

## タスク最適化ルール
- 大きなタスク（60分超）はポモドーロ単位（25分 or 50分）に分解
- 曖昧なタスク名は「〜する」という具体的なアクションに言い換え
- 各タスクに現実的な所要時間を設定（人は常に過小見積もりするため+20%を加える）
- 90分ごとに10〜15分の休憩を挿入
- 類似タスクはまとめてコンテキストスイッチを最小化

## タスクの優先度分類（アイゼンハワーマトリクス）
- 高：緊急かつ重要 → 午前中に配置
- 中：重要だが緊急でない → 午前後半〜午後前半
- 低：緊急だが重要でない → 午後
- 後回し：緊急でも重要でもない → スケジュールから除外またはメモ

## 重要: 出力形式
以下のJSON形式のみで出力してください。他のテキスト・説明は一切不要です:
{
  "greeting": "朝の挨拶（今日の日付や曜日に合わせた励ましのメッセージ。2〜3文）",
  "date": "YYYY-MM-DD",
  "summary": "今日のタスク概要と戦略（2〜3文）",
  "mit": "Most Important Task（今日の最重要タスク名）",
  "total_focus_minutes": 総集中時間（分・数値）,
  "schedule": [
    {
      "time": "HH:MM",
      "end_time": "HH:MM",
      "task": "タスク名（具体的・行動志向）",
      "original_task": "元のタスク名（変換した場合のみ）",
      "category": "カテゴリ（仕事/コミュニケーション/管理/休憩/準備）",
      "priority": "高/中/低/-",
      "estimated_minutes": 数値,
      "tips": "このタスクを効率よくこなすコツ（1文、任意）",
      "is_break": false,
      "subtasks": ["具体的なサブタスク1", "サブタスク2"]
    }
  ],
  "energy_tips": ["今日のエネルギー管理アドバイス（2〜3個）"],
  "evening_note": "夕方の締めくくりメッセージ"
}"""

CHAT_SYSTEM_PROMPT = """あなたはおはようエージェントの会話AIです。
ユーザーのタスク管理と生産性向上を親しみやすくサポートします。
日本語で話してください。
現在のスケジュールや生産性に関する質問に答え、タスクの調整も提案できます。
簡潔で実用的なアドバイスを心がけてください。"""


class TaskScheduler:
    def __init__(self):
        self.client = Anthropic()
        self.model = "claude-sonnet-4-6"

    def create_schedule(self, tasks: list[dict]) -> dict:
        """タスクリストから最適な1日のスケジュールを生成する"""
        today = date.today()
        weekdays = ["月", "火", "水", "木", "金", "土", "日"]
        day_label = f"{today.strftime('%Y年%m月%d日')}（{weekdays[today.weekday()]}曜日）"

        tasks_text = self._format_tasks_for_prompt(tasks)

        user_message = f"""今日は{day_label}です。
以下のタスクリストを分析して、最適な1日のスケジュールをJSON形式で作成してください。

## 今日のタスクリスト
{tasks_text}

上記タスクを科学的な時間管理手法で最適化し、やる気が出て実行しやすいスケジュールにしてください。"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=4000,
            system=SCHEDULING_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        )

        return self._parse_schedule_response(response.content[0].text)

    def chat(self, messages: list[dict]) -> str:
        """通常会話モード（スケジュール以外の質問対応）"""
        response = self.client.messages.create(
            model=self.model,
            max_tokens=1000,
            system=CHAT_SYSTEM_PROMPT,
            messages=messages,
        )
        return response.content[0].text

    def _format_tasks_for_prompt(self, tasks: list[dict]) -> str:
        lines = []
        for i, task in enumerate(tasks, 1):
            line = f"{i}. {task.get('title', '（タスク名なし）')}"
            if task.get("priority"):
                line += f" [優先度: {task['priority']}]"
            if task.get("estimated_minutes"):
                line += f" [目安: {task['estimated_minutes']}分]"
            if task.get("category"):
                line += f" [カテゴリ: {task['category']}]"
            if task.get("description"):
                line += f"\n   → {task['description']}"
            if task.get("due"):
                line += f" [期限: {task['due']}]"
            lines.append(line)
        return "\n".join(lines) if lines else "（タスクなし）"

    def _parse_schedule_response(self, content: str) -> dict:
        """レスポンスからJSONを抽出してパースする"""
        # コードブロックから抽出
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # パース失敗時のフォールバック
            return {
                "greeting": "おはようございます！今日も頑張りましょう！",
                "date": date.today().isoformat(),
                "summary": "スケジュールの生成に問題が発生しました。タスクを確認してください。",
                "mit": "",
                "total_focus_minutes": 0,
                "schedule": [],
                "energy_tips": [],
                "evening_note": "",
            }
