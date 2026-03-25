#!/usr/bin/env python3
"""
エージェント⑤: フェッチャー（データ取得担当）
投稿から24時間後にThreads APIからメトリクスを取得し、post_historyに追記する
"""

import json
import sys
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
import requests

BASE_DIR = Path(__file__).parent.parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [fetcher] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "logs" / "fetcher.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

THREADS_API_BASE = "https://graph.threads.net/v1.0"


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def check_kill_switch() -> bool:
    return (BASE_DIR / "data" / "KILL_SWITCH").exists()


def fetch_post_metrics(threads_id: str, access_token: str) -> dict | None:
    """Threads APIから投稿のメトリクスを取得"""
    url = f"{THREADS_API_BASE}/{threads_id}/insights"
    params = {
        "metric": "views,likes,replies,reposts,quotes",
        "access_token": access_token
    }
    try:
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json().get("data", [])
        metrics = {}
        for item in data:
            metrics[item["name"]] = item.get("values", [{}])[0].get("value", 0)
        return metrics
    except Exception as e:
        logger.warning(f"メトリクス取得失敗 ({threads_id}): {e}")
        return None


def run():
    if check_kill_switch():
        logger.warning("KILL_SWITCHが有効。処理を中止します。")
        sys.exit(0)

    logger.info("フェッチャー起動")
    (BASE_DIR / "logs").mkdir(exist_ok=True)

    access_token = os.environ.get("THREADS_ACCESS_TOKEN", "")
    if not access_token:
        logger.error("THREADS_ACCESS_TOKEN が設定されていません")
        sys.exit(1)

    history = load_json(BASE_DIR / "data" / "post_history.json")
    posts = history.get("posts", [])

    now = datetime.now()
    cutoff = now - timedelta(hours=24)
    updated = 0

    for post in posts:
        # 投稿済みかつメトリクス未取得かつ24時間以上経過したもの
        if post.get("status") != "posted":
            continue
        if post.get("metrics") is not None:
            continue

        posted_at_str = post.get("posted_at", "")
        if not posted_at_str:
            continue

        posted_at = datetime.fromisoformat(posted_at_str)
        if posted_at > cutoff:
            continue  # まだ24時間経っていない

        threads_id = post.get("threads_id", "")
        if not threads_id:
            continue

        logger.info(f"メトリクス取得: {threads_id} (投稿日時: {posted_at_str})")
        metrics = fetch_post_metrics(threads_id, access_token)
        if metrics:
            post["metrics"] = metrics
            post["metrics_fetched_at"] = now.isoformat()
            updated += 1
            logger.info(f"取得成功: views={metrics.get('views', 0)}, likes={metrics.get('likes', 0)}, replies={metrics.get('replies', 0)}")

    save_json(BASE_DIR / "data" / "post_history.json", {"posts": posts})
    logger.info(f"フェッチャー完了: {updated}件のメトリクスを更新")


if __name__ == "__main__":
    run()
