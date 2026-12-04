"""
에이전트 도구 4개 (Spring 통계 API 호출)

중요: user_id는 LLM이 정하지 않아요.
  - LLM이 보는 도구 설명(TOOL_DESCRIPTIONS)과 고르는 값(ToolCall)에는 user_id 칸이 아예 없어요.
  - 도구를 실행할 때 코드가 그래프 상태의 user_id를 X-User-Id 헤더로 넣어요.
  - Spring은 내부 토큰(X-Internal-Token)이 맞을 때만 이 헤더를 믿어요. (SECURITY_GUIDE.md)
그래서 질문에 "다른 사람 거 보여줘"라고 써도 LLM이 다른 user_id를 넣을 방법이 없어요.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from app.agent import views
from app.core.config import INTERNAL_API_TOKEN, SPRING_BASE_URL

TOOL_TIMEOUT_SECONDS = 10

# (Spring 경로, 기간을 받는지, Spring 응답 → 한국어 글자 변환 함수)
_TOOLS: dict[str, tuple[str, bool, Callable]] = {
    "get_summary": ("/api/stats/summary", True, views.summary_view),
    "get_by_market": ("/api/stats/by-market", True, views.by_market_view),
    "get_positions": ("/api/positions", False, views.positions_view),
    "get_dashboard": ("/api/dashboard", True, views.dashboard_view),
}
TOOL_NAMES = tuple(_TOOLS)

# LLM에게 보여주는 도구 설명 (user_id는 없음)
TOOL_DESCRIPTIONS = """\
- get_summary(from_date, to_date): 기간 요약. 매도 횟수, 이긴·진 횟수, 승률, 실현 손익, 전체 수익률, 수수료, 평균 보유 시간
- get_by_market(from_date, to_date): 코인별 매도 횟수, 이긴·진 횟수, 승률, 실현 손익, 수익률
- get_positions(): 지금 보유 중인 코인, 수량, 평균 매수가 (기간 없음)
- get_dashboard(from_date, to_date): 기간 요약 + 코인별 + 월별 + 요일별 + 시간대별 + 보유 기간별 + 기간 안 최근 매도 (가장 자세하지만 김)
기간을 비우면 전체 기간이에요."""


def takes_period(name: str) -> bool:
    """기간(from, to)을 받는 도구인지. 보유 현황처럼 "지금" 상태만 보는 도구는 False"""
    return name in _TOOLS and _TOOLS[name][1]


@dataclass(frozen=True)
class ToolOutput:
    """도구 하나의 결과. view는 LLM이 읽는 한국어 글자, raw는 코드가 판단할 때 쓰는 Spring 원본"""
    view: object
    raw: object


class ToolError(Exception):
    """Spring 호출 실패"""


def call_spring(path: str, params: dict, user_id: str) -> object:
    """Spring GET 호출. user_id와 내부 토큰은 여기서 코드가 넣어요"""
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v})
    url = f"{SPRING_BASE_URL}{path}" + (f"?{query}" if query else "")
    headers = {"X-User-Id": user_id, "Accept": "application/json"}
    if INTERNAL_API_TOKEN:
        headers["X-Internal-Token"] = INTERNAL_API_TOKEN
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TOOL_TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise ToolError(f"{path} 호출 실패: {type(e).__name__}") from e


def run_tool(name: str, from_date: date | None, to_date: date | None, user_id: str) -> ToolOutput:
    """도구 하나 실행 → ToolOutput(한국어 글자, Spring 원본). 모르는 도구 이름이면 ToolError"""
    if name not in _TOOLS:
        raise ToolError(f"모르는 도구: {name}")
    path, takes_period, to_view = _TOOLS[name]
    params = {}
    if takes_period:
        params = {"from": from_date.isoformat() if from_date else None,
                  "to": to_date.isoformat() if to_date else None}
    raw = call_spring(path, params, user_id)
    return ToolOutput(view=to_view(raw), raw=raw)
