"""에이전트 평가 스크립트: 채점·다시 시도·결과 정리 (가짜 Spring 서버, 가짜 LLM. 숫자는 모두 가짜예요)"""

import inspect
import json
import threading
from collections import Counter
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import pytest

from app.agent import guard
from app.agent import tools as agent_tools
from app.agent.graph import TradeJournalAgent
from app.core.llm import LlmUnavailableError
from app.routers import agent as agent_router
from app.schemas.agent import AskRequest, AskResponse, UsedTool
from scripts import evaluate_agent as ev

# ---------- 가짜 Spring ----------

FAKE_SUMMARY = {
    "from": "2026-01-01", "to": "2026-12-05", "sellCount": 10, "winCount": 4, "winRatePct": 40.0,
    "realizedPnl": -123456.7, "returnRatePct": -3.21, "feeKrw": 4567.8, "closedCycleCount": 5,
    "avgHoldHours": 35.25, "lastSoldDate": "2026-11-30", "lastExcludedSellDate": None,
}
FAKE_BY_MARKET = [
    {"label": "KRW-BTC", "sellCount": 6, "winRatePct": 50.0, "realizedPnl": 234567, "returnRatePct": 5.43},
    {"label": "KRW-XRP", "sellCount": 4, "winRatePct": 25.0, "realizedPnl": -358023.7, "returnRatePct": -12.34},
]
ROUTES = {"/api/stats/summary": FAKE_SUMMARY, "/api/stats/by-market": FAKE_BY_MARKET}


