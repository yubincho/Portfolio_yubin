"""no_sells: 기간 매도 0건 판단과 정해진 문구 (LLM 없음)"""

from datetime import date

from app.agent.no_sells import EXCLUDED_NOTE, SellDates, no_sell_period, no_sells_answer, sell_dates

TODAY = date(2026, 12, 5)
SEP5, JAN30, JUL28 = date(2026, 9, 5), date(2026, 1, 30), date(2026, 7, 28)
BASE = ("이 기간(9/5~12/5)에는 매도 기록이 없어요. 손익을 계산할 수 있는 가장 최근 매도는 1월 30일이에요. "
        "기간을 넓혀서 물어보시겠어요?")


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


def test_매도_날짜_읽기():
    raw = {"lastSoldDate": "2026-01-30", "lastExcludedSellDate": "2026-07-28"}
    assert sell_dates([_r("get_summary", raw)]) == SellDates(JAN30, JUL28)
    assert sell_dates([_r("get_dashboard", {"summary": {"lastSoldDate": None}})]) == SellDates(None, None)
    assert sell_dates([_r("get_by_market", [])]) is None          # 요약이 없으면 따로 받아 와야 해요


def test_손익을_계산할_수_있는_가장_최근_매도로_안내():
    assert no_sells_answer(SEP5, TODAY, SellDates(JAN30, None), TODAY) == BASE


def test_마지막_매도_뒤에_손익에서_뺀_매도가_있으면_한_줄_덧붙인다():
    assert no_sells_answer(SEP5, TODAY, SellDates(JAN30, JUL28), TODAY) == BASE + "\n" + EXCLUDED_NOTE


def test_손익에서_뺀_매도가_마지막_매도보다_앞이면_덧붙이지_않는다():
    assert no_sells_answer(SEP5, TODAY, SellDates(JUL28, JAN30), TODAY).endswith("물어보시겠어요?")


def test_기간_안에_뺀_매도가_있으면_매도_기록이_없다고_하지_않는다():
    answer = no_sells_answer(date(2026, 7, 1), date(2026, 8, 1), SellDates(JAN30, JUL28), TODAY)
    assert answer.startswith("이 기간(7/1~8/1)에는 손익을 계산할 수 있는 매도 기록이 없어요.")
    assert answer.endswith(EXCLUDED_NOTE)


def test_다른_해_날짜는_연도까지():
    assert no_sells_answer(date(2025, 12, 1), date(2025, 12, 31), SellDates(date(2025, 6, 1), None), TODAY) == (
        "이 기간(2025/12/1~2025/12/31)에는 매도 기록이 없어요. 손익을 계산할 수 있는 가장 최근 매도는 "
        "2025년 6월 1일이에요. 기간을 넓혀서 물어보시겠어요?")


def test_날짜를_못_받아_오면_날짜_문장과_안내_줄_없이():
    assert no_sells_answer(SEP5, TODAY, None, TODAY) == (
        "이 기간(9/5~12/5)에는 매도 기록이 없어요. 기간을 넓혀서 물어보시겠어요?")


def test_손익을_계산한_매도가_한_번도_없으면_기간을_넓히라고_하지_않는다():
    answer = no_sells_answer(None, TODAY, SellDates(None, None), TODAY)
    assert answer == "12월 5일까지는 손익을 계산할 수 있는 매도 기록이 아직 없어요. 코인을 판 뒤에 다시 물어봐 주세요."
    assert no_sells_answer(None, TODAY, SellDates(None, JUL28), TODAY) == answer + "\n" + EXCLUDED_NOTE
