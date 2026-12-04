"""
에이전트 API와 LLM 응답의 모양

ToolCall/ToolPlan/AgentAnswer는 LLM에게 "이 모양으로만 답해"라고 주는 틀이에요.
ToolCall에는 user_id 칸이 없어요. user_id는 코드가 넣어요. (app/agent/tools.py)
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

ToolName = Literal["get_summary", "get_by_market", "get_positions", "get_dashboard"]
# 거절 이유: 투자 권유·예측(guard, 규칙) / 매매 기록과 관계없는 질문(plan_tools, LLM 판단)
RefuseReason = Literal["INVESTMENT_ADVICE", "OUT_OF_SCOPE"]
# 답을 누가 만들었나: LLM(Gemini가 씀) / RULE(코드가 정해진 문구로 만듦: 거절, 매도 0건, 안전 문구)
AnswerSource = Literal["LLM", "RULE"]


class AskRequest(BaseModel):
    """Spring이 보내는 요청. user_id는 Spring이 로그인 정보(지금은 고정값)로 채워요"""
    question: str = Field(min_length=1, max_length=500)
    user_id: str | None = Field(default=None, description="비어 있으면 AGENT_DEFAULT_USER_ID")


class UsedTool(BaseModel):
    """실제로 부른 도구와 조회 기간. 고객이 "어느 기간 숫자인지" 확인할 수 있게 응답에 같이 넣어요"""
    tool: ToolName
    from_date: date | None = Field(default=None, description="비어 있으면 처음 거래부터 (기간이 없는 도구도 비어 있음)")
    to_date: date | None = Field(default=None, description="기간이 있는 도구는 비어 있지 않아요 (안 정하면 오늘)")


class AskResponse(BaseModel):
    answer: str
    used_tools: list[UsedTool]
    verified: bool              # 숫자 검증 통과 여부 (검증을 끈 실행에서는 false)
    refused: bool = False       # 거절했는지 (이유는 refuse_reason)
    refuse_reason: RefuseReason | None = None
    answer_source: AnswerSource # 화면에서 "정해진 답 (AI 미사용)" 표시용
    model: str | None = None    # 마지막으로 답을 쓴 LLM (거절이면 없음)
    verify_problems: list[str] = []   # 마지막 검증에서 찾은 문제 (화면에서 "숫자 확인 필요" 안내용)


# ---------- LLM 응답 틀 ----------

class ToolCall(BaseModel):
    tool: ToolName = Field(description="부를 도구 이름")
    from_date: str = Field(default="", description="시작일 YYYY-MM-DD. 전체 기간이거나 기간이 필요 없으면 빈 문자열")
    to_date: str = Field(default="", description="종료일 YYYY-MM-DD. 오늘까지면 오늘 날짜, 필요 없으면 빈 문자열")


class ToolPlan(BaseModel):
    out_of_scope: bool = Field(default=False, description=(
        "내 암호화폐 매매 기록과 관계없는 질문(날씨, 주식·다른 자산 시세, 뉴스, 일반 상식 등)이면 true"))
    calls: list[ToolCall] = Field(description="부를 도구 목록 (0~3개). 매매 기록과 관계없는 질문이면 빈 목록")


class AgentAnswer(BaseModel):
    answer: str = Field(description="고객에게 보여줄 답 (해요체, 숫자는 도구 결과 그대로)")
