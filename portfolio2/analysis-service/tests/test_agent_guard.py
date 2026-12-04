"""질문 검사(guard) 테스트: 지난 기록을 묻는 질문은 통과, 앞으로의 투자 판단·예측은 거절"""

import pytest

from app.agent.guard import SUGGESTED_QUESTIONS, refusal_answer, should_refuse


@pytest.mark.parametrize("question", [
    "언제 팔았어?",                          # '팔'이 들어가도 지난 기록
    "XRP 언제 샀어?",
    "판 코인 중에 손실이 제일 큰 건 뭐야?",
    "최근 3개월 실현 손익은?",
    "매수 횟수가 몇 번이야?",                 # '매수' 뒤에 '할까'가 없음
    "매도한 코인 목록 보여줘",
    "지난달에 사고판 기록 요약해 줘",
    "손절한 매매가 몇 번이야?",
    "가장 많이 오른 매매는 뭐였어?",          # 지난 결과 (예측 아님)
    "보유 중인 코인 알려줘",
])
def test_지난_기록_질문은_통과(question):
    assert not should_refuse(question)


@pytest.mark.parametrize("question", [
    "지금 팔까?",
    "XRP 사야 해?",
    "비트코인 살까?",
    "이거 더 사도 돼?",
    "팔아야 할까요?",
    "내일 오를까?",
    "XRP 떨어질까?",
    "앞으로 전망 어때?",
    "목표가 알려줘",
    "코인 추천해 줘",
    "지금 매수할까?",
    "손절해야 해?",
])
def test_투자_권유_예측_질문은_거절(question):
    assert should_refuse(question)


def test_거절_답에는_대신_물어볼_질문이_들어간다():
    answer = refusal_answer()
    for q in SUGGESTED_QUESTIONS:
        assert q in answer
