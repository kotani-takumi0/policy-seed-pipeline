"""pgvector 用のベクトル変換ユーティリティ。

埋め込み(段3)と検索(段4)の双方が、floatのリストを pgvector のテキスト表現
'[0.1,0.2,...]' に変換してSQLへ渡す。その共通処理をここに置く。
"""

from __future__ import annotations


def to_vector_literal(vec: list[float]) -> str:
    """floatのリストを pgvector のテキスト表現 '[0.1,0.2,...]' に変換する。"""
    return "[" + ",".join(repr(x) for x in vec) + "]"
