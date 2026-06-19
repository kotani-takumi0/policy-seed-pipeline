"""段3: staging のチャンク → 埋め込み(差分のみ再計算)。

CLAUD.md の肝「変わったチャンクだけ再計算」を実装する。

判定:
  - staging_chunks.content_hash(現在の内容ハッシュ)と
    chunk_embeddings.source_content_hash(埋め込んだ時点のハッシュ)を比較。
  - 一致 かつ 同じ model_version なら → スキップ(再計算不要)。
  - 不一致 or 未登録 or モデル違い なら → 埋め込み対象。

これで「初回=全件、2回目=全スキップ、1事業変更=その1件だけ再計算」を実演できる。
"""

from __future__ import annotations

from collections import Counter

from sqlalchemy import text

from db import get_engine
from ddl import apply_ddl_file
from embedder import MODEL_VERSION, embed_passages
from vector_utils import to_vector_literal

# staging(現状) と embeddings(既存) を左外部結合し、再計算が必要かを判定する。
# need_embed = 埋め込みが無い or ハッシュが変わった or モデルが変わった。
SELECT_TODO_SQL = text(
    """
    SELECT s.chunk_key, s.chunk_text, s.content_hash
    FROM staging_chunks s
    LEFT JOIN chunk_embeddings e
        ON e.chunk_key = s.chunk_key
       AND e.model_version = :model_version
    WHERE e.chunk_key IS NULL
       OR e.source_content_hash IS DISTINCT FROM s.content_hash
    ORDER BY s.chunk_key
    """
)

# 埋め込みのUPSERT。ベクトルはテキスト表現('[...]')にしてvector型へキャストする。
UPSERT_SQL = text(
    """
    INSERT INTO chunk_embeddings
        (chunk_key, model_version, source_content_hash, embedding, created_at, updated_at)
    VALUES
        (:chunk_key, :model_version, :source_content_hash, CAST(:embedding AS vector), now(), now())
    ON CONFLICT (chunk_key) DO UPDATE
        SET model_version       = EXCLUDED.model_version,
            source_content_hash = EXCLUDED.source_content_hash,
            embedding           = EXCLUDED.embedding,
            updated_at          = now()
    """
)


def embed_chunks() -> Counter:
    """差分のあるチャンクだけ埋め込み、結果件数を返す。"""
    engine = get_engine()
    apply_ddl_file(engine, "003_embeddings.sql")

    stats: Counter = Counter()
    with engine.begin() as conn:
        todo = conn.execute(
            SELECT_TODO_SQL, {"model_version": MODEL_VERSION}
        ).fetchall()

        stats["skipped"] = _count_staging(conn) - len(todo)
        if not todo:
            return stats

        # まとめてエンコード(モデル呼び出しは1回にまとめると速い)。
        texts = [row.chunk_text for row in todo]
        vectors = embed_passages(texts)

        for row, vec in zip(todo, vectors):
            conn.execute(
                UPSERT_SQL,
                {
                    "chunk_key": row.chunk_key,
                    "model_version": MODEL_VERSION,
                    "source_content_hash": row.content_hash,
                    "embedding": to_vector_literal(vec),
                },
            )
            stats["embedded"] += 1

    return stats


def _count_staging(conn) -> int:
    return conn.execute(text("SELECT count(*) FROM staging_chunks")).scalar_one()


def main() -> None:
    stats = embed_chunks()
    print(f"埋め込みモデル: {MODEL_VERSION}")
    print(f"  embedded(再計算) : {stats['embedded']}")
    print(f"  skipped(差分なし) : {stats['skipped']}")

    engine = get_engine()
    with engine.connect() as conn:
        total = conn.execute(
            text("SELECT count(*) FROM chunk_embeddings")
        ).scalar_one()
    print(f"  embeddings 総件数 : {total}")


if __name__ == "__main__":
    main()
