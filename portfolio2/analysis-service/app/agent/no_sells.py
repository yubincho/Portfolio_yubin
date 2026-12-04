"""
기간 안에 매도가 0건일 때의 답 (LLM 없이 코드로)

매도가 0건이면 손익·수익률·수수료가 모두 0이라, LLM에게 맡기면 "실현 손익은 0원, 수익률 0%"처럼
의미 없는 숫자를 늘어놓거나 "표본 적음" 같은 엉뚱한 안내를 붙여요. 그래서 Gemini를 부르지 않고
"이 기간에는 매도 기록이 없어요. 손익을 계산할 수 있는 가장 최근 매도는 ○월 ○일이에요."로 답해요.
그 날짜 뒤에 손익에서 뺀 매도(밖에서 입금한 코인을 판 기록)가 있으면 그 이유를 한 줄 덧붙여요.

판단은 도구의 Spring 원본 응답(raw)으로 해요. (LLM이 읽는 글자가 아니라 숫자로)
"""

from dataclasses import dataclass
from datetime import date

# 매도 횟수를 알려 주는 도구 → Spring 원본에서 매도 횟수 꺼내기
_SELL_COUNT = {
    "get_summary": lambda raw: raw["sellCount"],
    "get_by_market": lambda raw: sum(r["sellCount"] for r in raw),
    "get_dashboard": lambda raw: raw["summary"]["sellCount"],
}

EXCLUDED_NOTE = "(밖에서 입금한 코인을 판 기록은 원가를 몰라 손익에서 빼요)"


@dataclass(frozen=True)
class SellDates:
    """Spring 요약의 두 날짜 (모두 to 날짜까지, 한국 시간, 없으면 None)"""
    last_sold: date | None       # 손익을 계산한 가장 최근 매도
    last_excluded: date | None   # 손익에서 뺀 매도(밖에서 입금한 코인)의 가장 최근 날짜

    @classmethod
    def from_summary(cls, summary: dict) -> "SellDates":
        return cls(_parse(summary.get("lastSoldDate")), _parse(summary.get("lastExcludedSellDate")))

    def excluded_after_last_sold(self) -> bool:
        """마지막으로 손익을 계산한 매도 뒤에, 손익에서 뺀 매도가 또 있었나"""
        if self.last_excluded is None:
            return False
        return self.last_sold is None or self.last_excluded > self.last_sold


def _parse(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


# 원본 안에 요약(lastSoldDate, lastExcludedSellDate)이 들어 있는 도구 → 요약 꺼내기
_SUMMARY_OF = {
    "get_summary": lambda raw: raw,
    "get_dashboard": lambda raw: raw["summary"],
}


def no_sell_period(tool_results: list[dict]) -> tuple[str, str] | None:
    """부른 도구가 모두 매도 통계 도구이고, 같은 기간이고, 그 기간 매도가 0건이면 (from, to).
    아니면 None (보유 현황을 같이 물었거나, 도구가 실패했거나, 기간이 여러 개면 LLM이 답해요)"""
    if not tool_results:
        return None
    periods = set()
    for r in tool_results:
        count = _SELL_COUNT.get(r["tool"])
        if count is None or "raw" not in r or count(r["raw"]) != 0:
            return None
        periods.add((r["from"], r["to"]))
    return periods.pop() if len(periods) == 1 else None


def sell_dates(tool_results: list[dict]) -> SellDates | None:
    """도구 원본에 요약이 있으면 그 날짜들. 없으면(코인별 도구만 부름) None → Spring 요약 API로 따로 받아 와요"""
    for r in tool_results:
        summary_of = _SUMMARY_OF.get(r["tool"])
        if summary_of and "raw" in r:
            return SellDates.from_summary(summary_of(r["raw"]))
    return None


def _day(d: date, today: date) -> str:
    return f"{d.month}/{d.day}" if d.year == today.year else f"{d.year}/{d.month}/{d.day}"


def _long_day(d: date, today: date) -> str:
    return f"{d.month}월 {d.day}일" if d.year == today.year else f"{d.year}년 {d.month}월 {d.day}일"


def no_sells_answer(from_date: date | None, to_date: date, dates: SellDates | None, today: date) -> str:
    """예) 이 기간(9/5~12/5)에는 매도 기록이 없어요. 손익을 계산할 수 있는 가장 최근 매도는 1월 30일이에요.
    기간을 넓혀서 물어보시겠어요?

    dates가 None이면 날짜를 받아 오지 못한 것 → 날짜 문장 없이 안내만 해요.
    """
    excluded_in_period = (dates is not None and dates.last_excluded is not None
                          and (from_date is None or dates.last_excluded >= from_date))
    period = ("처음부터 지금까지" if from_date is None
              else f"이 기간({_day(from_date, today)}~{_day(to_date, today)})")
    # 기간 안에 뺀 매도가 있으면 "매도 기록이 없어요"는 틀린 말이라 "손익을 계산할 수 있는"을 붙여요
    no_record = "손익을 계산할 수 있는 매도 기록이 없어요." if excluded_in_period else "매도 기록이 없어요."

    if dates is not None and dates.last_sold is None:
        # to 날짜까지 손익을 계산한 매도가 한 번도 없으면 기간을 넓혀도 소용없어요
        text = (f"{_long_day(to_date, today)}까지는 손익을 계산할 수 있는 매도 기록이 아직 없어요. "
                "코인을 판 뒤에 다시 물어봐 주세요.")
    else:
        parts = [f"{period}에는 {no_record}"]
        if dates is not None:
            parts.append(f"손익을 계산할 수 있는 가장 최근 매도는 {_long_day(dates.last_sold, today)}이에요.")
        parts.append("기간을 넓혀서 물어보시겠어요?")
        text = " ".join(parts)

    if dates is not None and dates.excluded_after_last_sold():
        text += "\n" + EXCLUDED_NOTE
    return text
