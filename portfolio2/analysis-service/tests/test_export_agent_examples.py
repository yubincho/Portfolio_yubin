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