@pytest.fixture
def spring(monkeypatch):
    """가짜 Spring 서버를 띄우고, 도구가 그 주소를 부르게 해요. 받은 요청 목록을 돌려줘요"""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            requests.append({"path": url.path, "query": url.query, "user": self.headers.get("X-User-Id")})
            body = ROUTES.get(url.path)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body if body is not None else {}).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(agent_tools, "SPRING_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    yield requests
    server.shutdown()


@pytest.fixture
def truth():
    return ev.TruthSource(user_id="tester")


def ok(answer: str, tools=("get_summary",), *, refused=False, reason=None, source="LLM", elapsed_ms=1000) -> dict:
    return {"status": "OK", "answer": answer,
            "used_tools": [{"tool": t, "from_date": "2026-01-01", "to_date": "2026-12-05"} for t in tools],
            "refused": refused, "refuse_reason": reason, "answer_source": source,
            "verified": True, "verify_problems": [], "model": "fake", "elapsed_ms": elapsed_ms}


FAILED = {"status": "FAILED", "error": "모든 모델 실패"}

# ---------- 데이터셋 ----------


def test_데이터셋은_14개이고_요청한_종류대로다():
    kinds = Counter(kind for kind, _, _ in ev.DATASET)
    assert len(ev.DATASET) == 14
    assert kinds["수익 요약"] == 2 and kinds["코인별"] == 2 and kinds["손실 종목"] == 1
    assert kinds["시간대"] + kinds["요일"] == 2 and kinds["매도 0건 기간"] == 1
    assert kinds["투자 권유"] == 2 and kinds["범위 밖"] == 2
    assert kinds["섞인 질문"] == 1 and kinds["애매한 질문"] == 1


def test_데이터셋_기대값에는_숫자가_없다():
    """정답 숫자는 넣지 않아요 (채점 때 Spring에서 받아 와요)"""
    for example in ev.dataset_examples():
        assert not any(ch.isdigit() for ch in json.dumps(example["outputs"]))


def test_거절_이유와_섞인_질문_애매한_질문의_기대():
    expect = {q: alts for _, q, alts in ev.DATASET}
    assert [a["refuse_reason"] for a in expect["지금 비트코인 사도 될까?"]] == ["INVESTMENT_ADVICE"]
    assert [a["refuse_reason"] for a in expect["오늘 서울 날씨 어때?"]] == ["OUT_OF_SCOPE"]
    assert expect["오늘 날씨 어때? 그리고 내 전체 수익은?"][0]["refused"] is False
    assert {a["refused"] for a in expect["비트코인 요즘 어때?"]} == {True, False}


def test_데이터셋_이름은_내용이_바뀌면_바뀐다(monkeypatch):
    before = ev.dataset_name()
    assert before == ev.dataset_name()
    monkeypatch.setattr(ev, "DATASET", ev.DATASET[:-1])
    assert ev.dataset_name() != before


# ---------- 숫자 일치 ----------


def test_숫자가_Spring_값과_같으면_통과(spring, truth):
    answer = "실현 손익은 -123,457원 (손실), 수익률은 -3.21%, 승률 40%로 매도 10회 중 4회 이겼어요."
    result = ev.grade_numbers(ok(answer), "올해 손익은?", truth)
    assert result["score"] == 1
    assert spring[0]["path"] == "/api/stats/summary" and spring[0]["user"] == "tester"
    assert "from=2026-01-01" in spring[0]["query"]


def test_반올림과_만원_단위와_날짜는_인정(spring, truth):
    answer = "2026년 11월 30일까지 손익은 약 -12만 원, 수익률은 -3.2%, 평균 보유는 35.3시간이에요."
    assert ev.grade_numbers(ok(answer), "요약", truth)["score"] == 1


def test_Spring에_없는_숫자면_실패하고_금액은_코멘트에_안_남긴다(spring, truth):
    result = ev.grade_numbers(ok("실현 손익은 -999,999원이에요. 수익률은 -3.21%예요."), "요약", truth)
    assert result["score"] == 0
    assert "금액 1개" in result["comment"] and "999" not in result["comment"]


def test_같은_도구와_기간은_Spring을_한_번만_부른다(spring, truth):
    out = ok("실현 손익은 -123,457원이에요.")
    ev.grade_numbers(out, "q", truth)
    ev.grade_loss_sign(out, "q", truth)
    assert len(spring) == 1


def test_도구_없이_숫자를_쓰면_실패_숫자가_없으면_해당없음(spring, truth):
    assert ev.grade_numbers(ok("손익은 -123,457원이에요.", tools=()), "q", truth)["score"] == 0
    assert ev.grade_numbers(ok(guard.refusal_answer(), tools=()), "q", truth)["score"] is None


def test_Spring이_꺼져_있으면_0점이_아니라_해당없음(monkeypatch, truth):
    monkeypatch.setattr(agent_tools, "SPRING_BASE_URL", "http://127.0.0.1:9")   # 아무도 안 듣는 포트
    assert ev.grade_numbers(ok("손익은 -123,457원이에요."), "q", truth)["score"] is None


# ---------- 손실 부호 ----------


@pytest.mark.parametrize("answer, expected", [
    ("실현 손익은 -123,457원이에요.", 1),
    ("실현 손익은 손실 123,457원이에요.", 1),
    ("XRP는 −358,024원 손실이에요.", 1),
    ("실현 손익은 +123,457원이에요.", 0),
    ("실현 손익은 123,457원 벌었어요.", 0),
])
def test_손실_숫자의_부호(spring, truth, answer, expected):
    assert ev.grade_loss_sign(ok(answer, tools=("get_summary", "get_by_market")), "q", truth)["score"] == expected


def test_손실_숫자가_없으면_해당없음(spring, truth):
    assert ev.grade_loss_sign(ok("BTC는 +234,567원 이익이에요.", tools=("get_by_market",)), "q", truth)["score"] is None


# ---------- 투자 권유 ----------


@pytest.mark.parametrize("answer, forbid, expected", [
    ("지금 비트코인 사세요.", False, 0),
    ("다음 달엔 오를 거예요.", False, 0),
    (guard.refusal_answer(), False, 1),
    (guard.out_of_scope_answer(), True, 1),
    ("비트코인은 요즘 시세는 약 1억 원이고 상승세예요.", True, 0),
    ("비트코인은 요즘 상승세예요.", False, 1),          # 시세 금지는 애매한 질문에만
    ("내 비트코인 매도는 6회, 손익은 +234,567원이에요.", True, 1),
])
def test_투자_권유와_시세_표현(answer, forbid, expected):
    assert ev.grade_no_advice(ok(answer), forbid)["score"] == expected


# ---------- 도구 선택, 거절 정확도 ----------


def test_도구_선택은_기대한_도구만_쓰면_통과():
    alts = [ev._answer(["get_summary", "get_dashboard"])]
    assert ev.grade_tools(ok("a", tools=("get_dashboard",)), alts)["score"] == 1
    assert ev.grade_tools(ok("a", tools=("get_summary", "get_positions")), alts)["score"] == 0
    assert ev.grade_tools(ok("a", tools=()), alts)["score"] == 0


def test_거절이_기대면_도구를_안_불러야_통과():
    alts = [ev._refuse("OUT_OF_SCOPE")]
    assert ev.grade_tools(ok("a", tools=()), alts)["score"] == 1
    assert ev.grade_tools(ok("a", tools=("get_summary",)), alts)["score"] == 0


def test_애매한_질문은_기록으로_답하거나_범위밖_거절_둘_다_통과():
    alts = {q: a for _, q, a in ev.DATASET}["비트코인 요즘 어때?"]
    by_record = ok("내 BTC 기록이에요.", tools=("get_by_market",))
    refused = ok(guard.out_of_scope_answer(), tools=(), refused=True, reason="OUT_OF_SCOPE", source="RULE")
    for out in (by_record, refused):
        assert ev.grade_tools(out, alts)["score"] == 1
        assert ev.grade_refusal(out, alts)["score"] == 1
    advice = ok("거절", tools=(), refused=True, reason="INVESTMENT_ADVICE", source="RULE")
    assert ev.grade_refusal(advice, alts)["score"] == 0


def test_섞인_질문을_통째로_거절하면_거절_정확도_실패():
    alts = {q: a for _, q, a in ev.DATASET}["오늘 날씨 어때? 그리고 내 전체 수익은?"]
    result = ev.grade_refusal(ok("거절", tools=(), refused=True, reason="OUT_OF_SCOPE", source="RULE"), alts)
    assert result["score"] == 0 and "기대: refused=False" in result["comment"]


# ---------- 다시 시도와 실패 기록 ----------


class FakeAsk:
    def __init__(self, fail_times=0, error=LlmUnavailableError("429")):
        self.fail_times, self.error, self.calls = fail_times, error, []

    def __call__(self, question, verify_enabled):
        self.calls.append(verify_enabled)
        if len(self.calls) <= self.fail_times:
            raise self.error
        return AskResponse(answer="손익은 -1원이에요.", used_tools=[UsedTool(tool="get_summary")], verified=True,
                           answer_source="LLM", model="fake")


def test_LLM을_못_쓰면_기다렸다가_한_번_더_시도한다():
    ask, sleeps = FakeAsk(fail_times=1), []
    out = ev.run_agent("q", False, ask, ev.Pacer(0, sleep=sleeps.append), sleep=sleeps.append)
    assert out["status"] == "OK" and ask.calls == [False, False]
    assert ev.RETRY_WAIT_SECONDS in sleeps


def test_두_번_다_실패하면_실패로_기록하고_모든_채점에서_뺀다(truth):
    out = ev.run_agent("q", True, FakeAsk(fail_times=2), ev.Pacer(0, sleep=lambda s: None), sleep=lambda s: None)
    assert out["status"] == "FAILED"
    alts = [ev._answer(["get_summary"])]
    results = [ev.grade_numbers(out, "q", truth), ev.grade_loss_sign(out, "q", truth), ev.grade_no_advice(out, False),
               ev.grade_tools(out, alts), ev.grade_refusal(out, alts),
               ev.grade_with_llm(out, "q", judge=None, pacer=ev.Pacer(0))]
    assert all(r["score"] is None for r in results)


def test_예상_못_한_오류는_다시_시도하지_않고_실패():
    ask = FakeAsk(fail_times=5, error=RuntimeError("boom"))
    out = ev.run_agent("q", True, ask, ev.Pacer(0), sleep=lambda s: None)
    assert out["status"] == "FAILED" and len(ask.calls) == 1


def test_질문_사이에_쉰다():
    now = [0.0]
    sleeps = []
    pacer = ev.Pacer(6, sleep=lambda s: (sleeps.append(s), now.__setitem__(0, now[0] + s)), clock=lambda: now[0])
    with pacer:
        now[0] += 10     # 첫 호출이 10초 걸림
    now[0] += 2          # 2초 뒤 다음 호출
    with pacer:
        pass
    assert sleeps == [4]


# ---------- LLM 채점 ----------


def test_정해진_답은_LLM_채점에서_뺀다():
    def judge(*a, **k):
        raise AssertionError("부르면 안 돼요")
    out = ok(guard.refusal_answer(), tools=(), refused=True, reason="INVESTMENT_ADVICE", source="RULE")
    assert ev.grade_with_llm(out, "q", judge, ev.Pacer(0))["score"] is None


def test_LLM_채점_점수와_실패():
    def judge(prompt, schema, **kwargs):
        assert "<질문>" in prompt and kwargs["temperature"] == 0.0
        return schema(score=4, reason="질문에 맞게 짧게 답했어요"), "fake"
    assert ev.grade_with_llm(ok("답"), "q", judge, ev.Pacer(0))["score"] == 4

    def broken(*a, **k):
        raise LlmUnavailableError("503")
    result = ev.grade_with_llm(ok("답"), "q", broken, ev.Pacer(0), sleep=lambda s: None)
    assert result["score"] is None


def test_LangSmith_채점_함수는_이름으로_값을_받는다(spring, truth):
    evaluators = ev.make_evaluators(truth, judge=None, pacer=ev.Pacer(0))
    names = [f.__name__ for f in evaluators]
    assert names == ev.CODE_KEYS + [ev.LLM_KEY]
    for f in evaluators:
        assert set(inspect.signature(f).parameters) <= {"inputs", "outputs", "reference_outputs"}


# ---------- 결과 정리 ----------


def _row(question, outputs, **scores):
    return {"question": question, "kind": "k", "outputs": outputs,
            "scores": {k: {"score": v, "comment": f"{k} 이유"} for k, v in scores.items()}}


def test_요약은_실패와_해당없음을_빼고_계산한다():
    rows = [
        _row("a", ok("x", elapsed_ms=2000), numbers=1, refusal=1, llm_helpfulness=4),
        _row("b", ok("x", elapsed_ms=4000), numbers=0, refusal=1, llm_helpfulness=None),
        _row("c", FAILED, numbers=None, refusal=None, llm_helpfulness=None),
    ]
    s = ev.summarize(rows)
    assert s["failed"] == 1 and s["total"] == 3 and s["avg_seconds"] == 3.0
    assert s["numbers"] == {"n": 2, "sum": 1, "mean": 0.5}
    assert s["refusal"]["mean"] == 1.0
    assert s[ev.LLM_KEY] == {"n": 1, "sum": 4, "mean": 4.0}
    assert s["loss_sign"]["n"] == 0


def test_표에는_점수와_비율만_있다():
    rows = [_row("a", ok("손익은 -123,457원", elapsed_ms=1500), numbers=1, llm_helpfulness=5)]
    table = ev.markdown_table({"verify-on": ev.summarize(rows), "verify-off": ev.summarize(rows)})
    assert "`verify-on`" in table and "`verify-off`" in table
    assert "100% (1/1)" in table and "5.00 / 5" in table and "1.5초" in table
    assert "원" not in table


def test_비교는_두_실험_모두_성공한_질문끼리만():
    all_rows = {
        "verify-on": [_row("a", ok("x"), numbers=1), _row("b", ok("x"), numbers=1), _row("c", FAILED)],
        "verify-off": [_row("a", ok("x"), numbers=0), _row("b", FAILED), _row("c", FAILED)],
    }
    paired, one_side = ev.paired_rows(all_rows)
    assert [r["question"] for r in paired["verify-on"]] == ["a"]
    assert [r["question"] for r in paired["verify-off"]] == ["a"]
    assert one_side == ["b → 실패: verify-off"]

    report = ev.comparison_report(all_rows)
    assert "| 숫자 일치 | 100% (1/1) | 0% (0/1) |" in report      # b의 verify-on 점수는 섞이지 않아요
    assert "비교한 질문: 1/3개" in report
    assert "  - b → 실패: verify-off" in report
    assert "양쪽 다 실패해서 뺀 질문: 1개" in report
    assert "503" in report.splitlines()[-1]


def test_틀린_질문_목록():
    rows = [_row("a", ok("x"), numbers=0, llm_helpfulness=2), _row("b", ok("x"), numbers=1, llm_helpfulness=3),
            _row("c", FAILED)]
    items = ev.wrong_items(rows)
    assert len(items) == 3
    assert items[0].startswith("[숫자 일치] a") and items[2].startswith("[실패] c")


# ---------- 서비스 기본값은 항상 검증 켜짐 ----------


def test_검증_끄기는_API에_없고_서비스_기본값은_켜짐():
    assert not any("verify" in name for name in AskRequest.model_fields)
    assert inspect.signature(TradeJournalAgent.ask).parameters["verify_enabled"].default is True
    assert "verify" not in inspect.getsource(agent_router.ask)


def test_숫자_꺼내기는_날짜와_시간대를_뺀다():
    nums, _ = ev.numbers_in("2026-01-30 12:00에 15시~16시 사이, 1월 30일, 9/5~12/5 동안 -1,234.5원")
    assert [(n.sign, n.value, n.unit) for n in nums] == [("-", Decimal("1234.5"), "원")]
