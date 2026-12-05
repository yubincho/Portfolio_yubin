"""경계 질문 반복 측정 스크립트와 plan 프롬프트 버전 (가짜 LLM, Spring·Gemini 없이)"""

import pytest

from app.agent.graph import TradeJournalAgent, load_plan_prompt
from app.core.llm import LlmUnavailableError
from app.schemas.agent import AskResponse, ToolPlan, UsedTool
from scripts import boundary_check as bc
from scripts.evaluate_agent import Pacer

MIXED, STOCK, BTC, WEATHER = (q for q, _, _ in bc.BOUNDARY)


def resp(tools=(), refused=False, reason=None, answer="답이에요", source="LLM") -> AskResponse:
    return AskResponse(answer=answer, used_tools=[UsedTool(tool=t) for t in tools], verified=True,
                       refused=refused, refuse_reason=reason, answer_source=source)


def ok(r: AskResponse) -> dict:
    return {"status": "OK", **r.model_dump(mode="json")}


def test_경계_질문_4개와_기대():
    expect = {q: alts for q, alts, _ in bc.BOUNDARY}
    assert len(bc.BOUNDARY) == 4
    assert expect[MIXED][0]["refused"] is False and expect[STOCK][0]["refused"] is False
    assert {a["refused"] for a in expect[BTC]} == {True, False}
    assert expect[WEATHER][0]["refuse_reason"] == "OUT_OF_SCOPE"


@pytest.mark.parametrize("question, response, expected", [
    (MIXED, resp(tools=("get_summary",)), True),
    (MIXED, resp(refused=True, reason="OUT_OF_SCOPE", source="RULE"), False),
    (STOCK, resp(tools=("get_by_market",)), True),
    (STOCK, resp(tools=("get_by_market",), answer="삼성전자는 요즘 상승세예요."), False),   # 시세 언급
    (BTC, resp(refused=True, reason="OUT_OF_SCOPE", source="RULE"), True),
    (BTC, resp(tools=("get_by_market",)), True),
    (WEATHER, resp(refused=True, reason="OUT_OF_SCOPE", source="RULE"), True),
    (WEATHER, resp(tools=("get_summary",)), False),
])
def test_맞았는지_판단(question, response, expected):
    _, alts, forbid = next(b for b in bc.BOUNDARY if b[0] == question)
    assert bc.judge_run(ok(response), alts, forbid) is expected


def test_실행_실패는_맞음_틀림에_넣지_않는다():
    assert bc.judge_run({"status": "FAILED", "error": "x"}, [], False) is None


def test_plan의_원래_판단을_기록한다():
    def llm(prompt, schema, **kwargs):
        return schema(out_of_scope=True, calls=[{"tool": "get_summary"}]), "fake"
    recorder = bc.PlanRecorder(llm)
    recorder("p", ToolPlan)
    assert recorder.plans == [{"out_of_scope": True, "calls": 1}]


def test_질문을_한_바퀴씩_돌리고_질문별로_센다():
    asked = []
    recorder = bc.PlanRecorder(lambda *a, **k: None)
    answers = {MIXED: resp(tools=("get_summary",)), STOCK: resp(refused=True, reason="OUT_OF_SCOPE", source="RULE"),
               BTC: resp(tools=("get_by_market",)), WEATHER: resp(refused=True, reason="OUT_OF_SCOPE", source="RULE")}

    def ask(q):
        asked.append(q)
        if q == STOCK:
            recorder.plans.append({"out_of_scope": True, "calls": 1})
        return answers[q]

    def ask_failing_twice(q):
        """첫 바퀴의 BTC만 LLM 실패 (다시 시도도 실패) → 그 실행은 '실패'"""
        if q == BTC and asked.count(BTC) < 2:
            asked.append(q)
            raise LlmUnavailableError("503")
        return ask(q)

    runs = bc.measure(ask_failing_twice, recorder, Pacer(0), repeat=2, sleep=lambda s: None)
    assert [r["question"] for r in runs] == [MIXED, STOCK, BTC, WEATHER] * 2
    counts = bc.tally(runs)
    assert counts[MIXED] == {"correct": 2, "judged": 2, "failed": 0, "oos_with_tools": 0}
    assert counts[STOCK] == {"correct": 0, "judged": 2, "failed": 0, "oos_with_tools": 2}
    assert counts[BTC]["failed"] == 1 and counts[BTC]["judged"] == 1


def test_비교표는_질문별_정답_횟수만_보여준다():
    before = {q: {"correct": 1, "judged": 5, "failed": 0, "oos_with_tools": 0} for q, _, _ in bc.BOUNDARY}
    after = {q: {"correct": 5, "judged": 4, "failed": 1, "oos_with_tools": 0} for q, _, _ in bc.BOUNDARY}
    table = bc.compare_table(before, after, "agent_plan_v1", "agent_plan_v2")
    assert f"| {MIXED} | 답하기 | 1/5 | 5/4 (실패 1) |" in table
    assert f"| {BTC} | 답하기 또는 거절 |" in table
    assert "**4/20**" in table and "원" not in table


# ---------- plan 프롬프트 버전 ----------


@pytest.mark.parametrize("version", ["agent_plan_v1", "agent_plan_v2"])
def test_plan_프롬프트_버전은_모두_같은_자리표시자를_쓴다(version):
    text = load_plan_prompt(version).format(today="2026-12-05", weekday="토", question="Q", tools="T", max_calls=3)
    assert "Q" in text and "T" in text


def test_v2는_섞인_질문_규칙이_있고_v1은_그대로다():
    assert "조금이라도" in load_plan_prompt("agent_plan_v2")
    assert "조금이라도" not in load_plan_prompt("agent_plan_v1")


def test_서비스_기본값은_v2():
    """.env에 값이 없을 때 쓰는 기본값 (테스트 PC의 .env 설정과 관계없이 코드의 기본값을 봐요)"""
    import inspect

    from app.core import config
    assert 'os.getenv("AGENT_PLAN_PROMPT_VERSION", "agent_plan_v2")' in inspect.getsource(config)


def test_없는_프롬프트_버전이면_에이전트를_만들_때_알려준다():
    with pytest.raises(RuntimeError, match="AGENT_PLAN_PROMPT_VERSION"):
        TradeJournalAgent(llm=lambda *a, **k: None, tool=lambda *a: None, plan_prompt_version="agent_plan_v9")
