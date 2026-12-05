"""
매매 일지 Q&A 에이전트 (LangGraph)

START → guard ─(투자 권유·예측)→ refuse (INVESTMENT_ADVICE) → END
          └→ plan_tools (LLM) ─(범위 밖: 날씨, 주식 등)→ refuse_out_of_scope (OUT_OF_SCOPE) → END
                │   (코드 안전장치: 질문에 코인 이름이 있는데 코인별 도구가 없으면 get_by_market 추가)
                └→ run_tools (코드) ─(기간 매도 0건)→ no_sells (코드, Gemini 안 부름) → END
                      └→ write_answer (LLM) → verify (코드: 숫자·부호·권유·코인 이름)
                                                                      ├─ 통과 → END
                                                                      ├─ 실패(처음) → rewrite (LLM) → verify
                                                                      └─ 또 실패 → fallback → END
어느 노드에서든 LLM을 못 쓰게 되면 → unavailable → END (API는 503)

한도 (Gemini 무료 사용량 아끼기):
  - 질문 하나에 LLM 최대 4번, 도구 최대 3번
  - 전체 90초. LLM을 부를 때 남은 시간을 넘겨서, 부족하면 다음 모델로 넘어가지 않고 멈춰요 (app/core/llm.py)

테스트에서는 llm, tool 함수를 가짜로 바꿔 끼워요. (DB·Gemini·Spring 없이 실행)
"""

import json
import logging
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.agent import coins as coin_names
from app.agent import no_sells
from app.agent.guard import out_of_scope_answer, refusal_answer, should_refuse
from app.agent.tools import TOOL_DESCRIPTIONS, ToolError, ToolOutput, run_tool, takes_period
from app.agent.verify import COIN_NAME_PROBLEM, verify_answer, verify_coin_names
from app.core.config import AGENT_PLAN_PROMPT_VERSION
from app.core.llm import LlmUnavailableError, generate_structured, remaining_seconds
from app.schemas.agent import AgentAnswer, AskResponse, ToolPlan, UsedTool

log = logging.getLogger(__name__)

KST = ZoneInfo("Asia/Seoul")
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
PROMPT_DIR = Path(__file__).parent.parent / "prompts"


def load_plan_prompt(version: str) -> str:
    """도구 고르기 프롬프트 (app/prompts/<버전>.md). 버전 이름이 틀리면 바로 알려 줘요"""
    path = PROMPT_DIR / f"{version}.md"
    if not path.exists():
        raise RuntimeError(f"프롬프트 파일이 없어요: {path} (.env의 AGENT_PLAN_PROMPT_VERSION 확인)")
    return path.read_text(encoding="utf-8")

ANSWER_PROMPT = (PROMPT_DIR / "agent_answer_v1.md").read_text(encoding="utf-8")

MAX_LLM_CALLS = 4
MAX_TOOL_CALLS = 3
DEADLINE_SECONDS = 90
# 다시 쓰기(rewrite)를 시작하려면 최소한 이만큼은 남아 있어야 해요
MIN_SECONDS_FOR_REWRITE = 10

SAFE_ANSWER = ("답을 만드는 중에 투자 권유로 보일 수 있는 표현이 생겨서 보여드리지 않았어요. "
               "매매 기록에 대한 질문(예: 최근 3개월 실현 손익)으로 다시 물어봐 주세요.")
UNAVAILABLE_MESSAGE = "지금은 답을 만들 수 없어요. 잠시 후 다시 시도해 주세요."
COIN_FALLBACK_ANSWER = ("물어보신 코인의 매매 기록을 도구 결과에서 확인하지 못해서, 그 코인의 손익은 보여드리지 않았어요. "
                        "'코인별 손익 알려 줘'처럼 다시 물어봐 주세요.")
# 코인별 숫자가 들어 있는 도구 (질문에 코인 이름이 있으면 이 중 하나는 있어야 해요)
COIN_TOOLS = ("get_by_market", "get_dashboard")

LlmFn = Callable[..., tuple[BaseModel, str]]          # (prompt, schema, *, deadline) → (답, 모델)
ToolFn = Callable[[str, date | None, date | None, str], ToolOutput]


