"""no_sells: 기간 매도 0건 판단과 정해진 문구 (LLM 없음)"""

from datetime import date

from app.agent.no_sells import UNKNOWN, last_sold_date, no_sell_period, no_sells_answer

TODAY = date(2026, 12, 5)


def _r(tool, raw, frm="2026-09-05", to="2026-12-05"):
    return {"tool": tool, "from": frm, "to": to, "raw": raw}


def test_요약_매도_0건이면_기간을_돌려준다():
    assert no_sell_period([_r("get_summary", {"sellCount": 0})]) == ("2026-09-05", "2026-12-05")


def test_코인별_빈_목록과_대시보드_0건도_0건으로_본다():
    assert no_sell_period([_r("get_by_market", [])]) is not None
    assert no_sell_period([_r("get_dashboard", {"summary": {"sellCount": 0}})]) is not None


def test_매도가_있거나_다른_도구가_섞이거나_실패하거나_기간이_다르면_None():
    assert no_sell_period([]) is None
    assert no_sell_period([_r("get_summary", {"sellCount": 3})]) is None
    assert no_sell_period([_r("get_summary", {"sellCount": 0}), _r("get_positions", [])]) is None
    assert no_sell_period([{"tool": "get_summary", "from": None, "to": "2026-12-05", "error": "x"}]) is None
    assert no_sell_period([_r("get_summary", {"sellCount": 0}),
                           _r("get_summary", {"sellCount": 0}, frm="2026-01-01")]) is None


def test_가장_최근_매도_날짜_읽기():
    assert last_sold_date([_r("get_summary", {"lastSoldDate": "2026-01-30"})]) == date(2026, 1, 30)
    assert last_sold_date([_r("get_dashboard", {"summary": {"lastSoldDate": None}})]) is None
    assert last_sold_date([_r("get_by_market", [])]) == UNKNOWN


def test_문구_올해와_다른_해와_처음부터():
    assert no_sells_answer(date(2026, 9, 5), TODAY, date(2026, 1, 30), TODAY) == (
        "이 기간(9/5~12/5)에는 매도 기록이 없어요. 가장 최근 매도는 1월 30일이에요. 기간을 넓혀서 물어보시겠어요?")
    assert no_sells_answer(date(2025, 12, 1), date(2025, 12, 31), date(2025, 6, 1), TODAY) == (
        "이 기간(2025/12/1~2025/12/31)에는 매도 기록이 없어요. 가장 최근 매도는 2025년 6월 1일이에요. "
        "기간을 넓혀서 물어보시겠어요?")
    assert no_sells_answer(date(2026, 9, 5), TODAY, UNKNOWN, TODAY) == (
        "이 기간(9/5~12/5)에는 매도 기록이 없어요. 기간을 넓혀서 물어보시겠어요?")


def test_한_번도_판_적이_없으면_기간을_넓히라고_하지_않는다():
    answer = no_sells_answer(None, TODAY, None, TODAY)
    assert answer == "12월 5일까지는 아직 매도 기록이 없어요. 코인을 판 뒤에 다시 물어봐 주세요."
    assert "넓혀" not in answer
