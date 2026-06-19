-- staging層: raw(JSONB)から検索に必要な項目を抽出・正規化し、
-- 「論理単位のチャンク」に整えた層。埋め込み(段3)の直接の入力になる。
--
-- 設計方針:
--   - 1事業 = 1チャンク(chunk_index=0)。将来項目分割するなら chunk_index を増やせる構造。
--   - chunk_key:    チャンクの一意キー。今は natural_key と同じ(1事業1チャンクのため)。
--   - chunk_text:   埋め込み対象の本文(事業名+目的+概要を連結・正規化したもの)。
--   - content_hash: chunk_text のSHA256。raw同様、変わったチャンクだけ再処理するための変更検知。
--   - project_name / ministry: 検索結果の表示・絞り込み用メタdata。
CREATE TABLE IF NOT EXISTS staging_chunks (
    chunk_key     TEXT        PRIMARY KEY,
    natural_key   TEXT        NOT NULL,
    chunk_index   INT         NOT NULL DEFAULT 0,
    chunk_text    TEXT        NOT NULL,
    content_hash  TEXT        NOT NULL,
    project_name  TEXT,
    ministry      TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 変更検知でチャンクを引くための索引(段3の差分埋め込みを速く)。
CREATE INDEX IF NOT EXISTS idx_staging_chunks_hash
    ON staging_chunks (content_hash);

-- natural_key からチャンクを辿るための索引(raw との突合用)。
CREATE INDEX IF NOT EXISTS idx_staging_chunks_natural_key
    ON staging_chunks (natural_key);
