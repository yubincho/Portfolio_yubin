"""숫자 검증(verify) 테스트. 숫자는 모두 가짜 데이터예요."""

from app.agent.verify import verify_answer

TOOL_TEXT = """
{"기간": "2026-01-01 ~ 2026-06-30", "매도 횟수": "11회", "이긴 횟수": "2회", "진 횟수": "9회",
 "승률": "18.18%", "실현 손익": "-123,456원 (손실)", "전체 수익률": "-1.23%",
 "낸 수수료": "45,678원", "코인별": [{"코인": "AAA", "실현 손익": "+7,890원 (이익)", "수익률": "+4.56%"}]}
"""


def test_도구_결과의_숫자를_그대로_쓰면_통과():
    answer = "11회 매도해서 2회 이기고 9회 졌어요. 실현 손익은 -123,456원 (손실), 전체 수익률은 -1.23%예요."
    assert verify_answer(answer, TOOL_TEXT) == []


def test_도구_결과에_없는_숫자는_문제():
    problems = verify_answer("실현 손익은 -150,000원이에요.", TOOL_TEXT)
    assert any("없는 숫자" in p for p in problems)


def test_손실에_마이너스가_빠지면_문제():
    problems = verify_answer("실현 손익은 123,456원이에요.", TOOL_TEXT)
    assert any("마이너스 부호" in p for p in problems)


def test_손실_수익률에_플러스를_붙여도_문제():
    problems = verify_answer("수익률은 +1.23%예요.", TOOL_TEXT)
    assert any("마이너스 부호" in p for p in problems)


def test_투자_권유_표현은_문제():
    problems = verify_answer("AAA는 이익이 +7,890원 (이익)이라 더 사세요.", TOOL_TEXT)
    assert any("투자 권유" in p for p in problems)


def test_날짜와_작은_정수와_질문의_숫자는_검사하지_않는다():
    answer = "2026년 6월 30일까지 3개월 동안 코인 2개를 봤어요. 2026-01-01부터 500일 기준이에요."
    assert verify_answer(answer, TOOL_TEXT, question="500일 기준으로 알려줘") == []


def test_이긴_횟수와_진_횟수는_도구_결과에_있어서_통과():
    # views.py가 이긴·진 횟수를 넣어 주기 때문에 "9번 졌어요" 같은 문장이 오탐되지 않아요
    assert verify_answer("11번 중 9번 졌어요.", TOOL_TEXT) == []
