"""
analysis-service (FastAPI)

실행 (analysis-service 폴더에서):
  uv run uvicorn app.main:app --reload --port 8000

API 문서: http://localhost:8000/docs
  모든 주소(/health 빼고)는 X-Internal-Token 헤더가 맞아야 열려요 (app/core/internal_auth.py).
  /docs에서 눌러 보려면 브라우저 확장 등으로 헤더를 넣거나, Spring을 거쳐 부르세요.
"""

import logging

from fastapi import FastAPI

from app.core import config  # .env를 os.environ에 먼저 올리고, LangSmith 설정 문제가 있으면 추적만 꺼요
from app.core.internal_auth import internal_token_guard
from app.core.tracing import log_tracing_status
from app.routers import agent, review

logging.basicConfig(level=logging.INFO)
log_tracing_status(disabled_reasons=config.TRACING_PROBLEMS)

app = FastAPI(title="BitAnalyzer analysis-service", version="0.1.0")
app.middleware("http")(internal_token_guard(config.INTERNAL_API_TOKEN))
app.include_router(review.router)
app.include_router(agent.router)


@app.get("/health")
def health() -> dict:
    """서버가 살아 있는지 확인용 (토큰 없이 열려 있어요. 서버 상태 말고는 아무것도 알려 주지 않아요)"""
    return {"status": "ok"}
