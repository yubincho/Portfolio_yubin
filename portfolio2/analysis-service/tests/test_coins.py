"""코인 이름 찾기, 이름 검증, plan 안전장치 (가짜 코인 목록·가짜 LLM·가짜 도구 → DB·빗썸·Gemini 없이). 숫자는 모두 가짜예요."""

from datetime import date

import pytest

from app.agent import coins
from app.agent.graph import COIN_FALLBACK_ANSWER, MAX_TOOL_CALLS, TradeJournalAgent
from app.agent.verify import COIN_NAME_PROBLEM, verify_coin_names
from app.schemas.agent import ToolCall, ToolPlan
from tests.test_agent_graph import FAKE_SUMMARY, FakeLlm, FakeTool

TODAY = date(2026, 12, 5)
MARKET_LIST = [
    {"market": "KRW-BTC", "korean_name": "비트코인", "english_name": "Bitcoin"},
    {"market": "KRW-BCH", "korean_name": "비트코인캐시", "english_name": "Bitcoin Cash"},
    {"market": "KRW-ETH", "korean_name": "이더리움", "english_name": "Ethereum"},
    {"market": "KRW-XRP", "korean_name": "엑스알피[리플]", "english_name": "XRP"},
    {"market": "KRW-SOL", "korean_name": "솔라나", "english_name": "Solana"},   # 거래 안 한 코인
    {"market": "KRW-WOO", "korean_name": "우", "english_name": "WOO"},          # 거래 안 한 코인 (짧은 이름)
]
CATALOG = coins.build_catalog(["KRW-BTC", "KRW-BCH", "KRW-ETH", "KRW-XRP", "KRW-BTC"], MARKET_LIST)
BY_MARKET = [{"label": "ETH", "sellCount": 4, "winRatePct": 50.0, "realizedPnl": -7777.0, "returnRatePct": -2.5}]


# ---------- 코인 이름 찾기 ----------

@pytest.mark.parametrize("text, expected", [
    ("내 비트코인 손익은?", ["BTC"]),
    ("비트코인캐시 손익", ["BCH"]),                     # 긴 이름 먼저: 비트코인으로 잘못 찾지 않아요
    ("비트코인이랑 비트코인캐시", ["BTC", "BCH"]),
    ("KRW-ETH랑 btc", ["ETH", "BTC"]),
    ("리플 승률", ["XRP"]),                              # "엑스알피[리플]"의 괄호 안 이름
    ("솔라나 손익", ["SOL"]),                             # 거래 안 한 코인도 3글자 이상 한글 이름이면 찾아요
    ("SOL 손익", []),                                     # 거래 안 한 코인의 짧은 코드는 안 찾아요
    ("우 손익", []),                                      # 거래 안 한 코인의 짧은 한글 이름도 안 찾아요
    ("BTCB는 뭐야", []),                                  # 영어 코드는 단어 안에서 찾지 않아요
    ("전체 수익 알려 줘", []),
])
def test_코인_이름_찾기(text, expected):
    assert CATALOG.find(text) == expected


def test_빗썸_이름을_못_받으면_코드로만_찾는다():
    catalog = coins.build_catalog(["KRW-BTC"], [])
    assert catalog.find("BTC 손익") == ["BTC"] and catalog.find("비트코인 손익") == []


def test_목록은_기억했다가_시간이_지나면_다시_읽는다():
    now, reads = [0.0], []
    cache = coins.CatalogCache(markets=lambda: reads.append(1) or ["KRW-BTC"], market_list=lambda: MARKET_LIST,
                               clock=lambda: now[0])
    cache(); cache()
    assert len(reads) == 1
    now[0] = coins.CACHE_SECONDS + 1
    assert cache().find("비트코인") == ["BTC"] and len(reads) == 2


def test_DB를_못_읽으면_빈_목록이라_검사를_건너뛴다():
    def broken():
        raise RuntimeError("DB 꺼짐")
    assert coins.CatalogCache(markets=broken, market_list=lambda: []).__call__().find("BTC 손익") == []


def test_코인별_줄은_코인별_도구에서만_모은다():
    results = [{"tool": "get_summary", "raw": FAKE_SUMMARY}, {"tool": "get_by_market", "raw": BY_MARKET},
               {"tool": "get_positions", "raw": [{"market": "KRW-XRP", "quantity": "3", "avgBuyPrice": "700",
                                                  "startedAt": None, "buyCount": 2}]}]
    rows = coins.coin_rows(results)
    assert set(rows) == {"ETH", "XRP"}
    assert rows["ETH"][0]["실현 손익"].startswith("-7,777원")


# ---------- 이름 검증 ----------

