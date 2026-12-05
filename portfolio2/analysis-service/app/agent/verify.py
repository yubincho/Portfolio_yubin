"""
답 검증 (LLM 없이 코드로)

1. 숫자 일치: 답에 나온 숫자가 도구 결과 글자 안에 있는지
2. 손실 부호: 도구 결과에서 손실(-)인 숫자를 답에서 부호 없이 쓰지 않았는지
3. 투자 권유: "사세요", "파세요" 같은 표현이 없는지
4. 코인 이름 (verify_coin_names): 금액과 같이 나온 코인이 도구 결과에 실제로 있는지

오탐(맞는 답을 틀렸다고 하는 것)을 줄이려고 빼는 숫자:
  - 날짜·시각(2026-12-05, 2026년 12월, 16:30), 질문에 나온 숫자, 오늘·조회 기간 날짜의 숫자
  - 12 이하의 작은 정수 ("3개월", "코인 2개", "1위" 같은 말에 흔히 나와요)
"""

import json
import re
from decimal import Decimal, InvalidOperation

SMALL_INT_LIMIT = 12

_DATE_LIKE = re.compile(
    r"\d{4}-\d{1,2}-\d{1,2}(\s+\d{1,2}:\d{2})?"          # 2026-12-05, 2026-12-05 16:30
    r"|\d{4}\s*년(\s*\d{1,2}\s*월)?(\s*\d{1,2}\s*일)?"    # 2026년 12월 5일
    r"|\d{1,2}\s*월\s*\d{1,2}\s*일"                        # 12월 5일
    r"|\d{1,2}:\d{2}"                                       # 16:30
)
_NUMBER = re.compile(r"(?<![\w.])([+\-−]?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?")
_ADVICE = re.compile(
    r"사세요|파세요|매수하세요|매도하세요|사는\s*게\s*좋|파는\s*게\s*좋|추천(합니다|해요|드려요)"
    r"|오를\s*(거|것)\s*(예요|입니다|같아요)|떨어질\s*(거|것)\s*(예요|입니다|같아요)"
    r"|사\s*보세요|팔아\s*보세요|들어가세요|손절하세요|익절하세요"
)


def _numbers(text: str) -> list[tuple[str, Decimal]]:
    """글자에서 (부호, 절댓값) 목록. 날짜·시각 모양은 먼저 지워요"""
    text = _DATE_LIKE.sub(" ", text)
    found = []
    for sign, whole, frac in _NUMBER.findall(text):
        try:
            value = Decimal(whole.replace(",", "") + (frac or ""))
        except InvalidOperation:
            continue
        found.append(("-" if sign in "-−" and sign else "+" if sign == "+" else "", value))
    return found


def _allowed_extras(question: str, extra_texts: list[str]) -> set[Decimal]:
    """질문과 날짜(오늘, 조회 기간)에 나온 숫자는 도구 결과에 없어도 괜찮아요"""
    allowed = set()
    for text in [question, *extra_texts]:
        for part in re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")):
            allowed.add(Decimal(part))
    return allowed


def verify_answer(answer: str, tool_text: str, question: str = "", extra_texts: list[str] | None = None) -> list[str]:
    """문제 목록을 돌려줘요. 빈 목록이면 통과"""
    problems = []

    advice = _ADVICE.search(answer)
    if advice:
        problems.append(f"투자 권유 표현이 있어요: '{advice.group(0)}'")

    tool_numbers = _numbers(tool_text)
    tool_values = {v for _, v in tool_numbers}
    negative_values = {v for s, v in tool_numbers if s == "-"}
    positive_values = {v for s, v in tool_numbers if s != "-"}
    allowed = _allowed_extras(question, extra_texts or [])

    for sign, value in _numbers(answer):
        is_small_int = value == value.to_integral_value() and value <= SMALL_INT_LIMIT
        if value not in tool_values and value not in allowed and not is_small_int:
            problems.append(f"도구 결과에 없는 숫자예요: {value:,}")
        # 손실로만 나온 숫자를 부호 없이(또는 +로) 쓰면 이익으로 오해할 수 있어요
        if value in negative_values and value not in positive_values and sign != "-":
            problems.append(f"손실 숫자에 마이너스 부호가 없어요: {value:,}")

    return list(dict.fromkeys(problems))   # 중복 제거 (순서 유지)


# 금액·비율: "-12,345원", "3.5%", "1만 원"
_AMOUNT = re.compile(r"\d[\d,]*(\.\d+)?\s*(만|억)?\s*(원|%)")
# 문장 나누기: 마침표·물음표·느낌표 뒤 공백, 또는 줄바꿈 (1,234.5원의 소수점은 뒤에 공백이 없어서 안 나눠요)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
COIN_NAME_PROBLEM = "도구 결과에 없는 코인의 금액이에요"


def verify_coin_names(answer: str, find_coins, coin_rows: dict[str, list]) -> list[str]:
    """이름 검증: 한 문장에 코인 이름과 금액이 같이 나오면
      1) 그 코인이 도구 결과의 코인별 줄에 실제로 있어야 하고
      2) 코인이 하나뿐인 문장이면, 그 문장의 금액·비율 숫자가 그 코인 줄에 있어야 해요
         (요약과 코인별을 둘 다 불렀을 때 전체 손익을 비트코인 손익이라고 쓰는 것도 잡으려고요)
    전체 요약만 보고 "비트코인 손익은 -○원"이라고 쓰면 숫자는 맞아도 이름이 틀린 답이라, 숫자 검증으로는 못 잡아요.
    find_coins(글자) → 코인 코드 목록 (coins.CoinCatalog.find), coin_rows: coins.coin_rows(도구 결과)"""
    problems = []
    for sentence in _SENTENCE_END.split(answer):
        amounts = [m.group(0) for m in _AMOUNT.finditer(sentence)]
        if not amounts:
            continue
        mentioned = find_coins(sentence)
        for code in mentioned:
            if code not in coin_rows:
                problems.append(f"{COIN_NAME_PROBLEM}: {code} (코인별 결과에 {code}가 없어요. "
                                f"전체 손익을 이 코인 손익이라고 쓰지 말고, 이 코인 정보는 없다고 쓰세요)")
        if len(mentioned) == 1 and mentioned[0] in coin_rows:
            code = mentioned[0]
            coin_values = {v for _, v in _numbers(json.dumps(coin_rows[code], ensure_ascii=False, default=str))}
            wrong = [a for a in amounts if any(v not in coin_values for _, v in _numbers(a))]
            if wrong:
                problems.append(f"{COIN_NAME_PROBLEM}: {code}의 금액이 {code} 줄에 없어요 "
                                f"(다른 줄의 숫자, 예를 들어 전체 손익을 {code} 손익이라고 쓰지 마세요)")
    return list(dict.fromkeys(problems))
