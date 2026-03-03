"""
デモ用サンプルタスクデータ
Notion/Google Tasks未設定時にデモモードで使用します。
"""


def get_demo_tasks() -> list[dict]:
    """デモ用タスクリストを返す（実際の業務に近いリアルなサンプル）"""
    return [
        {
            "title": "週次レポートの作成",
            "priority": "高",
            "estimated_minutes": 90,
            "category": "仕事",
            "description": "先週のKPI集計・分析・スライド作成。マネージャーへ15時までに送付",
        },
        {
            "title": "Aさんへのメール返信（提案書フィードバック）",
            "priority": "高",
            "estimated_minutes": 20,
            "category": "コミュニケーション",
        },
        {
            "title": "新機能の設計ドキュメント作成",
            "priority": "中",
            "estimated_minutes": 120,
            "category": "仕事",
            "description": "ユーザー認証機能のAPIスペック・DB設計書",
        },
        {
            "title": "チームMTG（11:00〜）",
            "priority": "高",
            "estimated_minutes": 60,
            "category": "コミュニケーション",
        },
        {
            "title": "GitHubのPRレビュー（3件）",
            "priority": "中",
            "estimated_minutes": 45,
            "category": "仕事",
        },
        {
            "title": "Slack通知の整理・返信",
            "priority": "低",
            "estimated_minutes": 30,
            "category": "コミュニケーション",
        },
        {
            "title": "来月のスプリント計画書たたき台作成",
            "priority": "中",
            "estimated_minutes": 60,
            "category": "仕事",
            "description": "バックログの優先度整理・ストーリーポイント見積もり",
        },
        {
            "title": "経費精算の申請",
            "priority": "低",
            "estimated_minutes": 15,
            "category": "管理",
        },
    ]
