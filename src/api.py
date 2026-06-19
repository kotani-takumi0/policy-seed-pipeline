"""段4(後半): 検索をHTTPで公開するFastAPI。

段4前半の search() をそのままラップする(検索ロジックは1箇所=search.pyに集約)。
レスポンスは {success, data, error} の一定の封筒(envelope)で返す。

起動(APIキーを設定したターミナルで):
    ./venv/bin/uvicorn api:app --app-dir src --reload --port 8000
動作確認:
    curl "http://localhost:8000/search?q=防災"
    http://localhost:8000/docs  (FastAPI自動生成のSwagger UI)
"""

from __future__ import annotations

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from sqlalchemy import text

from db import get_engine
from embedder import MODEL_VERSION
from search import DEFAULT_TOP_K, search

app = FastAPI(title="Policy Seed 意味検索API", version="1.0.0")


@app.get("/")
def root() -> dict:
    """ルート。使い方の案内を返す(ここを開くと404に見えるのを防ぐ)。"""
    return {
        "success": True,
        "data": {
            "service": "Policy Seed 意味検索API",
            "endpoints": {
                "検索": "/search?q=防災&k=5",
                "死活確認": "/health",
                "SwaggerUI": "/docs",
            },
        },
        "error": None,
    }


@app.get("/health")
def health() -> dict:
    """DBに到達できるかも含めた死活確認。"""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"success": True, "data": {"status": "ok", "model": MODEL_VERSION}, "error": None}
    except Exception as exc:  # 起動はしているがDB不通、等を区別できるように返す
        return {"success": False, "data": None, "error": f"DB接続に失敗: {exc}"}


@app.get("/search")
def search_endpoint(
    q: str = Query(..., min_length=1, description="検索クエリ(自然文でよい)"),
    k: int = Query(DEFAULT_TOP_K, ge=1, le=50, description="返す件数(1〜50)"),
) -> JSONResponse:
    """意味検索。クエリに近い事業を上位k件返す。"""
    try:
        results = search(q, k)
        body = {"success": True, "data": {"query": q, "results": results}, "error": None}
        return JSONResponse(content=body)
    except ValueError as exc:
        # 入力起因(空クエリ等) → 400
        return JSONResponse(status_code=400, content={"success": False, "data": None, "error": str(exc)})
    except Exception as exc:
        # APIキー未設定・OpenAI障害・DB不通など → 500。詳細はサーバ側で握って返す。
        return JSONResponse(status_code=500, content={"success": False, "data": None, "error": str(exc)})
