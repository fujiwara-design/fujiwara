#!/usr/bin/env python3
"""
エージェント⑥: スーパーバイザー（監視・異常検知担当）
エラー検知、投稿スケジュール確認、緊急停止機能を管理する
"""

import json
import sys
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [supervisor] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "logs" / "supervisor.log"),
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


def activate_kill_switch(reason: str):
    """緊急停止スイッチを有効にする"""
    kill_file = BASE_DIR / "data" / "KILL_SWITCH"
    kill_file.write_text(f"ACTIVATED: {datetime.now().isoformat()}\nReason: {reason}")
    logger.critical(f"KILL_SWITCH 発動: {reason}")


def check_recent_errors(logs_dir: Path, max_consecutive: int = 3) -> dict:
    """各エージェントのログから連続エラーを検出する"""
    agents = ["poster", "writer", "researcher", "analyst", "fetcher"]
    error_report = {}
    for agent in agents:
        log_file = logs_dir / f"{agent}.log"
        if not log_file.exists():
            continue
        lines = log_file.read_text(encoding="utf-8").splitlines()
        recent_lines = lines[-50:]  # 直近50行
        consecutive_errors = 0
        for line in reversed(recent_lines):
            if "ERROR" in line or "エラー" in line:
                consecutive_errors += 1
            elif "完了" in line or "成功" in line:
                break
        if consecutive_errors >= max_consecutive:
            error_report[agent] = consecutive_errors
    return error_report


def check_posting_schedule(history: dict, settings: dict) -> dict:
    """今日の投稿スケジュールを確認する"""
    today = datetime.now().strftime("%Y-%m-%d")
    max_per_day = settings["posting"]["max_per_day"]
    today_posts = [
        p for p in history.get("posts", [])
        if p.get("posted_at", "").startswith(today) and p.get("status") == "posted"
    ]
    failed_today = [
        p for p in history.get("posts", [])
        if p.get("posted_at", "").startswith(today) and p.get("status") == "failed"
    ]
    queue_data = load_json(BASE_DIR / "data" / "post_queue.json")
    queued = len([p for p in queue_data.get("queue", []) if p.get("status") == "queued"])

    return {
        "date": today,
        "posted_today": len(today_posts),
        "failed_today": len(failed_today),
        "queued": queued,
        "remaining_slots": max(0, max_per_day - len(today_posts))
    }


def check_queue_health(queue_data: dict) -> dict:
    """キューの健全性を確認する"""
    queue = queue_data.get("queue", [])
    queued = [p for p in queue if p.get("status") == "queued"]
    return {
        "total_in_queue": len(queue),
        "queued": len(queued),
        "is_empty": len(queued) == 0
    }


def generate_status_report(
    error_report: dict,
    schedule_status: dict,
    queue_health: dict
) -> dict:
    """スタータスレポートを生成する"""
    warnings = []
    critical = []

    if error_report:
        for agent, count in error_report.items():
            msg = f"{agent}で連続{count}件のエラー"
            critical.append(msg)

    if schedule_status["failed_today"] >= 3:
        warnings.append(f"本日{schedule_status['failed_today']}件の投稿が失敗しています")

    if queue_health["is_empty"]:
        warnings.append("キューが空です。writerを実行してください。")

    if schedule_status["queued"] == 0 and schedule_status["remaining_slots"] > 0:
        warnings.append(f"本日残り{schedule_status['remaining_slots']}スロットありますがキューが空です")

    return {
        "generated_at": datetime.now().isoformat(),
        "status": "CRITICAL" if critical else ("WARNING" if warnings else "OK"),
        "critical_issues": critical,
        "warnings": warnings,
        "schedule": schedule_status,
        "queue": queue_health,
        "errors": error_report
    }


def run():
    logger.info("スーパーバイザー起動")
    (BASE_DIR / "logs").mkdir(exist_ok=True)

    settings = load_json(BASE_DIR / "config" / "settings.json")
    history = load_json(BASE_DIR / "data" / "post_history.json")
    queue_data = load_json(BASE_DIR / "data" / "post_queue.json")

    max_consecutive_errors = settings["safety"]["max_consecutive_errors"]

    # エラーチェック
    error_report = check_recent_errors(BASE_DIR / "logs", max_consecutive_errors)

    # スケジュール確認
    schedule_status = check_posting_schedule(history, settings)

    # キュー健全性確認
    queue_health = check_queue_health(queue_data)

    # レポート生成
    report = generate_status_report(error_report, schedule_status, queue_health)

    # レポート保存
    report_path = BASE_DIR / "data" / "supervisor_report.json"
    save_json(report_path, report)

    logger.info(f"ステータス: {report['status']}")

    if report["critical_issues"]:
        for issue in report["critical_issues"]:
            logger.critical(issue)
        # 連続エラーがあればKILL_SWITCHを発動
        if error_report:
            activate_kill_switch(f"連続エラー検出: {list(error_report.keys())}")
            sys.exit(1)

    for warning in report["warnings"]:
        logger.warning(warning)

    # KILL_SWITCHの状態を確認・報告
    if check_kill_switch():
        logger.warning("KILL_SWITCHが有効です。手動で解除してください: rm data/KILL_SWITCH")

    logger.info(f"本日投稿: {schedule_status['posted_today']}件, キュー: {queue_health['queued']}件, 残スロット: {schedule_status['remaining_slots']}件")
    logger.info("スーパーバイザー完了")


if __name__ == "__main__":
    run()
