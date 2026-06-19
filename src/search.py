"""段4(前半): 意味検索のコアロジック + CLI。

クエリ文をOpenAIで埋め込み(段3と同一モデル) → pgvectorでANN検索 → 近い順に返す。
まずCLIで検索だけ動かして確かめ、後段(api.py)でこの search() をHTTPで包む。

設計の肝:
  - 索引と検索を「同じモデルで埋める」ことが意味検索の前提。
    embeddingの model_version で絞り、別モデルのベクトルと混ざらないようにする。
  - cosine距離演算子 <=> で近さを測る(OpenAI埋め込みは正規化済み)。
    類似度 = 1 - 距離 として人間に分かりやすく出す。
"""

from __future__ import annotations

import sys

from sqlalchemy import text

from db import get_engine
from embedder import MODEL_VERSION, embed_query
from vector_utils import to_vector_literal

DEFAULT_TOP_K = 5

# クエリベクトルに近いチャンクを上位k件。staging と join して表示用メタも取る。
# 同一プレースホルダ :qvec を ORDER BY と SELECT の両方で使い、距離も返す。
SEARCH_SQL = text(
    """
    SELECT
        s.natural_key,
        s.project_name,
        s.ministry,
        s.chunk_text,
        e.embedding <=> CAST(:qvec AS vector) AS distance
    FROM chunk_embeddings e
    JOIN staging_chunks s ON s.chunk_key = e.chunk_key
    WHERE e.model_version = :model_version
    ORDER BY e.embedding <=> CAST(:qvec AS vector)
    LIMIT :k
    """
)


def search(query: str, k: int = DEFAULT_TOP_K) -> list[dict]:
    """クエリ文に意味的に近い事業を上位k件返す。"""
    if not query or not query.strip():
        raise ValueError("検索クエリが空です。")

    qvec = embed_query(query)
    engine = get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            SEARCH_SQL,
            {
                "qvec": to_vector_literal(qvec),
                "model_version": MODEL_VERSION,
                "k": k,
            },
        ).fetchall()

    return [
        {
            "natural_key": row.natural_key,
            "project_name": row.project_name,
            "ministry": row.ministry,
            "chunk_text": row.chunk_text,
            "similarity": round(1.0 - float(row.distance), 4),  # cosine類似度
        }
        for row in rows
    ]


def main() -> None:
    if len(sys.argv) < 2:
        print('使い方: python src/search.py "検索したい語" [件数]')
        sys.exit(1)

    query = sys.argv[1]
    k = int(sys.argv[2]) if len(sys.argv) >= 3 else DEFAULT_TOP_K

    results = search(query, k)
    print(f'クエリ: "{query}"  (モデル: {MODEL_VERSION})\n')
    for rank, r in enumerate(results, start=1):
        print(f"{rank}. [{r['similarity']:.4f}] {r['project_name']} ({r['ministry']}) / {r['natural_key']}")


if __name__ == "__main__":
    main()