class AgentState(TypedDict, total=False):
    question: str
    user_id: str             # 코드가 넣어요. LLM은 볼 수도 바꿀 수도 없어요
    today: date
    deadline: float          # time.monotonic() 기준 마감 시각
    verify_enabled: bool     # 평가에서 "검증 끈 버전"과 비교할 때 False
    llm_calls: int
    tool_calls: int
    plan: list[dict]
    tool_results: list[dict]
    answer: str
    answer_source: str       # LLM / RULE (답을 누가 만들었나)
    model: str | None
    problems: list[str]
    rewrites: int
    rewrite_failed: bool     # 다시 쓰기 중 LLM을 못 쓰게 됨
    verified: bool
    refused: bool
    refuse_reason: str | None  # INVESTMENT_ADVICE / OUT_OF_SCOPE
    out_of_scope: bool       # plan_tools가 "매매 기록과 관계없는 질문"이라고 판단
    unavailable: str | None  # LLM을 못 쓰게 된 이유


class _BudgetExceeded(LlmUnavailableError):
    """LLM 호출 횟수 한도를 다 썼을 때"""


def _parse_date(text: str) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _used_tool(result: dict, today: date) -> UsedTool:
    """응답에 넣을 도구 이름과 기간. 끝 날짜를 안 정했으면 Spring처럼 오늘까지예요"""
    if not takes_period(result["tool"]):
        return UsedTool(tool=result["tool"])
    return UsedTool(tool=result["tool"], from_date=_parse_date(result["from"]),
                    to_date=_parse_date(result["to"]) or today)