ROWS = coins.coin_rows([{"tool": "get_by_market", "raw": BY_MARKET}])


@pytest.mark.parametrize("answer, ok", [
    ("이더리움 실현 손익은 -7,777원이에요.", True),
    ("이더리움 수익률은 -2.5%예요.", True),
    ("비트코인 실현 손익은 -123,456원이에요.", False),                      # 도구 결과에 BTC 줄이 없어요
    ("이더리움 실현 손익은 -123,456원이에요.", False),                      # ETH 줄에 없는 숫자 (전체 손익)
    ("비트코인 정보는 없어요. 전체 실현 손익은 -123,456원이에요.", True),    # 코인과 금액이 다른 문장
    ("비트코인은 4번 팔았어요.", True),                                      # 금액이 없는 문장은 검사 안 함
])
def test_이름_검증(answer, ok):
    problems = verify_coin_names(answer, CATALOG.find, ROWS)
    assert (problems == []) is ok, problems


# ---------- 그래프: plan 안전장치와 이름 검증 ----------

def _agent(plan, answers, raws=None, coin_checks=True):
    llm, tool = FakeLlm(plan, list(answers)), FakeTool(raws=raws or {"get_by_market": BY_MARKET})
    agent = TradeJournalAgent(llm=llm, tool=tool, coins=lambda: CATALOG, coin_checks=coin_checks)
    return agent, llm, tool


SUMMARY_ONLY = ToolPlan(calls=[ToolCall(tool="get_summary", from_date="2026-09-05", to_date="2026-12-05")])


def test_코인_이름이_있는데_요약만_고르면_코인별_도구를_같은_기간으로_넣는다():
    agent, _, tool = _agent(SUMMARY_ONLY, ["이더리움 실현 손익은 -7,777원이에요."])
    res = agent.ask("내 이더리움 손익은?", "owner", today=TODAY)
    assert [c[0] for c in tool.calls] == ["get_summary", "get_by_market"]
    assert tool.calls[1] == ("get_by_market", date(2026, 9, 5), date(2026, 12, 5), "owner")
    assert res.verified


def test_코인별_도구를_이미_골랐거나_코인_이름이_없으면_그대로():
    plan = ToolPlan(calls=[ToolCall(tool="get_by_market")])
    agent, _, tool = _agent(plan, ["이더리움 실현 손익은 -7,777원이에요."])
    agent.ask("내 이더리움 손익은?", "owner", today=TODAY)
    assert [c[0] for c in tool.calls] == ["get_by_market"]

    agent, _, tool = _agent(SUMMARY_ONLY, ["최근 3개월 실현 손익은 -123,456원이에요."])
    agent.ask("최근 3개월 손익은?", "owner", today=TODAY)
    assert [c[0] for c in tool.calls] == ["get_summary"]


def test_도구를_안_고른_범위_밖_질문은_코인_이름이_있어도_거절():
    agent, _, tool = _agent(ToolPlan(out_of_scope=True, calls=[]), [])
    res = agent.ask("비트코인 시세 알려 줘", "owner", today=TODAY)
    assert res.refused and tool.calls == []


def test_도구_한도가_꽉_차면_요약_자리를_코인별로_바꾼다():
    calls = [ToolCall(tool="get_summary", from_date=f"2026-0{m}-01", to_date=f"2026-0{m}-28") for m in (1, 2, 3)]
    agent = TradeJournalAgent(llm=lambda *a, **k: None, tool=FakeTool(), coins=lambda: CATALOG)
    planned = agent._ensure_coin_tool("비트코인 손익", TradeJournalAgent._clean_plan(ToolPlan(calls=calls), TODAY))
    assert len(planned) == MAX_TOOL_CALLS
    assert [c["tool"] for c in planned] == ["get_by_market", "get_summary", "get_summary"]


def test_이름이_틀리면_다시_쓰고_고쳐지면_통과():
    agent, llm, _ = _agent(SUMMARY_ONLY, ["이더리움 실현 손익은 -123,456원이에요.", "이더리움 실현 손익은 -7,777원이에요."])
    res = agent.ask("내 이더리움 손익은?", "owner", today=TODAY)
    assert res.verified and "-7,777원" in res.answer
    assert COIN_NAME_PROBLEM in llm.calls[-1][1]   # 다시 쓰기 프롬프트에 고칠 점으로 들어가요


def test_다시_써도_이름이_틀리면_정해진_문구():
    wrong = "이더리움 실현 손익은 -123,456원이에요."
    agent, _, _ = _agent(SUMMARY_ONLY, [wrong, wrong])
    res = agent.ask("내 이더리움 손익은?", "owner", today=TODAY)
    assert res.answer == COIN_FALLBACK_ANSWER and res.answer_source == "RULE" and not res.verified


