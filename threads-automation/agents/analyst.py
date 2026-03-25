#!/usr/bin/env python3
"""
エージェント②: アナリスト（投稿パフォーマンス分析担当）
過去投稿データを分析し、ライターへの指示書を生成する
"""

import json
import sys
import logging
from datetime import datetime
from pathlib import Path
from collections import defaultdict
import anthropic
import os

BASE_DIR = Path(__file__).parent.parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [analyst] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "logs" / "analyst.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def check_kill_switch() -> bool:
    return (BASE_DIR / "data" / "KILL_SWITCH").exists()


def calculate_engagement_score(post: dict) -> float:
    """エンゲージメントスコアを計算（閲覧数・いいね・リプライの重み付け合計）"""
    metrics = post.get("metrics", {})
    views = metrics.get("views", 0)
    likes = metrics.get("likes", 0)
    replies = metrics.get("replies", 0)
    if views == 0:
        return 0.0
    return (likes * 3 + replies * 5) / max(views, 1) * 1000


def analyze_performance(posts: list[dict]) -> dict:
    """投稿パフォーマンスを集計分析する"""
    pattern_stats = defaultdict(lambda: {"count": 0, "total_score": 0.0, "posts": []})
    theme_stats = defaultdict(lambda: {"count": 0, "total_score": 0.0, "posts": []})
    high_performers = []
    low_performers = []

    for post in posts:
        if not post.get("metrics"):
            continue
        score = calculate_engagement_score(post)
        pattern = post.get("pattern_id", "unknown")
        theme = post.get("theme_id", "unknown")

        pattern_stats[pattern]["count"] += 1
        pattern_stats[pattern]["total_score"] += score
        theme_stats[theme]["count"] += 1
        theme_stats[theme]["total_score"] += score

        if score > 5.0:
            high_performers.append({"text": post.get("text", "")[:100], "score": score, "pattern": pattern, "theme": theme})
        elif score < 1.0 and post.get("metrics", {}).get("views", 0) > 100:
            low_performers.append({"text": post.get("text", "")[:100], "score": score, "pattern": pattern, "theme": theme})

    # 平均スコア計算
    pattern_avg = {
        p: {"avg_score": s["total_score"] / s["count"], "count": s["count"]}
        for p, s in pattern_stats.items() if s["count"] > 0
    }
    theme_avg = {
        t: {"avg_score": s["total_score"] / s["count"], "count": s["count"]}
        for t, s in theme_stats.items() if s["count"] > 0
    }

    return {
        "pattern_avg": pattern_avg,
        "theme_avg": theme_avg,
        "high_performers": sorted(high_performers, key=lambda x: x["score"], reverse=True)[:5],
        "low_performers": sorted(low_performers, key=lambda x: x["score"])[:5]
    }


def generate_writer_instructions(client: anthropic.Anthropic, analysis: dict, profile: dict) -> dict:
    """分析結果をもとにライターへの指示書を生成する"""
    best_patterns = sorted(
        analysis["pattern_avg"].items(),
        key=lambda x: x[1]["avg_score"],
        reverse=True
    )[:5]
    worst_patterns = sorted(
        analysis["pattern_avg"].items(),
        key=lambda x: x[1]["avg_score"]
    )[:3]

    best_themes = sorted(
        analysis["theme_avg"].items(),
        key=lambda x: x[1]["avg_score"],
        reverse=True
    )[:3]
    avoid_themes = sorted(
        analysis["theme_avg"].items(),
        key=lambda x: x[1]["avg_score"]
    )[:2]

    prompt = f"""あなたは転職系Threadsアカウントのコンテンツアナリストです。
以下の分析データを元に、次の投稿バッチに向けたライターへの指示書を作成してください。

【パフォーマンスが良いパターン】
{json.dumps(best_patterns, ensure_ascii=False)}

【パフォーマンスが悪いパターン】
{json.dumps(worst_patterns, ensure_ascii=False)}

【伸びているテーマ】
{json.dumps(best_themes, ensure_ascii=False)}

【避けるべきテーマ】
{json.dumps(avoid_themes, ensure_ascii=False)}

【高パフォーマンス投稿の例】
{json.dumps(analysis['high_performers'], ensure_ascii=False)}

【低パフォーマンス投稿の例】
{json.dumps(analysis['low_performers'], ensure_ascii=False)}

以下のJSON形式で指示書を作成してください:
```json
{{
  "priority_patterns": ["使うべきパターンID", ...],
  "avoid_patterns": ["避けるべきパターンID", ...],
  "priority_themes": ["優先テーマID", ...],
  "avoid_themes_temporarily": ["一時的に避けるテーマID", ...],
  "tone_guidance": "今の読者反応を踏まえたトーン指示",
  "hook_guidance": "1行目の書き方指示",
  "special_instructions": "その他特記事項",
  "generated_at": "{datetime.now().isoformat()}"
}}
```"""

    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}]
    )
    text = response.content[0].text
    start = text.find("```json")
    end = text.find("```", start + 7)
    if start != -1 and end != -1:
        return json.loads(text[start + 7:end].strip())
    return json.loads(text)


