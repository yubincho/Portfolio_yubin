"""도구 결과 글자(views)와 LLM 남은 시간 처리(llm) 테스트. 숫자는 모두 가짜예요."""

import time

import pytest

from app.agent import views
from app.core import llm


def test_요약에_이긴_횟수와_진_횟수가_들어간다():
    v = views.summary_view({"from": "2026-01-01", "to": "2026-06-30", "sellCount": 11, "winCount": 2,
                            "winRatePct": 18.18, "realizedPnl": -123456.4, "returnRatePct": -1.23,
                            "feeKrw": 45678.2, "closedCycleCount": 10, "avgHoldHours": 12.5})
    assert v["이긴 횟수"] == "2회" and v["진 횟수"] == "9회"
    assert v["실현 손익"] == "-123,456원 (손실)"
    assert v["평균 보유 시간"] == "12.5시간"


def test_코인별에도_승률로_이긴_횟수와_진_횟수를_되돌린다():
    rows = views.by_market_view([{"key": "KRW-AAA", "label": "AAA", "sellCount": 7, "winRatePct": 42.86,
                                  "realizedPnl": 7890, "returnRatePct": 4.56}])
    assert rows[0]["이긴 횟수"] == "3회" and rows[0]["진 횟수"] == "4회"


def test_보유_현황은_수량의_불필요한_0을_뗀다():
    rows = views.positions_view([{"market": "KRW-AAA", "quantity": 6.0, "avgBuyPrice": 1234.5,
                                  "startedAt": "2026-06-05T15:03:50Z", "buyCount": 1}])
    assert rows[0]["보유 수량"] == "6개"
    assert rows[0]["평균 매수가"] == "1,234.5원"
    assert rows[0]["처음 산 시각 (한국 시간)"] == "2026-06-06 00:03"


def test_매도가_없는_기간은_빈_목록_대신_안내_글자를_준다():
    # 빈 목록이면 LLM이 "불러오지 못했다"로 오해해서 실제 답이 틀렸던 사례
    assert views.by_market_view([]) == views.NO_SELLS


class _Always503:
    class models:
        calls = 0

        @classmethod
        def generate_content(cls, **kwargs):
            cls.calls += 1
            err = Exception("busy")
            err.code = 503
            raise err


@pytest.fixture(autouse=True)
def _clear_cooldown():
    llm._cooldown_until.clear()
    yield
    llm._cooldown_until.clear()


def test_남은_시간이_부족하면_다음_모델로_넘어가지_않고_멈춘다(monkeypatch):
    monkeypatch.setattr(llm, "_client", _Always503)
    monkeypatch.setattr(llm, "GEMINI_MODELS", ["m1", "m2", "m3"])
    _Always503.models.calls = 0

    with pytest.raises(llm.LlmUnavailableError, match="시간 부족"):
        llm.generate_structured("질문", dict, deadline=time.monotonic() + 2)   # 2초 < 최소 5초
    assert _Always503.models.calls == 0


def test_시간이_충분하면_모든_모델을_시도한다(monkeypatch):
    monkeypatch.setattr(llm, "_client", _Always503)
    monkeypatch.setattr(llm, "GEMINI_MODELS", ["m1", "m2", "m3"])
    _Always503.models.calls = 0

    with pytest.raises(llm.LlmUnavailableError):
        llm.generate_structured("질문", dict, deadline=time.monotonic() + 60)
    assert _Always503.models.calls == 3


class _FailFirstModel:
    """m1은 503, 나머지는 성공하는 가짜 클라이언트"""

    class models:
        called: list[str] = []

        @classmethod
        def generate_content(cls, *, model, **kwargs):
            cls.called.append(model)
            if model == "m1":
                err = Exception("busy")
                err.code = 503
                raise err

            class Response:
                parsed = {"ok": True}
            return Response()


def test_실패한_모델은_5분_동안_건너뛴다(monkeypatch):
    monkeypatch.setattr(llm, "_client", _FailFirstModel)
    monkeypatch.setattr(llm, "GEMINI_MODELS", ["m1", "m2"])
    _FailFirstModel.models.called = []

    assert llm.generate_structured("질문", dict)[1] == "m2"     # m1 실패 → m2
    assert llm.generate_structured("질문", dict)[1] == "m2"     # m1은 건너뜀
    assert _FailFirstModel.models.called == ["m1", "m2", "m2"]


def test_5분이_지나면_실패했던_모델도_다시_시도한다(monkeypatch):
    monkeypatch.setattr(llm, "_client", _FailFirstModel)
    monkeypatch.setattr(llm, "GEMINI_MODELS", ["m1", "m2"])
    _FailFirstModel.models.called = []
    llm._cooldown_until["m1"] = time.monotonic() - 1    # 건너뛰기 시간이 이미 지남

    llm.generate_structured("질문", dict)
    assert _FailFirstModel.models.called[0] == "m1"


def test_모든_모델이_건너뛰기_중이어도_한_번은_시도한다(monkeypatch):
    monkeypatch.setattr(llm, "_client", _Always503)
    monkeypatch.setattr(llm, "GEMINI_MODELS", ["m1", "m2"])
    _Always503.models.calls = 0
    for m in ["m1", "m2"]:
        llm._cooldown_until[m] = time.monotonic() + 300

    with pytest.raises(llm.LlmUnavailableError):
        llm.generate_structured("질문", dict)
    assert _Always503.models.calls == 2


def test_구글_쪽_시간_초과_504도_다음_모델로_넘어간다(monkeypatch):
    class _First504:
        class models:
            called: list[str] = []

            @classmethod
            def generate_content(cls, *, model, **kwargs):
                cls.called.append(model)
                if model == "m1":
                    err = Exception("DEADLINE_EXCEEDED")
                    err.code = 504
                    raise err

                class Response:
                    parsed = {"ok": True}
                return Response()

    monkeypatch.setattr(llm, "_client", _First504)
    monkeypatch.setattr(llm, "GEMINI_MODELS", ["m1", "m2"])
    assert llm.generate_structured("질문", dict)[1] == "m2"
