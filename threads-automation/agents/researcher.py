#!/usr/bin/env python3
"""
エージェント①: リサーチャー（ネタ収集担当）
YouTubeやXから転職系の最新ネタを自動収集し、theme_treeの不足テーマを補充する
"""

import json
import os
import sys
import logging
from datetime import datetime, timedelta
from pathlib import Path
import anthropic
import requests

BASE_DIR = Path(__file__).parent.parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [researcher] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "logs" / "researcher.log"),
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
    kill_file = BASE_DIR / "data" / "KILL_SWITCH"
    return kill_file.exists()


def get_theme_gaps(theme_tree: dict, analytics: dict) -> list[dict]:
    """テーマツリーを見て、ネタが不足しているテーマを特定する"""
    theme_perf = analytics.get("theme_performance", {})
    gaps = []
    for theme in theme_tree["themes"]:
        theme_id = theme["id"]
        post_count = theme_perf.get(theme_id, {}).get("post_count", 0)
        target = max(3, int(10 * theme["weight"]))
        if post_count < target:
            gaps.append({
                "theme_id": theme_id,
                "theme_name": theme["name"],
                "subtopics": theme["subtopics"],
                "shortage": target - post_count
            })
    # 不足量が多い順にソート
    gaps.sort(key=lambda x: x["shortage"], reverse=True)
    return gaps


def search_youtube_transcripts(keywords: list[str], api_key: str) -> list[dict]:
    """YouTubeで動画を検索し、タイトル・説明文を取得する"""
    results = []
    search_url = "https://www.googleapis.com/youtube/v3/search"
    for keyword in keywords[:3]:  # API消費を抑えるため3キーワードまで
        params = {
            "part": "snippet",
            "q": keyword + " 転職",
            "type": "video",
            "maxResults": 5,
            "order": "viewCount",
            "regionCode": "JP",
            "relevanceLanguage": "ja",
            "key": api_key
        }
        try:
            resp = requests.get(search_url, params=params, timeout=10)
            resp.raise_for_status()
            items = resp.json().get("items", [])
            for item in items:
                snippet = item["snippet"]
                results.append({
                    "title": snippet["title"],
                    "description": snippet["description"][:500],
                    "channel": snippet["channelTitle"],
                    "keyword": keyword
                })
        except Exception as e:
            logger.warning(f"YouTube検索エラー ({keyword}): {e}")
    return results


def extract_ideas_with_claude(
    client: anthropic.Anthropic,
    theme_gaps: list[dict],
    youtube_data: list[dict],
    profile: dict
) -> list[dict]:
    """Claudeを使ってネタを整理・抽出する"""
    theme_summary = "\n".join([
        f"- {g['theme_name']} (不足: {g['shortage']}件)"
        for g in theme_gaps[:5]
    ])
    youtube_summary = "\n".join([
        f"・[{item['keyword']}] {item['title']}: {item['description'][:200]}"
        for item in youtube_data[:10]
    ])

    prompt = f"""あなたは転職系SNSアカウントのコンテンツリサーチャーです。

【アカウント情報】
ジャンル: {profile['genre']}
ターゲット: {json.dumps(profile['target_audience']['situation'], ensure_ascii=False)}

【ネタが不足しているテーマ】
{theme_summary}

【YouTubeから収集した情報】
{youtube_summary}

上記の情報を元に、Threadsに投稿できる転職系ネタを10個抽出してください。
各ネタは以下のJSON形式で出力してください:

```json
[
  {{
    "theme_id": "テーマID（theme_treeのidを使用）",
    "theme_name": "テーマ名",
    "topic": "投稿のトピック（1行）",
    "key_points": ["ポイント1", "ポイント2", "ポイント3"],
    "hook_idea": "1行目のアイデア",
    "source": "YouTubeタイトルor独自アイデア"
  }}
]
```

転職系アカウントのターゲット読者（20〜35歳、転職を考えている会社員）に刺さる内容にしてください。"""

    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}]
    )
    text = response.content[0].text
    # JSON部分を抽出
    start = text.find("```json")
    end = text.find("```", start + 7)
    if start != -1 and end != -1:
        json_str = text[start + 7:end].strip()
        return json.loads(json_str)
    # フォールバック: 直接パース試行
    return json.loads(text)


def save_research_results(ideas: list[dict]):
    """リサーチ結果をpost_historyの未投稿ネタとして保存"""
    ideas_path = BASE_DIR / "data" / "research_ideas.json"
    existing = []
    if ideas_path.exists():
        existing = load_json(ideas_path).get("ideas", [])

    now = datetime.now().isoformat()
    for idea in ideas:
        idea["researched_at"] = now
        idea["used"] = False

    existing.extend(ideas)
    # 最新200件だけ保持
    existing = existing[-200:]
    save_json(ideas_path, {"ideas": existing})
    logger.info(f"リサーチ結果を保存: {len(ideas)}件 (合計: {len(existing)}件)")


def run():
    if check_kill_switch():
        logger.warning("KILL_SWITCHが有効。処理を中止します。")
        sys.exit(0)

    logger.info("リサーチャー起動")
    (BASE_DIR / "logs").mkdir(exist_ok=True)

    settings = load_json(BASE_DIR / "config" / "settings.json")
    theme_tree = load_json(BASE_DIR / "knowledge" / "theme_tree.json")
    analytics = load_json(BASE_DIR / "data" / "analytics.json")
    profile = load_json(BASE_DIR / "knowledge" / "account_profile.json")

    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    youtube_api_key = os.environ.get("YOUTUBE_API_KEY", "")

    if not api_key:
        logger.error("ANTHROPIC_API_KEY が設定されていません")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # テーマギャップを分析
    theme_gaps = get_theme_gaps(theme_tree, analytics)
    logger.info(f"不足テーマ: {[g['theme_name'] for g in theme_gaps[:5]]}")

    # YouTubeからネタ収集
    keywords = []
    for gap in theme_gaps[:3]:
        for sub in gap["subtopics"][:2]:
            keywords.extend(sub["keywords"][:2])

    youtube_data = []
    if youtube_api_key:
        youtube_data = search_youtube_transcripts(keywords, youtube_api_key)
        logger.info(f"YouTube検索結果: {len(youtube_data)}件")
    else:
        logger.warning("YOUTUBE_API_KEY未設定。YouTube検索をスキップ。")

    # Claudeでネタ抽出
    ideas = extract_ideas_with_claude(client, theme_gaps, youtube_data, profile)
    logger.info(f"ネタ抽出完了: {len(ideas)}件")

    # 保存
    save_research_results(ideas)
    logger.info("リサーチャー完了")


if __name__ == "__main__":
    run()