def update_analytics(analytics: dict, analysis: dict, posts: list[dict]):
    """analyticsファイルを更新する"""
    analytics["summary"]["total_posts"] = len(posts)
    analytics["summary"]["total_views"] = sum(
        p.get("metrics", {}).get("views", 0) for p in posts
    )
    analytics["summary"]["total_likes"] = sum(
        p.get("metrics", {}).get("likes", 0) for p in posts
    )
    analytics["summary"]["total_replies"] = sum(
        p.get("metrics", {}).get("replies", 0) for p in posts
    )

    if posts:
        analytics["summary"]["avg_views_per_post"] = (
            analytics["summary"]["total_views"] // len(posts)
        )

    analytics["pattern_performance"] = analysis["pattern_avg"]
    analytics["theme_performance"] = {
        t: {"post_count": v["count"], "avg_score": v["avg_score"]}
        for t, v in analysis["theme_avg"].items()
    }
    analytics["analyst_notes"].append({
        "date": datetime.now().isoformat(),
        "note": f"分析実行: 投稿{len(posts)}件, 高パフォーマンス{len(analysis['high_performers'])}件"
    })
    analytics["analyst_notes"] = analytics["analyst_notes"][-50:]  # 50件まで保持


def run():
    if check_kill_switch():
        logger.warning("KILL_SWITCHが有効。処理を中止します。")
        sys.exit(0)

    logger.info("アナリスト起動")
    (BASE_DIR / "logs").mkdir(exist_ok=True)

    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        logger.error("ANTHROPIC_API_KEY が設定されていません")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    history = load_json(BASE_DIR / "data" / "post_history.json")
    analytics = load_json(BASE_DIR / "data" / "analytics.json")
    profile = load_json(BASE_DIR / "knowledge" / "account_profile.json")

    posts = history.get("posts", [])
    measured_posts = [p for p in posts if p.get("metrics")]

    if len(measured_posts) < 5:
        logger.info(f"分析に十分なデータがありません（{len(measured_posts)}件）。最低5件必要。")
        # データ不足でもデフォルト指示書を生成
        instructions = {
            "priority_patterns": ["assertion", "list", "expose"],
            "avoid_patterns": [],
            "priority_themes": ["interview", "job_change_prep"],
            "avoid_themes_temporarily": [],
            "tone_guidance": "共感ベースで、断言を多く使う。友達に話すような口語体で。",
            "hook_guidance": "断言型または暴露型の1行目を優先。具体的な数字を入れると効果的。",
            "special_instructions": "初期フェーズ。まず多様なパターンでテストし、データを集める。",
            "generated_at": datetime.now().isoformat()
        }
    else:
        logger.info(f"分析開始: {len(measured_posts)}件の測定済み投稿")
        analysis = analyze_performance(measured_posts)
        update_analytics(analytics, analysis, posts)
        save_json(BASE_DIR / "data" / "analytics.json", analytics)
        logger.info("analyticsファイル更新完了")

        instructions = generate_writer_instructions(client, analysis, profile)
        logger.info("ライター指示書生成完了")

    save_json(BASE_DIR / "data" / "writer_instructions.json", instructions)
    logger.info("アナリスト完了")


if __name__ == "__main__":
    run()
