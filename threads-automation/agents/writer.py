#!/usr/bin/env python3
"""
エージェント③: ライター（投稿作成担当）
リサーチャーのネタとアナリストのフィードバックを元に、Threads投稿を生成する
品質スコア7.0未満・類似度0.85以上は自動棄却・書き直し
"""

import json
import sys
import logging
import random
from datetime import datetime
from pathlib import Path
from difflib import SequenceMatcher
import anthropic
import os

BASE_DIR = Path(__file__).parent.parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [writer] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "logs" / "writer.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def load_json(path: Path) -> dict | list:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict | list):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def check_kill_switch() -> bool:
    return (BASE_DIR / "data" / "KILL_SWITCH").exists()


def get_recent_patterns(posts: list[dict], n: int = 3) -> list[str]:
    """直近n件の投稿パターンを取得"""
    recent = sorted(posts, key=lambda x: x.get("created_at", ""), reverse=True)[:n]
    return [p.get("pattern_id", "") for p in recent]


def get_recent_themes(posts: list[dict], n: int = 3) -> list[str]:
    """直近n件の投稿テーマを取得"""
    recent = sorted(posts, key=lambda x: x.get("created_at", ""), reverse=True)[:n]
    return [p.get("theme_id", "") for p in recent]


def similarity(a: str, b: str) -> float:
    """2つの文字列の類似度を計算（0〜1）"""
    return SequenceMatcher(None, a, b).ratio()


def check_similarity_with_history(text: str, posts: list[dict], threshold: float = 0.85) -> bool:
    """過去100件と類似度チェック。閾値以上ならTrue（棄却）"""
    recent_100 = sorted(posts, key=lambda x: x.get("created_at", ""), reverse=True)[:100]
    for post in recent_100:
        if similarity(text, post.get("text", "")) >= threshold:
            return True
    return False


def select_pattern(patterns: list[dict], recent_patterns: list[str], instructions: dict) -> dict:
    """使用するパターンを選択（直近3件を避け、優先リストを参照）"""
    priority = instructions.get("priority_patterns", [])
    avoid = instructions.get("avoid_patterns", [])

    # 使えるパターンをフィルタリング
    available = [
        p for p in patterns
        if p["id"] not in recent_patterns and p["id"] not in avoid
    ]
    if not available:
        available = [p for p in patterns if p["id"] not in avoid]

    # 優先パターンがあればそこから選ぶ
    priority_available = [p for p in available if p["id"] in priority]
    if priority_available:
        return random.choice(priority_available)
    return random.choice(available)


def select_idea(ideas: list[dict], recent_themes: list[str], instructions: dict) -> dict | None:
    """リサーチ済みネタから未使用のものを選択"""
    avoid_themes = instructions.get("avoid_themes_temporarily", [])
    priority_themes = instructions.get("priority_themes", [])

    unused = [i for i in ideas if not i.get("used", False)]
    if not unused:
        return None

    # 直近テーマを避けて、優先テーマから選ぶ
    preferred = [
        i for i in unused
        if i.get("theme_id") not in recent_themes
        and i.get("theme_id") not in avoid_themes
        and i.get("theme_id") in priority_themes
    ]
    if preferred:
        return random.choice(preferred)

    # 次点: 直近テーマを避けるだけ
    secondary = [
        i for i in unused
        if i.get("theme_id") not in recent_themes
        and i.get("theme_id") not in avoid_themes
    ]
    if secondary:
        return random.choice(secondary)

    return random.choice(unused)


