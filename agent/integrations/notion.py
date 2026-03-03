"""
Notion API連携モジュール
NotionデータベースからタスクをフェッチしてAgent用の形式に変換します。

セットアップ:
1. https://www.notion.so/my-integrations でインテグレーションを作成
2. 対象データベースをそのインテグレーションと共有
3. .envにNOTION_API_KEYとNOTION_DATABASE_IDを設定

データベースの対応プロパティ（任意）:
- タイトル列: タスク名（必須）
- Status / ステータス: チェックボックス or セレクト
- Priority / 優先度: セレクト (高/中/低)
- Date / 日付 / 期限: 日付プロパティ
- Time / 時間 / 所要時間: 数値（分単位）
- Category / カテゴリ: セレクト
- Notes / メモ: テキスト
"""

import os
from datetime import date, datetime
from typing import Optional


def _get_client():
    """notion-clientをインポートしてクライアントを返す（遅延インポート）"""
    try:
        from notion_client import Client

        api_key = os.getenv("NOTION_API_KEY")
        if not api_key:
            raise ValueError("NOTION_API_KEY が設定されていません")
        return Client(auth=api_key)
    except ImportError:
        raise ImportError("notion-client がインストールされていません。pip install notion-client を実行してください")


class NotionClient:
    def __init__(self):
        self.database_id = os.getenv("NOTION_DATABASE_ID")
        if not self.database_id:
            raise ValueError("NOTION_DATABASE_ID が設定されていません")
        self._client = _get_client()

    def fetch_today_tasks(self) -> list[dict]:
        """今日のタスクをNotionデータベースから取得する"""
        today = date.today().isoformat()

        # フィルター: 今日の日付 OR チェックボックスが未完了
        filter_params = self._build_filter(today)

        try:
            response = self._client.databases.query(
                database_id=self.database_id,
                filter=filter_params,
                sorts=[
                    {"property": "Priority", "direction": "ascending"},
                    {"timestamp": "created_time", "direction": "ascending"},
                ],
            )
        except Exception:
            # フィルターが効かない場合は全件取得を試みる
            try:
                response = self._client.databases.query(database_id=self.database_id)
            except Exception as e:
                raise RuntimeError(f"Notionからのタスク取得に失敗しました: {e}")

        tasks = []
        for page in response.get("results", []):
            task = self._parse_page(page)
            if task:
                tasks.append(task)

        return tasks

    def _build_filter(self, today: str) -> dict:
        """Notionクエリフィルターを構築する"""
        return {
            "or": [
                # 今日が期限のタスク
                {"property": "Date", "date": {"equals": today}},
                {"property": "日付", "date": {"equals": today}},
                {"property": "期限", "date": {"equals": today}},
                # 未完了タスク（チェックボックス）
                {"property": "Done", "checkbox": {"equals": False}},
                {"property": "完了", "checkbox": {"equals": False}},
                {"property": "チェック", "checkbox": {"equals": False}},
            ]
        }

    def _parse_page(self, page: dict) -> Optional[dict]:
        """NotionページをAgent用タスク辞書に変換する"""
        props = page.get("properties", {})

        # タイトル取得（複数の一般的なプロパティ名に対応）
        title = self._extract_title(props)
        if not title:
            return None

        task = {
            "title": title,
            "notion_id": page.get("id"),
            "url": page.get("url"),
        }

        # 優先度
        priority = self._extract_select(props, ["Priority", "優先度", "priority"])
        if priority:
            task["priority"] = self._normalize_priority(priority)

        # 所要時間（分）
        time_min = self._extract_number(props, ["Time", "時間", "所要時間", "Minutes", "minutes"])
        if time_min:
            task["estimated_minutes"] = int(time_min)

        # カテゴリ
        category = self._extract_select(props, ["Category", "カテゴリ", "Type", "タイプ"])
        if category:
            task["category"] = category

        # 説明・メモ
        description = self._extract_rich_text(props, ["Notes", "メモ", "Description", "説明", "Note"])
        if description:
            task["description"] = description

        # 期限
        due = self._extract_date(props, ["Date", "日付", "期限", "Due", "Due Date"])
        if due:
            task["due"] = due

        # ステータス確認（完了済みはスキップ）
        if self._is_completed(props):
            return None

        return task

    def _extract_title(self, props: dict) -> Optional[str]:
        """タイトルプロパティを抽出する"""
        for key, value in props.items():
            if value.get("type") == "title":
                title_parts = value.get("title", [])
                if title_parts:
                    return "".join(t.get("plain_text", "") for t in title_parts).strip()
        return None

    def _extract_select(self, props: dict, keys: list[str]) -> Optional[str]:
        """セレクトプロパティを抽出する"""
        for key in keys:
            if key in props:
                prop = props[key]
                if prop.get("type") == "select" and prop.get("select"):
                    return prop["select"].get("name")
                if prop.get("type") == "status" and prop.get("status"):
                    return prop["status"].get("name")
        return None

    def _extract_number(self, props: dict, keys: list[str]) -> Optional[float]:
        """数値プロパティを抽出する"""
        for key in keys:
            if key in props:
                prop = props[key]
                if prop.get("type") == "number" and prop.get("number") is not None:
                    return prop["number"]
        return None

    def _extract_rich_text(self, props: dict, keys: list[str]) -> Optional[str]:
        """テキストプロパティを抽出する"""
        for key in keys:
            if key in props:
                prop = props[key]
                if prop.get("type") == "rich_text":
                    text_parts = prop.get("rich_text", [])
                    if text_parts:
                        return "".join(t.get("plain_text", "") for t in text_parts).strip()
        return None

    def _extract_date(self, props: dict, keys: list[str]) -> Optional[str]:
        """日付プロパティを抽出する"""
        for key in keys:
            if key in props:
                prop = props[key]
                if prop.get("type") == "date" and prop.get("date"):
                    return prop["date"].get("start")
        return None

    def _is_completed(self, props: dict) -> bool:
        """タスクが完了済みかどうかを判定する"""
        completed_keys = ["Done", "完了", "チェック", "Completed", "finished"]
        for key in completed_keys:
            if key in props:
                prop = props[key]
                if prop.get("type") == "checkbox":
                    return prop.get("checkbox", False)
        return False

    def _normalize_priority(self, priority_str: str) -> str:
        """優先度を高/中/低に正規化する"""
        priority_str = priority_str.lower().strip()
        if priority_str in ["高", "high", "urgent", "critical", "1"]:
            return "高"
        if priority_str in ["中", "medium", "normal", "2"]:
            return "中"
        if priority_str in ["低", "low", "3"]:
            return "低"
        return priority_str
