"""DB接続の単一窓口。

ここに接続情報とエンジン生成をまとめ、取り込み/整形/埋め込み/API/DAG など
後段はすべて get_engine() を import して使う。接続文字列を散らさないのが狙い。

単体実行(`python src/db.py`)すると、接続確認 → pgvector拡張の有効化 →
"DB OK" とバージョン出力までを行う(段0の疎通確認)。
"""

from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine, text

# 接続情報は環境変数で上書き可能にしつつ、ローカル既定値(docker-compose.ymlと一致)を持つ。
# 値をハードコードで散らさず、ここ1箇所に集約する。
DB_USER = os.getenv("POLICY_DB_USER", "policy")
DB_PASSWORD = os.getenv("POLICY_DB_PASSWORD", "policy")
DB_HOST = os.getenv("POLICY_DB_HOST", "localhost")
DB_PORT = os.getenv("POLICY_DB_PORT", "5432")
DB_NAME = os.getenv("POLICY_DB_NAME", "policyseed")

# psycopg(v3)ドライバを明示。SQLAlchemyのURL形式: dialect+driver://user:pass@host:port/db
DATABASE_URL = (
    f"postgresql+psycopg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)


def get_engine() -> Engine:
    """後段が共有して使うSQLAlchemyエンジンを返す。

    pool_pre_ping=True で、プールから取り出した接続が生きているかを毎回確認する
    (コンテナ再起動後などの切断済み接続を掴むのを防ぐ)。
    """
    return create_engine(DATABASE_URL, pool_pre_ping=True)


def ensure_vector_extension(engine: Engine) -> str:
    """pgvector拡張を有効化し、そのバージョンを返す。

    CREATE EXTENSION IF NOT EXISTS は冪等: 既に有効でも失敗しない。
    """
    with engine.begin() as conn:  # begin()はブロック終了時に自動commit
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
        version = conn.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector';")
        ).scalar_one()
    return version


def main() -> None:
    """段0の疎通確認: 接続 → 拡張有効化 → 結果表示。"""
    engine = get_engine()
    version = ensure_vector_extension(engine)
    print("DB OK")
    print(f"pgvector: {version}")


if __name__ == "__main__":
    main()
