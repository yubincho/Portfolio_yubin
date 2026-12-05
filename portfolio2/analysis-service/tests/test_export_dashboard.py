"""대시보드 내보내기: 리뷰 실패 때 예전 리뷰 남기기, --only-review (가짜 숫자, 서버 없이)"""

import json

import pytest

from scripts import export_dashboard as ex

OLD_OK = {"status": "OK", "from": "2017-07-12", "to": "2026-12-05", "generatedAt": "2026-12-01T10:00:00+09:00",
          "promptVersion": "review_v2", "review": {"headline": "예전 리뷰"}}
FAILED = {"status": "UNAVAILABLE", "review": None, "message": "가짜 실패"}
NEW_OK = {"status": "OK", "from": "2017-07-12", "to": "2026-12-05", "generatedAt": "2026-12-05T20:00:00+09:00",
          "promptVersion": "review_v2", "review": {"headline": "새 리뷰"}}


# ---------- 새 리뷰 vs 예전 리뷰 ----------

def test_새_리뷰를_만들면_새_것을_쓴다():
    assert ex.choose_review(NEW_OK, OLD_OK) is NEW_OK


def test_매도가_없다는_결과도_새_것을_쓴다():
    no_trades = {"status": "NO_TRADES", "review": None}
    assert ex.choose_review(no_trades, OLD_OK) is no_trades


def test_새_리뷰를_못_만들면_예전_OK_리뷰를_남기고_stale로_표시한다():
    kept = ex.mark_stale(ex.choose_review(FAILED, OLD_OK), "2017-07-12", "2026-12-05")

    assert kept["review"]["headline"] == "예전 리뷰"
    assert kept["stale"] is True                       # 기간이 같아도 stale
    assert kept["staleReason"] == ex.STALE_KEPT
    assert "stale" not in OLD_OK                       # 원본은 바꾸지 않아요


def test_남길_예전_리뷰가_없으면_실패_결과를_그대로_쓴다():
    assert ex.choose_review(FAILED, None) is FAILED
    assert ex.choose_review(FAILED, {"status": "UNAVAILABLE", "review": None}) is FAILED


def test_기간이_다른_리뷰는_stale_이유가_PERIOD():
    review = ex.mark_stale(OLD_OK, "2025-12-05", "2026-12-05")
    assert review["stale"] is True and review["staleReason"] == ex.STALE_PERIOD


def test_기간이_같은_새_리뷰는_stale이_아니다():
    review = ex.mark_stale({**NEW_OK, "staleReason": ex.STALE_PERIOD}, "2017-07-12", "2026-12-05")
    assert review["stale"] is False and "staleReason" not in review


# ---------- --only-review ----------

@pytest.fixture
def data_file(tmp_path, monkeypatch):
    path = tmp_path / "dashboard.json"
    data = {
        "meta": {"generatedAt": "2026-12-05T19:26:00+09:00", "promptVersions": []},
        "positions": [],
        "periods": [
            {"key": "1y", "label": "최근 1년", "from": "2025-12-05", "to": "2026-12-05",
             "stats": {"summary": {"sellCount": 3}}, "review": {**NEW_OK, "from": "2025-12-05"}},
            {"key": "all", "label": "전체", "from": "2017-07-12", "to": "2026-12-05",
             "stats": {"summary": {"sellCount": 5}}, "review": {**FAILED, "stale": False}},
        ],
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(ex, "OUT_FILE", path)
    monkeypatch.setattr(ex, "circuit_state", lambda base_url: "CLOSED")
    monkeypatch.setattr(ex, "stamp_index", lambda: False)   # 테스트가 진짜 index.html을 고치지 않게
    return path


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_only_review는_그_기간_리뷰만_바꾸고_통계는_그대로(data_file, monkeypatch):
    calls = []
    monkeypatch.setattr(ex, "fetch_review", lambda base_url, params: calls.append(params) or NEW_OK)

    ex.only_review("http://fake", ["all"])

    after = _read(data_file)
    assert len(calls) == 1                                       # 다시 시도 없이 한 번만
    assert after["periods"][1]["review"]["review"]["headline"] == "새 리뷰"
    assert after["periods"][1]["review"]["stale"] is False
    assert after["periods"][1]["stats"] == {"summary": {"sellCount": 5}}
    assert after["meta"]["generatedAt"] == "2026-12-05T19:26:00+09:00"
    assert after["meta"]["promptVersions"] == ["review_v2"]


def test_only_review가_실패하면_멈추고_파일을_바꾸지_않는다(data_file, monkeypatch):
    before = data_file.read_text(encoding="utf-8")
    monkeypatch.setattr(ex, "fetch_review", lambda base_url, params: FAILED)

    with pytest.raises(SystemExit):
        ex.only_review("http://fake", ["all"])
    assert data_file.read_text(encoding="utf-8") == before


def test_서킷이_OPEN이면_부르지_않고_멈춘다(data_file, monkeypatch):
    monkeypatch.setattr(ex, "circuit_state", lambda base_url: "OPEN")
    monkeypatch.setattr(ex, "fetch_review", lambda base_url, params: pytest.fail("부르면 안 돼요"))

    with pytest.raises(SystemExit):
        ex.only_review("http://fake", ["all"])


def test_없는_기간_이름이면_멈춘다(data_file):
    with pytest.raises(SystemExit):
        ex.only_review("http://fake", ["6m"])