def test_코인_검사를_끄면_고치기_전처럼_동작한다():
    """측정 스크립트에서 '고치기 전'을 다시 재려고 끄는 설정 (API에는 없어요)"""
    agent, _, tool = _agent(SUMMARY_ONLY, ["비트코인 실현 손익은 -123,456원 (손실)이에요."], coin_checks=False)
    res = agent.ask("내 비트코인 손익은?", "owner", today=TODAY)
    assert [c[0] for c in tool.calls] == ["get_summary"] and res.verified


# ---------- 빗썸 마켓 목록이 실패하거나 느릴 때 ----------

import threading  # noqa: E402
import time as _time  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402


class _FakeBithumb(BaseHTTPRequestHandler):
    mode = "ok"

    def do_GET(self):
        mode = type(self).mode
        if mode == "slow":
            _time.sleep(2)                         # 타임아웃(테스트에서는 0.3초)보다 느림
        if mode == "drop":                          # 헤더도 없이 연결을 끊음
            self.connection.close()
            return
        body = {"ok": '[{"market": "KRW-BTC", "korean_name": "비트코인"}]', "slow": "[]",
                "broken": "[{not json", "bad_bytes": None, "wrong_shape": '{"error": "x"}',
                "half": None}[mode]
        raw = b"\xff\xfe\xfa" if mode == "bad_bytes" else (body or "").encode("utf-8")
        self.send_response(500 if mode == "wrong_shape" else 200)
        self.send_header("Content-Length", str(len(raw) + (100 if mode == "half" else 0)))   # half: 약속보다 짧게
        self.end_headers()
        self.wfile.write(raw if mode != "half" else b'[{"market": ')
        self.wfile.flush()

    def log_message(self, *args):
        pass


@pytest.fixture
def fake_bithumb(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeBithumb)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(coins, "MARKET_LIST_URL", f"http://127.0.0.1:{server.server_port}/v1/market/all")
    monkeypatch.setattr(coins, "MARKET_LIST_TIMEOUT_SECONDS", 0.3)
    yield _FakeBithumb
    server.shutdown()
    server.server_close()


def test_타임아웃은_3초():
    assert coins.MARKET_LIST_TIMEOUT_SECONDS == 3


def test_빗썸이_정상이면_한글_이름을_받는다(fake_bithumb):
    fake_bithumb.mode = "ok"
    assert coins.load_market_list() == [{"market": "KRW-BTC", "korean_name": "비트코인"}]


@pytest.mark.parametrize("mode", ["slow", "drop", "broken", "bad_bytes", "wrong_shape", "half"])
def test_빗썸이_실패하거나_느리면_빈_목록이고_멈추지_않는다(fake_bithumb, mode):
    fake_bithumb.mode = mode
    started = _time.monotonic()
    assert coins.load_market_list() == []
    assert _time.monotonic() - started < 1.5   # 타임아웃만큼만 기다려요


def test_빗썸이_꺼져_있어도_DB_마켓_코드로_계속한다(monkeypatch):
    monkeypatch.setattr(coins, "MARKET_LIST_URL", "http://127.0.0.1:1/v1/market/all")   # 아무도 안 듣는 주소
    catalog = coins.CatalogCache(markets=lambda: ["KRW-BTC"])()
    assert catalog.find("내 BTC 손익") == ["BTC"] and catalog.find("비트코인 손익") == []


def test_이름_목록_함수가_어떤_에러를_내도_DB_마켓_코드로_계속한다():
    def broken():
        raise RuntimeError("예상 못 한 에러")
    now = [0.0]
    cache = coins.CatalogCache(markets=lambda: ["KRW-BTC"], market_list=broken, clock=lambda: now[0])
    assert cache().find("KRW-BTC 손익") == ["BTC"]
    now[0] = coins.RETRY_AFTER_FAILURE_SECONDS + 1    # 실패했으면 5분 뒤에 다시 시도해요
    assert cache().find("BTC") == ["BTC"]


def test_빗썸이_실패해도_에이전트는_답하고_코드_이름으로_안전장치가_동작한다():
    def broken():
        raise TimeoutError
    cache = coins.CatalogCache(markets=lambda: ["KRW-ETH"], market_list=broken)
    llm, tool = FakeLlm(SUMMARY_ONLY, ["ETH 실현 손익은 -7,777원이에요."]), FakeTool(raws={"get_by_market": BY_MARKET})
    res = TradeJournalAgent(llm=llm, tool=tool, coins=cache).ask("내 ETH 손익은?", "owner", today=TODAY)
    assert [c[0] for c in tool.calls] == ["get_summary", "get_by_market"] and res.verified
