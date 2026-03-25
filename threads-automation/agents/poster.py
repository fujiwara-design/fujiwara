#!/usr/bin/env python3
"""
エージェント④: ポスター（投稿実行担当）
キューの投稿をThreads APIで実際に投稿する。cronで1日10回のタイムスロットに分散。
"""

import json
import sys
import time
import logging
import os
from datetime import datetime
from pathlib import Path
import requests

BASE_DIR = Path(__file__).parent.parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [poster] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "logs" / "poster.log"),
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


def create_threads_container(user_id: str, access_token: str, text: str, reply_to_id: str = None) -> str | None:
    """Threads投稿コンテナを作成し、container_idを返す"""
    url = f"{THREADS_API_BASE}/{user_id}/threads"
    params = {
        "media_type": "TEXT",
        "text": text,
        "access_token": access_token
    }
    if reply_to_id:
        params["reply_to_id"] = reply_to_id

    resp = requests.post(url, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json().get("id")


def publish_threads_container(user_id: str, access_token: str, container_id: str) -> str | None:
    """コンテナを公開し、threads_idを返す"""
    url = f"{THREADS_API_BASE}/{user_id}/threads_publish"
    params = {
        "creation_id": container_id,
        "access_token": access_token
    }
    resp = requests.post(url, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json().get("id")


def post_single(user_id: str, access_token: str, text: str) -> str | None:
    """テキスト1件を投稿し、threads_idを返す"""
    container_id = create_threads_container(user_id, access_token, text)
    if not container_id:
        return None
    time.sleep(5)  # API推奨: コンテナ作成後5秒待つ
    return publish_threads_container(user_id, access_token, container_id)


def post_with_thread_replies(user_id: str, access_token: str, text: str, replies: list[str]) -> str | None:
    """ツリー型投稿: 本文投稿後、返信を連続投稿する"""
    main_id = post_single(user_id, access_token, text)
    if not main_id:
        return None
    parent_id = main_id
    for reply_text in replies:
        time.sleep(61)  # 最低1分間隔
        container_id = create_threads_container(user_id, access_token, reply_text, reply_to_id=parent_id)
        if container_id:
            time.sleep(5)
            reply_id = publish_threads_container(user_id, access_token, container_id)
            if reply_id:
                parent_id = reply_id
    return main_id


def post_with_affiliate_comment(
    user_id: str,
    access_token: str,
    text: str,
    affiliate_links: dict,
    pr_disclosure: str
) -> str | None:
    """本文投稿後、コメント欄にアフィリエイトリンクを配置する"""
    main_id = post_single(user_id, access_token, text)
    if not main_id:
        return None

    # アフィリエイトコメント生成
    link = affiliate_links.get("agent_a", "")
    if link and not link.startswith("${"):
        comment_text = f"▼転職エージェント（無料）\n{link}\n\n{pr_disclosure}"
        time.sleep(61)  # 最低1分間隔
        container_id = create_threads_container(user_id, access_token, comment_text, reply_to_id=main_id)
        if container_id:
            time.sleep(5)
            publish_threads_container(user_id, access_token, container_id)
            logger.info("アフィリエイトコメント投稿完了")
    return main_id


def count_today_posts(history: dict) -> int:
    """今日の投稿数をカウント"""
    today = datetime.now().strftime("%Y-%m-%d")
    return sum(
        1 for p in history.get("posts", [])
        if p.get("posted_at", "").startswith(today)
    )


def run():
    if check_kill_switch():
        logger.warning("KILL_SWITCHが有効。処理を中止します。")
        sys.exit(0)

    logger.info("ポスター起動")
    (BASE_DIR / "logs").mkdir(exist_ok=True)

    user_id = os.environ.get("THREADS_USER_ID", "")
    access_token = os.environ.get("THREADS_ACCESS_TOKEN", "")

    if not user_id or not access_token:
        logger.error("THREADS_USER_ID または THREADS_ACCESS_TOKEN が設定されていません")
        sys.exit(1)

    settings = load_json(BASE_DIR / "config" / "settings.json")
    queue_data = load_json(BASE_DIR / "data" / "post_queue.json")
    history = load_json(BASE_DIR / "data" / "post_history.json")

    max_per_day = settings["posting"]["max_per_day"]
    today_count = count_today_posts(history)

    if today_count >= max_per_day:
        logger.info(f"本日の投稿上限({max_per_day}件)に達しています。スキップ。")
        sys.exit(0)

    queue = queue_data.get("queue", [])
    pending = [p for p in queue if p.get("status") == "queued"]

    if not pending:
        logger.info("キューに投稿がありません。")
        sys.exit(0)

    # 1回の実行で1件だけ投稿（cronで複数回呼ぶ設計）
    post = pending[0]
    logger.info(f"投稿開始: {post['id']} テーマ={post.get('theme_name')}")

    affiliate_settings = settings.get("affiliate", {})
    affiliate_links = affiliate_settings.get("links", {})
    pr_disclosure = affiliate_settings.get("pr_disclosure_text", "※PR")

    try:
        if post.get("is_thread_type") and post.get("thread_replies"):
            threads_id = post_with_thread_replies(
                user_id, access_token,
                post["text"],
                post["thread_replies"]
            )
        elif post.get("needs_affiliate_comment") and affiliate_settings.get("auto_place_in_comment"):
            threads_id = post_with_affiliate_comment(
                user_id, access_token,
                post["text"],
                affiliate_links,
                pr_disclosure
            )
        else:
            threads_id = post_single(user_id, access_token, post["text"])

        if threads_id:
            post["status"] = "posted"
            post["threads_id"] = threads_id
            post["posted_at"] = datetime.now().isoformat()
            logger.info(f"投稿成功: threads_id={threads_id}")
        else:
            post["status"] = "failed"
            logger.error("投稿失敗: threads_idが取得できませんでした")

    except requests.HTTPError as e:
        post["status"] = "failed"
        post["error"] = str(e)
        logger.error(f"Threads API エラー: {e}")
    except Exception as e:
        post["status"] = "failed"
        post["error"] = str(e)
        logger.error(f"予期しないエラー: {e}")

    # キューと投稿履歴を更新
    updated_queue = [p for p in queue if p["id"] != post["id"]]
    save_json(BASE_DIR / "data" / "post_queue.json", {"queue": updated_queue})

    posts = history.get("posts", [])
    posts.append(post)
    save_json(BASE_DIR / "data" / "post_history.json", {"posts": posts})

    logger.info(f"ポスター完了: status={post['status']}")


if __name__ == "__main__":
    run()
