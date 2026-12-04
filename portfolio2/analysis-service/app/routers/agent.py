"""
에이전트 API

POST /agent/ask  {"question": "최근 3개월 코인별 손익은?", "user_id": "owner"}
  → {"answer", "used_tools", "verified", "refused", "model", "verify_problems"}
     used_tools 예) [{"tool": "get_summary", "from_date": "2026-09-05", "to_date": "2026-12-05"}]

user_id는 Spring이 채워서 보내요 (지금은 고정값, 나중에 로그인 정보).
이 서버는 로컬(127.0.0.1)에서 Spring만 부르는 내부 서버예요.
"""

from fastapi import APIRouter, HTTPException

from app.agent.graph import UNAVAILABLE_MESSAGE, get_agent
from app.core.config import AGENT_DEFAULT_USER_ID
from app.core.llm import LlmUnavailableError
from app.schemas.agent import AskRequest, AskResponse

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    user_id = (req.user_id or "").strip() or AGENT_DEFAULT_USER_ID
    try:
        return get_agent().ask(req.question, user_id)
    except LlmUnavailableError as e:
        # 503: Spring이 이걸 보고 대체 응답(status=UNAVAILABLE)을 보여줘요
        raise HTTPException(status_code=503, detail=f"{UNAVAILABLE_MESSAGE} ({e})") from e
