"""埋め込みモデルのラッパー(OpenAI text-embedding-3-small)。

元のPolicy Seedと同じくOpenAI Embeddingsを使う。ローカルモデル(torch)を持たず、
APIで埋め込みを得る。e5のような passage:/query: プレフィックスは不要。

APIキー:
  - 環境変数 OPENAI_API_KEY から読む(コードにハードコードしない)。
  - OpenAI() クライアントは既定でこの環境変数を参照する。
  - キー未設定なら呼び出し時に分かりやすいエラーで落とす。

text-embedding-3-small は標準1536次元。索引(段4)と次元・モデルを一致させる。
"""

from __future__ import annotations

import os
from functools import lru_cache

from openai import OpenAI

MODEL_NAME = "text-embedding-3-small"
# 索引と検索が同じモデルである保証に使う(段4のクエリ埋め込みもこの版で行う)。
MODEL_VERSION = MODEL_NAME
EMBEDDING_DIM = 1536


@lru_cache(maxsize=1)
def _get_client() -> OpenAI:
    """OpenAIクライアントをプロセス内で1回だけ生成する。"""
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "環境変数 OPENAI_API_KEY が未設定です。APIキーを設定してから実行してください。"
        )
    return OpenAI()


def _encode(texts: list[str]) -> list[list[float]]:
    """テキスト群をまとめて埋め込む。APIは入力順と同じ順でdataを返す。"""
    client = _get_client()
    response = client.embeddings.create(model=MODEL_NAME, input=texts)
    return [item.embedding for item in response.data]


def embed_passages(texts: list[str]) -> list[list[float]]:
    """文書(チャンク)を埋め込む。OpenAIはプレフィックス不要なのでそのまま渡す。"""
    return _encode(texts)


def embed_query(query_text: str) -> list[float]:
    """検索クエリを埋め込む。"""
    return _encode([query_text])[0]
