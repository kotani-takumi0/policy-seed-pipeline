"""DDL(スキーマ定義SQL)を適用する共通ヘルパー。

sql/ ディレクトリの .sql を読み、実行する。DDLは全て IF NOT EXISTS で
書いてあるため、何度適用しても安全(冪等)。各段の取り込み処理から共有して使う。
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, text

# このファイル(src/)の1つ上 = プロジェクト直下の sql/ を指す。
SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def apply_ddl_file(engine: Engine, filename: str) -> None:
    """sql/<filename> を読み込んで実行する。"""
    ddl_path = SQL_DIR / filename
    if not ddl_path.exists():
        raise FileNotFoundError(f"DDLが見つかりません: {ddl_path}")
    ddl = ddl_path.read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.execute(text(ddl))
