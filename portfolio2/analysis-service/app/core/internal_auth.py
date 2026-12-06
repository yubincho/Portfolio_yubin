"""
내부 토큰 검사 (FastAPI 문 앞의 경비원)

이 서버는 Spring만 부르는 "안쪽" 서버예요. 배포하면 주소가 인터넷에 열리지만,
X-Internal-Token 헤더가 맞는 요청(= Spring)만 들여보내요. 다른 사람이 Gemini를 마음대로 부르지 못하게.

- 열린 주소: /health (Render가 서버가 살았는지 확인할 때 써요. 토큰 없이 됨)
- 나머지(/review, /agent/ask, /docs 등): 토큰이 없거나 틀리면 401
- 서버에 토큰(INTERNAL_API_TOKEN)이 설정돼 있지 않으면 /health 말고 전부 거절해요
  (설정을 잊어도 "열린 서버"가 되지 않게: 잠그는 쪽으로 실패)
- 비교는 hmac.compare_digest (글자를 앞에서부터 비교하다 멈추는 시간 차이로 토큰을 알아내지 못하게)
- 토큰 값은 로그에 남기지 않아요
"""

import hmac
import logging
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

log = logging.getLogger(__name__)

TOKEN_HEADER = "X-Internal-Token"
OPEN_PATHS = frozenset({"/health"})
UNAUTHORIZED_BODY = {"detail": "내부 토큰이 없거나 틀려요. 이 서버는 BitAnalyzer Spring 서버만 부를 수 있어요."}


def token_matches(expected: str, given: str | None) -> bool:
    if not expected or not given:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), given.encode("utf-8"))


def internal_token_guard(expected_token: str) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    """app.middleware("http")에 붙이는 검사 함수를 만들어요"""
    expected = (expected_token or "").strip()
    if not expected:
        log.warning("INTERNAL_API_TOKEN이 설정되지 않아서 /health 말고 모든 요청을 401로 거절해요")

    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.url.path in OPEN_PATHS or token_matches(expected, request.headers.get(TOKEN_HEADER)):
            return await call_next(request)
        return JSONResponse(status_code=401, content=UNAUTHORIZED_BODY)

    return guard
