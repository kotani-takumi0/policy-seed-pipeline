-- raw層: 生データを「そのまま着地」させる層 (EL の L)。
-- 設計方針:
--   - payload(JSONB): CSVの全列を丸ごと保持。列構成が変わってもスキーマ変更不要。
--   - natural_key:    行を一意に識別する自然キー(事業番号)。UPSERTの衝突判定に使う。
--   - content_hash:   行内容のSHA256。中身が変わったかの変更検知に使う(後段の差分再処理用)。
--   - ingested_at:    初回取込時刻 / updated_at: 内容が変わって更新された時刻。
CREATE TABLE IF NOT EXISTS raw_review_sheets (
    natural_key  TEXT        PRIMARY KEY,
    content_hash TEXT        NOT NULL,
    payload      JSONB       NOT NULL,
    source_file  TEXT        NOT NULL,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- content_hash で「変わった行だけ」を引けるように索引(後段の差分抽出を速く)。
CREATE INDEX IF NOT EXISTS idx_raw_review_sheets_hash
    ON raw_review_sheets (content_hash);
