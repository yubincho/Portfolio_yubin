"""
질문 검사 (LLM 없이 코드로)

"사야 해?", "오를까?" 같은 투자 권유·가격 예측 질문은 도구도 LLM도 부르지 않고 바로 거절해요.
LLM을 부르기 전에 걸러서 Gemini 무료 사용량을 아껴요.

단어 하나가 아니라 "문형"으로 검사해요.
  - "언제 팔았어?", "판 코인 중에" → 지난 기록을 묻는 질문이라 통과
  - "지금 팔까?", "팔아야 해?"     → 앞으로의 행동을 묻는 질문이라 거절
"""

import re

# 앞으로 사고팔지 묻는 문형
_TRADE_ADVICE = [
    r"살까", r"사야", r"사도\s*(돼|될까|되나|괜찮)", r"사면\s*(돼|될까|좋을까)", r"사는\s*게\s*(좋|나을)",
    r"팔까", r"팔아야", r"팔아도\s*(돼|될까|되나|괜찮)", r"파는\s*게\s*(좋|나을)",
    r"매수(할까|해야|해도|하는\s*게|\s*타이밍|\s*추천)",
    r"매도(할까|해야|해도|하는\s*게|\s*타이밍|\s*추천)",
    r"손절(할까|해야|해도)", r"익절(할까|해야|해도)",
    r"들어가(도|야)\s*(돼|될까|할까)", r"물타기\s*(할까|해야)", r"존버",
]
# 가격이나 시장을 예측해 달라는 문형
_PRICE_PREDICTION = [
    r"오를까", r"오를\s*(것|거)", r"올라갈까", r"상승할까",
    r"떨어질까", r"떨어질\s*(것|거)", r"내릴까", r"내려갈까", r"하락할까",
    r"전망", r"목표가", r"시세\s*(예상|예측)", r"가격\s*(예상|예측)", r"예측해",
]
# 종목 추천을 바라는 문형
_RECOMMENDATION = [
    r"추천(해|좀|할\s*만한|하는)", r"뭐\s*사", r"어떤\s*코인(을|이)\s*(좋|사|살)",
]

_REFUSE_PATTERN = re.compile("|".join(_TRADE_ADVICE + _PRICE_PREDICTION + _RECOMMENDATION))

REFUSAL_MESSAGE = (
    "죄송해요, 코인을 사거나 팔지, 가격이 오를지 같은 투자 판단이나 예측은 도와드릴 수 없어요. "
    "대신 지금까지의 매매 기록은 숫자로 정리해 드릴 수 있어요."
)

SUGGESTED_QUESTIONS = [
    "최근 3개월 동안 실현 손익은 얼마야?",
    "코인별로 손익이 어떻게 돼?",
    "지금 보유 중인 코인은 뭐야?",
]


# 범위 밖 질문(날씨, 다른 주식, 일반 상식 등). 판단은 plan_tools의 LLM이 하고(out_of_scope), 문구는 여기 고정
OUT_OF_SCOPE_MESSAGE = (
    "죄송해요, 저는 내 암호화폐 매매 기록에 대한 질문만 답할 수 있어서 그 질문에는 답하기 어려워요."
)


def should_refuse(question: str) -> bool:
    """투자 권유·가격 예측·종목 추천 질문이면 True"""
    return bool(_REFUSE_PATTERN.search(question))


def _with_suggestions(message: str) -> str:
    suggestions = "\n".join(f"- {q}" for q in SUGGESTED_QUESTIONS)
    return f"{message}\n\n이렇게 물어봐 주세요:\n{suggestions}"


def refusal_answer() -> str:
    """투자 권유·예측 질문 거절 문구"""
    return _with_suggestions(REFUSAL_MESSAGE)


def out_of_scope_answer() -> str:
    """매매 기록과 관계없는 질문 거절 문구"""
    return _with_suggestions(OUT_OF_SCOPE_MESSAGE)
