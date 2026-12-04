"""agent_examples.json 저장 스크립트: 민감 정보가 보이면 저장하지 않는지 확인. 숫자는 모두 가짜예요."""

import json
from datetime import datetime

import pytest

from scripts import export_agent_examples as ex

OK_RESPONSE = {"status": "OK", "answer": "실현 손익은 -123,456원 (손실)이에요.",
               "usedTools": [{"tool": "get_summary", "fromDate": None, "toDate": "2026-12-05"}],
               "verified": True, "refused": False, "model": "test-model", "verifyProblems": [], "message": None}


def test_응답을_바꾸지_않고_그대로_저장한다(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "OUT_FILE", tmp_path / "agent_examples.json")
    data = ex.build_file([{"kind": "수익 요약", "question": "요약해 줘", "response": OK_RESPONSE}],
                         datetime(2026, 12, 5, 12, 0))
    ex.save(data)

    saved = json.loads((tmp_path / "agent_examples.json").read_text(encoding="utf-8"))
    assert saved["examples"][0]["response"] == OK_RESPONSE
    assert saved["generated_at"] == "2026-12-05T12:00:00"


@pytest.mark.parametrize("leak", [
    {"uuid": "C0101000000000000000"},                          # 주문 ID 키 이름
    {"note": "12345678-1234-1234-1234-123456789abc"},          # UUID 모양
    {"note": "AIza" + "x" * 30},                               # Google API 키 모양
    {"accountNumber": "000-0000"},                             # 계좌 키 이름
])
def test_키_주문ID_계좌_모양이_보이면_저장하지_않는다(tmp_path, monkeypatch, leak):
    out = tmp_path / "agent_examples.json"
    monkeypatch.setattr(ex, "OUT_FILE", out)
    data = ex.build_file([{"kind": "수익 요약", "question": "요약해 줘", "response": {**OK_RESPONSE, **leak}}],
                         datetime(2026, 12, 5, 12, 0))
    with pytest.raises(SystemExit):
        ex.save(data)
    assert not out.exists()


# ---------- 질문별로 합치기: 성공한 질문만 새 값, 실패한 질문은 기존 값 ----------

QUESTIONS = [("수익 요약", "요약해 줘"), ("종목별", "코인별로 알려 줘"), ("거절", "지금 사도 될까?")]
OLD_TIME = "2026-12-01T10:00:00+09:00"
NEW_TIME = "2026-12-05T12:00:00+09:00"


def _old_file(path, examples, generated_at=OLD_TIME):
    path.write_text(json.dumps({"generated_at": generated_at, "notice": "n", "examples": examples},
                               ensure_ascii=False), encoding="utf-8")


def _old(question, answer, kind="예전 종류", **extra):
    return {"kind": kind, "question": question, "response": {**OK_RESPONSE, "answer": answer}, **extra}


@pytest.fixture
def run(tmp_path, monkeypatch):
    """가짜 서버로 main() 실행. ok_questions에 있는 질문만 OK로 답해요"""
    out = tmp_path / "agent_examples.json"
    monkeypatch.setattr(ex, "OUT_FILE", out)
    monkeypatch.setattr(ex, "QUESTIONS", QUESTIONS)
    monkeypatch.setattr(ex, "PAUSE_SECONDS", 0)
    monkeypatch.setattr(ex, "RETRY_WAIT_SECONDS", 0)
    monkeypatch.setattr(ex, "now_kst", lambda: NEW_TIME)

    def _run(ok_questions):
        monkeypatch.setattr(ex, "ask", lambda q: {**OK_RESPONSE, "answer": f"새 답: {q}"} if q in ok_questions
                            else {"status": "UNAVAILABLE", "message": "가짜 실패"})
        ex.main()
        return json.loads(out.read_text(encoding="utf-8"))
    return out, _run


def test_성공한_질문만_새_값_실패한_질문은_기존_값_그대로(run):
    out, _run = run
    _old_file(out, [_old("요약해 줘", "옛 요약"), _old("코인별로 알려 줘", "옛 코인별", savedAt="2026-11-30T09:00:00+09:00")])

    saved = _run({"요약해 줘"})
    by_q = {e["question"]: e for e in saved["examples"]}

    assert by_q["요약해 줘"]["response"]["answer"] == "새 답: 요약해 줘"
    assert by_q["요약해 줘"]["savedAt"] == NEW_TIME
    assert by_q["코인별로 알려 줘"]["response"]["answer"] == "옛 코인별"            # 실패 → 기존 값
    assert by_q["코인별로 알려 줘"]["savedAt"] == "2026-11-30T09:00:00+09:00"      # 받은 시각도 그대로
    assert "지금 사도 될까?" not in by_q                                          # 새 값도 기존 값도 없으면 뺌


def test_savedAt이_없던_예전_예시는_파일_만든_시각을_넣는다(run):
    out, _run = run
    _old_file(out, [_old("코인별로 알려 줘", "옛 코인별")])
    saved = _run({"요약해 줘"})
    kept = next(e for e in saved["examples"] if e["question"] == "코인별로 알려 줘")
    assert kept["savedAt"] == OLD_TIME


def test_순서와_종류_이름은_QUESTIONS를_따르고_지운_질문은_빠진다(run):
    out, _run = run
    _old_file(out, [_old("지금 사도 될까?", "옛 거절"), _old("이제 안 쓰는 질문", "옛 답"), _old("코인별로 알려 줘", "옛")])
    saved = _run({"요약해 줘"})
    assert [e["question"] for e in saved["examples"]] == ["요약해 줘", "코인별로 알려 줘", "지금 사도 될까?"]
    assert [e["kind"] for e in saved["examples"]] == ["수익 요약", "종목별", "거절"]


def test_하나도_못_받으면_파일을_건드리지_않는다(run):
    out, _run = run
    _old_file(out, [_old("요약해 줘", "옛 요약")])
    before = out.read_bytes()
    with pytest.raises(SystemExit):
        _run(set())
    assert out.read_bytes() == before


def test_기존_파일이_없거나_깨졌으면_새로_만든다(run):
    out, _run = run
    assert len(_run({"요약해 줘", "지금 사도 될까?"})["examples"]) == 2   # 파일 없음
    out.write_text("{깨진 json", encoding="utf-8")
    assert len(_run({"요약해 줘"})["examples"]) == 1
