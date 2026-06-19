-- 埋め込み層: staging のチャンクをベクトル化して格納する層。
-- OpenAI text-embedding-3-small は1536次元。検索(段4)はここをANN検索する。
--
-- 差分埋め込みの肝:
--   - source_content_hash: 埋め込んだ時点の staging.content_hash を記録。
--     staging側の現ハッシュと一致すれば「内容が変わっていない=再計算不要」と判定できる。
--   - model_version: どのモデルで埋めたかを記録。モデルを替えたら再計算対象になる。
CREATE TABLE IF NOT EXISTS chunk_embeddings (
    chunk_key           TEXT        PRIMARY KEY,
    model_version       TEXT        NOT NULL,
    source_content_hash TEXT         NOT NULL,
    embedding           vector(1536) NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ANN(近似最近傍)索引。e5は正規化ベクトルを使うのでcosine距離で検索する。
-- HNSWはpgvector 0.5+ で利用可。件数が増えても高速に上位を引ける。
CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_vec
    ON chunk_embeddings USING hnsw (embedding vector_cosine_ops);