class TradeJournalAgent:
    def __init__(self, llm: LlmFn = generate_structured, tool: ToolFn = run_tool,
                 plan_prompt_version: str = AGENT_PLAN_PROMPT_VERSION,
                 coins: Callable[[], coin_names.CoinCatalog] | None = None, coin_checks: bool = True):
        """coins: 코인 이름 목록을 주는 함수 (비우면 DB + 빗썸 공개 목록, 테스트에서는 가짜)
        coin_checks: 코인 이름 안전장치·검증을 켤지. 끄는 건 고치기 전과 비교하는 측정 스크립트에서만 (API에는 없음)"""
        self._llm = llm
        self._coins = coins
        self.coin_checks = coin_checks
        self.plan_prompt_version = plan_prompt_version
        self._plan_prompt = load_plan_prompt(plan_prompt_version)   # 서버 켤 때 읽어서 틀린 이름을 일찍 알아요
        self._tool = tool
        self._graph = self._build()

    # ---------- 공개 메서드 ----------

    def ask(self, question: str, user_id: str, *, verify_enabled: bool = True,
            today: date | None = None) -> AskResponse:
        """LLM을 끝내 못 쓰면 LlmUnavailableError (API에서 503으로 바꿔요)"""
        state = self._graph.invoke({
            "question": question.strip(),
            "user_id": user_id,
            "today": today or datetime.now(KST).date(),
            "deadline": time.monotonic() + DEADLINE_SECONDS,
            "verify_enabled": verify_enabled,
            "llm_calls": 0, "tool_calls": 0, "rewrites": 0,
            "tool_results": [], "problems": [], "model": None,
            "refused": False, "refuse_reason": None, "out_of_scope": False,
            "verified": False, "unavailable": None,
        })
        if state.get("unavailable"):
            raise LlmUnavailableError(state["unavailable"])
        return AskResponse(
            answer=state["answer"],
            used_tools=[_used_tool(r, state["today"]) for r in state.get("tool_results", [])],
            verified=state.get("verified", False),
            refused=state.get("refused", False),
            refuse_reason=state.get("refuse_reason"),
            answer_source=state["answer_source"],
            model=state.get("model"),
            verify_problems=state.get("problems", []),
        )

    # ---------- 그래프 ----------

    def _build(self):
        g = StateGraph(AgentState)
        g.add_node("guard", self._guard)
        g.add_node("refuse", self._refuse)
        g.add_node("refuse_out_of_scope", self._refuse_out_of_scope)
        g.add_node("plan_tools", self._plan_tools)
        g.add_node("run_tools", self._run_tools)
        g.add_node("no_sells", self._no_sells)
        g.add_node("write_answer", self._write_answer)
        g.add_node("verify", self._verify)
        g.add_node("rewrite", self._rewrite)
        g.add_node("fallback", self._fallback)

        g.add_edge(START, "guard")
        g.add_conditional_edges("guard", lambda s: "refuse" if s["refused"] else "plan_tools")
        g.add_edge("refuse", END)
        g.add_conditional_edges("plan_tools", self._after_plan)
        g.add_edge("refuse_out_of_scope", END)
        g.add_conditional_edges("run_tools",
                                lambda s: "no_sells" if no_sells.no_sell_period(s["tool_results"]) else "write_answer")
        g.add_edge("no_sells", END)
        g.add_conditional_edges("write_answer", lambda s: END if s.get("unavailable") else "verify")
        g.add_conditional_edges("verify", self._after_verify)
        g.add_conditional_edges("rewrite", lambda s: "fallback" if s.get("rewrite_failed") else "verify")
        g.add_edge("fallback", END)
        return g.compile()

    # ---------- 노드 ----------

    def _guard(self, s: AgentState) -> dict:
        return {"refused": should_refuse(s["question"])}

    def _refuse(self, s: AgentState) -> dict:
        return {"answer": refusal_answer(), "answer_source": "RULE", "verified": True,
                "refuse_reason": "INVESTMENT_ADVICE"}

    def _refuse_out_of_scope(self, s: AgentState) -> dict:
        """도구를 부르지 않고 정해진 문구로 거절 (LLM이 쓴 답이 아니라서 검증할 숫자도 없음)"""
        return {"answer": out_of_scope_answer(), "answer_source": "RULE", "verified": True, "refused": True,
                "refuse_reason": "OUT_OF_SCOPE", "plan": []}

    @staticmethod
    def _after_plan(s: AgentState) -> str:
        """범위 밖이면서 도구도 골랐으면 섞인 질문("날씨 어때? 그리고 내 수익은?")으로 보고 도구를 불러요.
        도구를 골랐다는 건 질문에서 매매 기록 부분을 찾았다는 뜻이라, true/false 한 칸보다 더 구체적인 신호예요.
        (plan v2 규칙: 매매 기록 부분이 조금이라도 있으면 out_of_scope=false) 범위 밖 부분은 답 쓰기에서 "모른다"고 짧게 말해요."""
        if s.get("unavailable"):
            return END
        if s.get("out_of_scope") and not s.get("plan"):
            return "refuse_out_of_scope"
        if s.get("out_of_scope"):
            log.info("범위 밖이라면서 도구 %d개를 골라서 섞인 질문으로 처리해요", len(s["plan"]))
        return "run_tools"

    def _plan_tools(self, s: AgentState) -> dict:
        prompt = self._plan_prompt.format(today=s["today"].isoformat(), weekday=WEEKDAYS[s["today"].weekday()],
                                    question=s["question"], tools=TOOL_DESCRIPTIONS, max_calls=MAX_TOOL_CALLS)
        try:
            plan, model, calls = self._call_llm(s, prompt, ToolPlan)
            planned = self._clean_plan(plan, s["today"])
            if planned is None:   # 날짜 형식이 틀렸으면 한 번만 다시 물어요 (LLM 4번째 호출의 여유분)
                plan, model, calls = self._call_llm({**s, "llm_calls": calls}, prompt
                                                    + "\n\n주의: 날짜는 반드시 YYYY-MM-DD 형식이나 빈 문자열이어야 합니다.",
                                                    ToolPlan)
                planned = self._clean_plan(plan, s["today"]) or []
        except LlmUnavailableError as e:
            return {"unavailable": str(e)}
        planned = self._ensure_coin_tool(s["question"], planned)
        return {"plan": planned, "model": model, "llm_calls": calls, "out_of_scope": plan.out_of_scope}

    def _run_tools(self, s: AgentState) -> dict:
        results, used = [], s["tool_calls"]
        for call in s["plan"]:
            if used >= MAX_TOOL_CALLS:
                break
            used += 1
            entry = {"tool": call["tool"], "from": call["from"], "to": call["to"]}
            try:
                output = self._tool(call["tool"], _parse_date(call["from"]), _parse_date(call["to"]), s["user_id"])
                entry["result"], entry["raw"] = output.view, output.raw
            except ToolError as e:
                log.warning("도구 실패: %s", e)
                entry["error"] = "지금은 이 정보를 불러올 수 없어요"
            results.append(entry)
        return {"tool_results": results, "tool_calls": used}

    def _no_sells(self, s: AgentState) -> dict:
        """기간 매도 0건: 손익·수익률·수수료를 말하지 않고, 손익을 계산할 수 있는 가장 최근 매도 날짜와 함께 정해진 문구로 답해요"""
        period_from, period_to = no_sells.no_sell_period(s["tool_results"])
        from_date = _parse_date(period_from)
        to_date = _parse_date(period_to) or s["today"]
        dates = no_sells.sell_dates(s["tool_results"])
        if dates is None:
            dates = self._fetch_sell_dates(from_date, to_date, s["user_id"])
        answer = no_sells.no_sells_answer(from_date, to_date, dates, s["today"])
        return {"answer": answer, "answer_source": "RULE", "verified": True}

    def _fetch_sell_dates(self, from_date: date | None, to_date: date, user_id: str):
        """코인별 도구만 불렀을 때: Spring 요약 API에서 매도 날짜들을 받아 와요 (LLM 아님). 실패하면 None"""
        try:
            raw = self._tool("get_summary", from_date, to_date, user_id).raw
        except ToolError as e:
            log.warning("가장 최근 매도 날짜를 못 받아 왔어요: %s", e)
            return None
        return no_sells.SellDates.from_summary(raw)

    def _write_answer(self, s: AgentState) -> dict:
        try:
            answer, model, calls = self._call_llm(s, self._answer_prompt(s), AgentAnswer)
        except LlmUnavailableError as e:
            return {"unavailable": str(e)}
        return {"answer": answer.answer.strip(), "answer_source": "LLM", "model": model, "llm_calls": calls}

    def _verify(self, s: AgentState) -> dict:
        if not s["verify_enabled"]:
            return {"verified": False, "problems": []}
        dates = [s["today"].isoformat()] + [f"{r['from']} {r['to']}" for r in s["tool_results"]]
        problems = verify_answer(s["answer"], self._tool_text(s), s["question"], dates)
        if self.coin_checks:
            problems += verify_coin_names(s["answer"], self._catalog().find,
                                          coin_names.coin_rows(s["tool_results"]))
        return {"verified": not problems, "problems": problems}

    def _after_verify(self, s: AgentState) -> str:
        if not s["verify_enabled"] or s["verified"]:
            return END
        can_rewrite = (s["rewrites"] == 0 and s["llm_calls"] < MAX_LLM_CALLS
                       and remaining_seconds(s["deadline"]) >= MIN_SECONDS_FOR_REWRITE)
        return "rewrite" if can_rewrite else "fallback"

    def _rewrite(self, s: AgentState) -> dict:
        feedback = "\n".join(f"- {p}" for p in s["problems"])
        prompt = (self._answer_prompt(s)
                  + f"\n\n<이전 답>\n{s['answer']}\n</이전 답>\n\n"
                  + f"<고칠 점>\n{feedback}\n</고칠 점>\n\n"
                  + "위 문제를 고쳐서 답을 다시 쓰세요. 숫자는 도구 결과에 있는 그대로만 씁니다.")
        try:
            answer, model, calls = self._call_llm(s, prompt, AgentAnswer)
        except LlmUnavailableError as e:
            log.warning("다시 쓰기 실패: %s", e)
            return {"rewrites": 1, "rewrite_failed": True}
        return {"answer": answer.answer.strip(), "answer_source": "LLM", "model": model, "llm_calls": calls,
                "rewrites": 1}

    def _fallback(self, s: AgentState) -> dict:
        """두 번째 검증도 실패: 권유 표현이 있으면 답을 버리고, 숫자 문제면 답은 두고 verified=false"""
        if any("투자 권유" in p for p in s["problems"]):
            return {"answer": SAFE_ANSWER, "answer_source": "RULE", "verified": False}   # LLM 답을 버리고 정해진 문구
        if any(COIN_NAME_PROBLEM in p for p in s["problems"]):
            # 맞는 숫자를 틀린 코인 이름으로 부르는 답은 사용자가 알아채기 어려워서, 답을 버리고 정해진 문구
            return {"answer": COIN_FALLBACK_ANSWER, "answer_source": "RULE", "verified": False}
        return {"verified": False}

    # ---------- 도우미 ----------

    def _catalog(self) -> coin_names.CoinCatalog:
        return (self._coins or coin_names.get_catalog)()

    def _ensure_coin_tool(self, question: str, planned: list[dict]) -> list[dict]:
        """질문에 코인 이름이 있는데 코인별 도구가 없으면 코드가 get_by_market을 넣어요.
        (LLM이 "내 비트코인 손익"에 전체 요약만 고르면, 답에서 전체 손익을 비트코인 손익처럼 말하게 돼요)
        - 도구를 하나도 안 골랐으면(범위 밖 거절) 건드리지 않아요: "비트코인 시세" 같은 질문을 답하게 만들면 안 돼서요
        - 기간은 LLM이 고른 기간을 그대로 써요. 도구 한도가 꽉 찼으면 전체 요약 자리를 바꿔요"""
        if not self.coin_checks or not planned or any(c["tool"] in COIN_TOOLS for c in planned):
            return planned
        mentioned = self._catalog().find(question)
        if not mentioned:
            return planned
        period = next((c for c in planned if takes_period(c["tool"])), {"from": "", "to": ""})
        added = {"tool": "get_by_market", "from": period["from"], "to": period["to"]}
        log.info("질문에 코인 이름(%s)이 있는데 코인별 도구가 없어서 get_by_market을 넣어요", ",".join(mentioned))
        if len(planned) < MAX_TOOL_CALLS:
            return [*planned, added]
        index = next((i for i, c in enumerate(planned) if c["tool"] == "get_summary"), len(planned) - 1)
        return [*planned[:index], added, *planned[index + 1:]]

    def _call_llm(self, s: AgentState, prompt: str, schema: type[BaseModel]) -> tuple[BaseModel, str, int]:
        if s["llm_calls"] >= MAX_LLM_CALLS:
            raise _BudgetExceeded(f"LLM 호출 한도({MAX_LLM_CALLS}번)를 다 썼어요")
        parsed, model = self._llm(prompt, schema, deadline=s["deadline"])
        return parsed, model, s["llm_calls"] + 1

    @staticmethod
    def _clean_plan(plan: ToolPlan, today: date) -> list[dict] | None:
        """중복 제거, 미래 날짜는 오늘로, from > to면 서로 바꿈. 날짜 형식이 틀리면 None"""
        cleaned, seen = [], set()
        for call in plan.calls:
            start, end = _parse_date(call.from_date), _parse_date(call.to_date)
            if (call.from_date and start is None) or (call.to_date and end is None):
                return None
            if end and end > today:
                end = today
            if start and start > today:
                start = today
            if start and end and start > end:
                start, end = end, start
            key = (call.tool, start, end)
            if key in seen:
                continue
            seen.add(key)
            cleaned.append({"tool": call.tool,
                            "from": start.isoformat() if start else "",
                            "to": end.isoformat() if end else ""})
        return cleaned[:MAX_TOOL_CALLS]

    @staticmethod
    def _tool_text(s: AgentState) -> str:
        shown = []
        for r in s["tool_results"]:
            period = f"{r['from'] or '처음'} ~ {r['to'] or '오늘'}"
            shown.append({"도구": r["tool"], "조회 기간": period,
                          "결과": r.get("result", r.get("error"))})
        return json.dumps(shown, ensure_ascii=False, indent=2) if shown else "(도구를 부르지 않았어요)"

    def _answer_prompt(self, s: AgentState) -> str:
        return ANSWER_PROMPT.format(today=s["today"].isoformat(), weekday=WEEKDAYS[s["today"].weekday()],
                                    question=s["question"], tool_results=self._tool_text(s))


_default_agent: TradeJournalAgent | None = None


def get_agent() -> TradeJournalAgent:
    """API에서 쓰는 에이전트 (한 번만 만들어요)"""
    global _default_agent
    if _default_agent is None:
        _default_agent = TradeJournalAgent()
    return _default_agent


__all__ = ["TradeJournalAgent", "get_agent", "UNAVAILABLE_MESSAGE", "MAX_LLM_CALLS", "MAX_TOOL_CALLS"]