def generate_post(
    client: anthropic.Anthropic,
    idea: dict,
    pattern: dict,
    instructions: dict,
    profile: dict,
    hook_templates: dict,
    ng_words: dict
) -> dict:
    """Claudeを使って投稿を生成し、自己採点する"""
    hooks_sample = random.sample(hook_templates["hooks"], min(5, len(hook_templates["hooks"])))
    hooks_text = "\n".join([f"・{h['template']}" for h in hooks_sample])
    ng_text = ", ".join(ng_words["ng_words"])

    prompt = f"""あなたは転職系Threadsアカウントのライターです。
以下の情報を元に、Threads投稿を1本作成してください。

【アカウント情報】
口調: {profile['tone']}
ペルソナ: {json.dumps(profile['persona'], ensure_ascii=False)}
ターゲット: 20〜35歳、転職を考えている会社員

【投稿ネタ】
テーマ: {idea['theme_name']}
トピック: {idea['topic']}
キーポイント: {json.dumps(idea['key_points'], ensure_ascii=False)}

【使用する投稿パターン】
パターン名: {pattern['name']}
構成: {pattern['structure']}
例文（参考のみ）: {pattern['example']}

【アナリストからの指示】
トーン指示: {instructions.get('tone_guidance', 'なし')}
1行目の書き方: {instructions.get('hook_guidance', 'なし')}
特記事項: {instructions.get('special_instructions', 'なし')}

【1行目のフックパターン例（構造だけ参考に）】
{hooks_text}

【NGワード（絶対に使わないこと）】
{ng_text}

【制約】
- 300文字以内（Threadsの推奨文字数）
- 絵文字は1〜3個まで
- 実体験ベースの口語体
- 最後に読者への行動提案orコメント誘導を入れる
- アフィリエイトリンクは含めない（ポスターが別途挿入）

投稿本文を作成後、以下の10項目で自己採点してください（各10点満点）:
1. フックの強さ（1行目のインパクト）
2. 有益性（読者の役に立つか）
3. 具体性（抽象的でないか）
4. テンポ感（読みやすいか）
5. ペルソナ一致度（アカウントの人格に合っているか）
6. 共感性（読者の悩みに刺さるか）
7. オリジナリティ（使い古された表現でないか）
8. 行動喚起（読者を動かすか）
9. 文字数適正（長すぎず短すぎず）
10. SNS映え（Threadsで拡散されやすいか）

以下のJSON形式で出力してください:
```json
{{
  "text": "投稿本文",
  "is_thread_type": false,
  "thread_replies": [],
  "scores": {{
    "hook": 0,
    "value": 0,
    "specificity": 0,
    "tempo": 0,
    "persona": 0,
    "empathy": 0,
    "originality": 0,
    "cta": 0,
    "length": 0,
    "sns_fit": 0
  }},
  "avg_score": 0.0,
  "comment_type": "comment_induction",
  "needs_affiliate_comment": false
}}
```
comment_typeは "comment_induction"（コメント誘導型）か "none" を指定。
needs_affiliate_commentはアフィリエイトリンクをコメント欄に置くべき場合にtrueを指定。"""

    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}]
    )
    text = response.content[0].text
    start = text.find("```json")
    end = text.find("```", start + 7)
    if start != -1 and end != -1:
        result = json.loads(text[start + 7:end].strip())
    else:
        result = json.loads(text)

    # avg_scoreを再計算（AIが間違える場合があるため）
    scores = result.get("scores", {})
    if scores:
        result["avg_score"] = sum(scores.values()) / len(scores)

    return result


