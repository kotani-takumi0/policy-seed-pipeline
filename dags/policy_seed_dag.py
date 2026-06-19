"""段5: Airflow DAG — 1〜3段の冪等パイプラインを「定期実行」する。

このファイルが課題2(スケジューリング)の答え。今までスクリプトで作ってきた
取込(段1)→整形(段2)→埋め込み(段3)を、Airflowの DAG として束ねる。

DAGがやること(スケジューリングの4点セット):
  1. 定期実行   … schedule="@daily" で毎日1回、無人で走らせる
  2. 依存関係   … ingest >> staging >> embed。前段が成功して初めて次段へ
  3. 自動リトライ … default_args の retries で、失敗したら自動で再試行
  4. 監視・通知  … 失敗は UI と on_failure_callback で検知(下のコメント参照)

なぜこれが成立するか:
  各段(ingest/build_staging/embed_chunks)は upsert と内容ハッシュで「冪等」に
  作ってある。何回流しても結果が変わらないので、リトライやバックフィルで
  同じ段が再実行されても安全。冪等性がスケジューリングの土台になっている。
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

# Airflow 3 系は Task SDK(airflow.sdk)が正。古い環境向けに decorators へフォールバック。
try:
    from airflow.sdk import dag, task
except ImportError:  # pragma: no cover - 後方互換
    from airflow.decorators import dag, task


# 段の関数が読むCSV。コンテナ内のマウント先を既定にしつつ、環境変数で差し替え可能。
CSV_PATH = os.getenv("POLICY_CSV_PATH", "/opt/project/data/sample_review_sheets.csv")


# --- (3) 自動リトライ: 全タスク共通の既定値 ---
default_args = {
    "retries": 2,                          # 失敗したら最大2回まで自動再実行
    "retry_delay": timedelta(minutes=5),   # リトライの間隔
}


@dag(
    dag_id="policy_seed_pipeline",
    description="行政事業レビューシートを 取込→整形→埋め込み する冪等な日次バッチ",
    # --- (1) 定期実行 ---
    schedule="@daily",                 # 毎日1回。cron式 "0 2 * * *"(毎日2時)等にも変更可
    start_date=datetime(2026, 1, 1),   # この日時を起点にスケジュールを刻む
    catchup=False,                     # 起点〜現在の未実行分をまとめて遡って実行(バックフィル)はしない
    default_args=default_args,
    tags=["policy-seed"],
)
def policy_seed_pipeline():
    """取込→整形→埋め込みの3段を依存関係つきで束ねる日次DAG。"""

    @task
    def ingest() -> dict:
        """段1: CSV → raw層へ冪等UPSERT。"""
        from pathlib import Path

        import ingest_raw as stage  # PYTHONPATH=/opt/project/src 経由で読む
        stats = stage.ingest(Path(CSV_PATH))
        print(f"[ingest] {dict(stats)}")
        return dict(stats)

    @task
    def build_staging() -> dict:
        """段2: raw → staging へ冪等整形。"""
        import build_staging as stage
        stats = stage.build_staging()
        print(f"[staging] {dict(stats)}")
        return dict(stats)

    @task
    def embed() -> dict:
        """段3: 差分のあるチャンクだけ埋め込み(OpenAI)。"""
        import embed_chunks as stage
        stats = stage.embed_chunks()
        print(f"[embed] {dict(stats)}")
        return dict(stats)

    # --- (2) 依存関係: 取込 → 整形 → 埋め込み ---
    # 前段が成功して初めて次段が走る。途中で落ちても、各段が冪等なので
    # リトライ時に既に済んだ分はやり直さない(差分のみ進む)。
    ingest() >> build_staging() >> embed()

    # --- (4) 監視・通知について ---
    # 失敗はAirflow UIで赤く可視化される。Slack/メール通知を足すなら、
    # default_args に on_failure_callback を渡すか、SMTP設定 + email_on_failure を使う。
    # 今は最小構成のため未設定(本番ではここに通知を差す)。


policy_seed_pipeline()
