"""段2: raw層(JSONB) → staging層へ整形・チャンク化(冪等)。

raw_review_sheets の各行から、検索に必要な項目を抽出・正規化し、
「1事業=1チャンク」のテキストを作って staging_chunks にUPSERTする。

段1と同じ冪等設計:
  - チャンク本文のSHA256(content_hash)で変更検知。
  - 中身が同じチャンクは更新しない(unchanged)。
  - rawで内容が変わった事業だけが、ここでも updated になる(差分のみ再整形)。
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter

from sqlalchemy import text

from db import get_engine
from ddl import apply_ddl_file

# チャンク本文に使うraw payload上の列名。
NAME_FIELD = "事業名"
PURPOSE_FIELD = "事業の目的"
SUMMARY_FIELD = "事業の概要"
MINISTRY_FIELD = "担当府省庁"

# raw層の全件を読む(payloadはJSONB)。
SELECT_RAW_SQL = text(
    "SELECT natural_key, payload FROM raw_review_sheets ORDER BY natural_key"
)

# staging へのUPSERT。段1と同じ「内容が変わったときだけ更新」パターン。
UPSERT_SQL = text(
    """
    INSERT INTO staging_chunks
        (chunk_key, natural_key, chunk_index, chunk_text, content_hash,
         project_name, ministry, created_at, updated_at)
    VALUES
        (:chunk_key, :natural_key, :chunk_index, :chunk_text, :content_hash,
         :project_name, :ministry, now(), now())
    ON CONFLICT (chunk_key) DO UPDATE
        SET chunk_text   = EXCLUDED.chunk_text,
            content_hash = EXCLUDED.content_hash,
            project_name = EXCLUDED.project_name,
            ministry     = EXCLUDED.ministry,
            updated_at   = now()
        WHERE staging_chunks.content_hash IS DISTINCT FROM EXCLUDED.content_hash
    RETURNING (xmax = 0) AS inserted
    """
)


def normalize(value: str) -> str:
    """正規化: 前後空白除去 + 連続空白/改行を1つの空白に畳む。"""
    return re.sub(r"\s+", " ", (value or "").strip())


def build_chunk_text(payload: dict) -> str:
    """1事業のチャンク本文を組み立てる。ラベル付きで連結し、意味のまとまりを作る。"""
    name = normalize(payload.get(NAME_FIELD, ""))
    purpose = normalize(payload.get(PURPOSE_FIELD, ""))
    summary = normalize(payload.get(SUMMARY_FIELD, ""))
    return f"事業名: {name}\n目的: {purpose}\n概要: {summary}"


def content_hash(value_text: str) -> str:
    return hashlib.sha256(value_text.encode("utf-8")).hexdigest()


def build_staging() -> Counter:
    """raw → staging を冪等に構築し、inserted/updated/unchangedを返す。"""
    engine = get_engine()
    apply_ddl_file(engine, "002_staging.sql")

    stats: Counter = Counter()
    with engine.begin() as conn:
        raw_rows = conn.execute(SELECT_RAW_SQL).fetchall()
        for natural_key, payload in raw_rows:
            chunk_text = build_chunk_text(payload)
            params = {
                "chunk_key": natural_key,  # 1事業1チャンクなので natural_key と同一
                "natural_key": natural_key,
                "chunk_index": 0,
                "chunk_text": chunk_text,
                "content_hash": content_hash(chunk_text),
                "project_name": normalize(payload.get(NAME_FIELD, "")),
                "ministry": normalize(payload.get(MINISTRY_FIELD, "")),
            }
            result = conn.execute(UPSERT_SQL, params).fetchone()
            if result is None:
                stats["unchanged"] += 1
            elif result.inserted:
                stats["inserted"] += 1
            else:
                stats["updated"] += 1

    return stats


def main() -> None:
    stats = build_staging()
    print("raw → staging 整形結果")
    print(f"  inserted  : {stats['inserted']}")
    print(f"  updated   : {stats['updated']}")
    print(f"  unchanged : {stats['unchanged']}")

    engine = get_engine()
    with engine.connect() as conn:
        total = conn.execute(text("SELECT count(*) FROM staging_chunks")).scalar_one()
    print(f"  staging 総件数 : {total}")


if __name__ == "__main__":
    main()