def run():
    if check_kill_switch():
        logger.warning("KILL_SWITCHが有効。処理を中止します。")
        sys.exit(0)

    logger.info("ライター起動")
    (BASE_DIR / "logs").mkdir(exist_ok=True)

    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        logger.error("ANTHROPIC_API_KEY が設定されていません")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    settings = load_json(BASE_DIR / "config" / "settings.json")
    profile = load_json(BASE_DIR / "knowledge" / "account_profile.json")
    patterns_data = load_json(BASE_DIR / "knowledge" / "post_patterns.json")
    hook_templates = load_json(BASE_DIR / "knowledge" / "hook_templates.json")
    ng_words = load_json(BASE_DIR / "knowledge" / "ng_words.json")
    history = load_json(BASE_DIR / "data" / "post_history.json")
    queue_data = load_json(BASE_DIR / "data" / "post_queue.json")

    # writer_instructions.jsonがなければデフォルト
    instructions_path = BASE_DIR / "data" / "writer_instructions.json"
    if instructions_path.exists():
        instructions = load_json(instructions_path)
    else:
        instructions = {
            "priority_patterns": ["assertion", "list", "expose"],
            "avoid_patterns": [],
            "priority_themes": ["interview", "job_change_prep"],
            "avoid_themes_temporarily": [],
            "tone_guidance": "共感ベースで断言を多く使う。友達に話すような口語体で。",
            "hook_guidance": "断言型または暴露型の1行目を優先。",
            "special_instructions": ""
        }

    # リサーチ済みネタを取得
    ideas_path = BASE_DIR / "data" / "research_ideas.json"
    if not ideas_path.exists():
        logger.error("research_ideas.json がありません。先にresearcher.pyを実行してください。")
        sys.exit(1)
    ideas_data = load_json(ideas_path)
    ideas = ideas_data.get("ideas", [])

    posts = history.get("posts", [])
    recent_patterns = get_recent_patterns(posts)
    recent_themes = get_recent_themes(posts)
    patterns = patterns_data["patterns"]

    posting_settings = settings["posting"]
    quality_threshold = posting_settings["quality_threshold"]
    similarity_threshold = posting_settings["similarity_threshold"]
    posts_per_batch = posting_settings["posts_per_batch"]
    max_rewrites = posting_settings["max_rewrites"]

    accepted = []
    rejected = 0
    attempts = 0
    max_attempts = posts_per_batch * (max_rewrites + 2)

    logger.info(f"投稿生成開始: 目標{posts_per_batch}本")

    while len(accepted) < posts_per_batch and attempts < max_attempts:
        attempts += 1
        idea = select_idea(ideas, recent_themes, instructions)
        if not idea:
            logger.warning("未使用のネタがありません")
            break

        pattern = select_pattern(patterns, recent_patterns, instructions)
        logger.info(f"生成中: テーマ={idea['theme_name']}, パターン={pattern['name']}")

        rewrite_count = 0
        while rewrite_count <= max_rewrites:
            try:
                result = generate_post(client, idea, pattern, instructions, profile, hook_templates, ng_words)
            except Exception as e:
                logger.warning(f"生成エラー: {e}")
                break

            avg_score = result.get("avg_score", 0)
            text = result.get("text", "")

            # 品質スコアチェック
            if avg_score < quality_threshold:
                logger.info(f"品質スコア不足 ({avg_score:.1f} < {quality_threshold}), 書き直し {rewrite_count+1}/{max_rewrites}")
                rewrite_count += 1
                continue

            # 類似度チェック
            if check_similarity_with_history(text, posts, similarity_threshold):
                logger.info(f"類似度が高すぎる投稿を棄却")
                rejected += 1
                break

            # 承認
            post_entry = {
                "id": f"post_{datetime.now().strftime('%Y%m%d%H%M%S%f')}_{len(accepted)}",
                "text": text,
                "theme_id": idea["theme_id"],
                "theme_name": idea["theme_name"],
                "pattern_id": pattern["id"],
                "pattern_name": pattern["name"],
                "avg_score": avg_score,
                "scores": result.get("scores", {}),
                "is_thread_type": result.get("is_thread_type", False),
                "thread_replies": result.get("thread_replies", []),
                "comment_type": result.get("comment_type", "none"),
                "needs_affiliate_comment": result.get("needs_affiliate_comment", False),
                "created_at": datetime.now().isoformat(),
                "status": "queued",
                "metrics": None
            }
            accepted.append(post_entry)
            recent_patterns = [pattern["id"]] + recent_patterns[:2]
            recent_themes = [idea["theme_id"]] + recent_themes[:2]

            # ネタを使用済みにマーク
            idea["used"] = True
            logger.info(f"承認: スコア={avg_score:.1f}, テーマ={idea['theme_name']}")
            break

        if rewrite_count > max_rewrites:
            rejected += 1
            logger.info(f"最大書き直し回数超過。棄却。")

    # キューに追加
    queue = queue_data.get("queue", [])
    queue.extend(accepted)
    save_json(BASE_DIR / "data" / "post_queue.json", {"queue": queue})

    # ネタの使用済み状態を更新
    save_json(ideas_path, {"ideas": ideas})

    logger.info(f"ライター完了: 承認={len(accepted)}件, 棄却={rejected}件, 試行={attempts}回")


if __name__ == "__main__":
    run()
