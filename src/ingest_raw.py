"""段1: CSV取り込み → raw層への冪等(idempotent) UPSERT。

このプロジェクトの核心。「同じCSVを二回流しても件数が変わらない」ことを保証する。

仕組み:
  - 自然キー(natural_key=事業番号)で行を一意に識別 → UPSERTの衝突判定。
  - 行内容のSHA256(content_hash)で変更検知 → 中身が同じ行は更新しない(no-op)。
  - 結果を inserted / updated / unchanged の3カテゴリで集計して可視化する。

冪等性の証明:
  1回目 = 全件 inserted。2回目 = 全件 unchanged(件数も中身も不変)。
  1行だけ書き換えて流す = その行だけ updated、残りは unchanged。
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from db import get_engine
from ddl import apply_ddl_file

# 自然キーに使うCSV列名。行を一意に識別できる列を指定する。
NATURAL_KEY_COLUMN = "事業番号"

# 1行をUPSERTするSQL。
#   ON CONFLICT ... DO UPDATE ... WHERE content_hash が異なるときだけ更新。
#   RETURNING (xmax = 0): 新規INSERTならtrue, 既存行のUPDATEならfalse。
#   WHEREで弾かれた(=内容同一の)行は一切RETURNINGされない → unchangedとして数える。
UPSERT_SQL = text(
    """
    INSERT INTO raw_review_sheets
        (natural_key, content_hash, payload, source_file, ingested_at, updated_at)
    VALUES
        (:natural_key, :content_hash, CAST(:payload AS jsonb), :source_file, now(), now())
    ON CONFLICT (natural_key) DO UPDATE
        SET content_hash = EXCLUDED.content_hash,
            payload      = EXCLUDED.payload,
            updated_at   = now()
        WHERE raw_review_sheets.content_hash IS DISTINCT FROM EXCLUDED.content_hash
    RETURNING (xmax = 0) AS inserted
    """
)


def compute_content_hash(row: dict) -> str:
    """行(dict)全体の内容ハッシュ。キー順を固定し、どの列が変わっても値が変わるようにする。"""
    canonical = json.dumps(row, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_rows(csv_path: Path) -> list[dict]:
    """CSVを読み、各行をdict化する。全列を文字列として扱い、表記揺れの混入を防ぐ。"""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSVが見つかりません: {csv_path}")
    # dtype=strで数値の自動型変換(1200→1200.0等)を防ぎ、生データの忠実さを保つ。
    df = pd.read_csv(csv_path, dtype=str).fillna("")
    if NATURAL_KEY_COLUMN not in df.columns:
        raise ValueError(
            f"自然キー列 '{NATURAL_KEY_COLUMN}' がCSVにありません。列: {list(df.columns)}"
        )
    return df.to_dict(orient="records")


def ingest(csv_path: Path) -> Counter:
    """CSVをraw層へ冪等UPSERTし、inserted/updated/unchangedの件数を返す。"""
    engine = get_engine()
    apply_ddl_file(engine, "001_raw.sql")

    rows = load_rows(csv_path)
    stats: Counter = Counter()
    seen_keys: set[str] = set()

    with engine.begin() as conn:
        for row in rows:
            natural_key = str(row[NATURAL_KEY_COLUMN]).strip()
            if not natural_key:
                # 自然キーが空の行はスキップ(境界での入力検証。黙って無視せずカウント)。
                stats["skipped_no_key"] += 1
                continue
            if natural_key in seen_keys:
                # 同一CSV内の重複キーは検知して弾く(後勝ちにしない=データ品質の明示)。
                stats["skipped_dup_in_file"] += 1
                continue
            seen_keys.add(natural_key)

            params = {
                "natural_key": natural_key,
                "content_hash": compute_content_hash(row),
                "payload": json.dumps(row, ensure_ascii=False),
                "source_file": csv_path.name,
            }
            result = conn.execute(UPSERT_SQL, params).fetchone()
            if result is None:
                stats["unchanged"] += 1  # WHEREで弾かれた = 内容が同一
            elif result.inserted:
                stats["inserted"] += 1
            else:
                stats["updated"] += 1

    return stats


def main() -> None:
    # 引数でCSVパスを受け取り、無ければサンプルCSVを使う。
    if len(sys.argv) >= 2:
        csv_path = Path(sys.argv[1])
    else:
        csv_path = Path(__file__).resolve().parent.parent / "data" / "sample_review_sheets.csv"

    stats = ingest(csv_path)

    print(f"取込元: {csv_path.name}")
    print(f"  inserted          : {stats['inserted']}")
    print(f"  updated           : {stats['updated']}")
    print(f"  unchanged         : {stats['unchanged']}")
    if stats["skipped_no_key"]:
        print(f"  skipped(キー空)    : {stats['skipped_no_key']}")
    if stats["skipped_dup_in_file"]:
        print(f"  skipped(重複キー)  : {stats['skipped_dup_in_file']}")

    # 現在のraw層の総件数も出す(冪等性の確認に使う)。
    engine = get_engine()
    with engine.connect() as conn:
        total = conn.execute(text("SELECT count(*) FROM raw_review_sheets")).scalar_one()
    print(f"  raw層 総件数       : {total}")


if __name__ == "__main__":
    main()
