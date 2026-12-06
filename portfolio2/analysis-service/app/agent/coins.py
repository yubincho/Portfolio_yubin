"""
코인 이름 찾기 (질문·답에서 "비트코인", "BTC", "KRW-BTC" 같은 이름을 찾아 코인 코드로 바꿔요)

코인 목록은 하드코딩하지 않아요.
  - 내가 거래한 코인: DB market_list의 마켓 이름 (analyst 계정, SELECT만)
    market_list는 마켓 이름만 담아요 (주문 ID·금액 없음). 로컬 DB에서는 bithumb_order로 계산하는 뷰
    (Spring LocalViewInitializer가 만듦), 배포 DB(Neon)에서는 옮기기 스크립트가 채운 표예요.
  - 한글·영어 이름과 거래 안 한 코인: 빗썸 공개 API /v1/market/all (키 없이 부르는 공개 API, 3초 타임아웃)
    DB에는 "비트코인" 같은 한글 이름이 없어서 여기서 가져와요. 실패하면 코드(BTC, KRW-BTC)로만 찾아요.
  - 한 번 받으면 1시간 동안 다시 쓰고, 실패하면 5분 뒤에 다시 시도해요.

이름이 겹치는 경우: "비트코인"은 "비트코인캐시" 안에도 있어서, 긴 이름부터 찾고 찾은 자리는 지워요.
"""

import http.client
import json
import logging
import re
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field

from app.agent import views

log = logging.getLogger(__name__)

MARKET_LIST_URL = "https://api.bithumb.com/v1/market/all?isDetails=false"
# 빗썸이 느려도 질문 하나가 이 이상 기다리지 않게 (연결·읽기 각각에 걸려요)
MARKET_LIST_TIMEOUT_SECONDS = 3
CACHE_SECONDS = 3600
RETRY_AFTER_FAILURE_SECONDS = 300
# 영어 코드가 너무 짧으면(1글자) 보통 단어와 헷갈려서 이름으로 찾지 않아요
MIN_CODE_LENGTH = 2
# 거래 안 한 코인은 이만큼 긴 한글 이름만 찾아요
MIN_UNTRADED_NAME_LENGTH = 3


@dataclass(frozen=True)
class CoinCatalog:
    """코인 코드(BTC) → 그 코인을 부르는 이름들"""
    names: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def find(self, text: str) -> list[str]:
        """글자에 나온 코인 코드 목록 (나온 순서, 중복 없음)"""
        pairs = sorted(((name, code) for code, names in self.names.items() for name in names),
                       key=lambda p: len(p[0]), reverse=True)
        found: list[tuple[int, str]] = []
        for name, code in pairs:
            pattern = _name_pattern(name)
            for m in pattern.finditer(text):
                found.append((m.start(), code))
            text = pattern.sub(lambda m: " " * len(m.group(0)), text)   # 찾은 자리는 지워서 짧은 이름이 또 찾지 않게
        return list(dict.fromkeys(code for _, code in sorted(found)))


def _name_pattern(name: str) -> re.Pattern:
    """영어 이름은 앞뒤가 영문자가 아닐 때만 (BTC가 BTCB 안에서 찾히지 않게), 한글 이름은 그대로 (조사가 붙어도 찾게)"""
    escaped = re.escape(name)
    if re.fullmatch(r"[A-Za-z0-9\- ]+", name):
        return re.compile(rf"(?<![A-Za-z]){escaped}(?![A-Za-z])", re.IGNORECASE)
    return re.compile(escaped)


def _korean_names(detail: dict) -> list[str]:
    """"엑스알피[리플]" → ["엑스알피[리플]", "엑스알피", "리플"]"""
    name = detail.get("korean_name") or ""
    return [name, re.sub(r"\[.*?\]", "", name).strip(), *re.findall(r"\[(.*?)\]", name)] if name else []


def build_catalog(markets: list[str], market_list: list[dict]) -> CoinCatalog:
    """DB 마켓 목록(KRW-BTC) + 빗썸 마켓 정보(한글·영어 이름) → CoinCatalog
    - 내가 거래한 코인: 한글·영어 이름, 코드(BTC), KRW-BTC 모두
    - 거래 안 한 코인: 3글자 이상 한글 이름과 KRW-XXX만. "내 이더리움 손익"처럼 거래 안 한 코인을 물었을 때
      전체 손익을 그 코인 손익이라고 답하는 걸 잡으려고 넣어요. 짧은 이름("우", "알파", "가스")은
      보통 단어와 헷갈려서 빼요 (그래서 "트론" 같은 2글자 코인은 거래 안 했으면 못 찾아요)"""
    info = {m.get("market"): m for m in market_list if str(m.get("market", "")).startswith("KRW-")}
    traded = set(markets)
    names = {}
    for market in sorted(traded | set(info)):
        code = market.split("-", 1)[-1]
        detail = info.get(market, {})
        if market in traded:
            candidates = [market, code, *_korean_names(detail), detail.get("english_name") or ""]
            candidates = [n for n in candidates if n and not (n.isascii() and len(n) < MIN_CODE_LENGTH)]
        else:
            candidates = [market] + [n for n in _korean_names(detail) if len(n) >= MIN_UNTRADED_NAME_LENGTH]
        names[code] = tuple(dict.fromkeys(candidates))
    return CoinCatalog(names)


def load_db_markets() -> list[str]:
    from app.core.database import get_connection   # 테스트에서 DB 없이 이 모듈을 쓰려고 여기서 불러요
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT market FROM market_list")
        return [row[0] for row in cur.fetchall()]


def load_market_list() -> list[dict]:
    """빗썸 공개 마켓 목록. 실패하면 빈 목록 (DB 마켓 코드로만 찾아요)
    실패 = 연결 실패, 3초 타임아웃, 중간에 끊김, HTTP 오류, 깨진 JSON·글자, 모양이 다른 응답"""
    try:
        with urllib.request.urlopen(MARKET_LIST_URL, timeout=MARKET_LIST_TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [m for m in data if isinstance(m, dict)] if isinstance(data, list) else []
    # OSError: URLError·타임아웃·연결 끊김(ConnectionResetError)  ValueError: 깨진 JSON·글자
    # HTTPException: 응답이 중간에 잘림(IncompleteRead), 서버가 아무 말 없이 끊음
    except (OSError, ValueError, http.client.HTTPException) as e:
        log.warning("빗썸 마켓 이름 목록을 못 받았어요 (코드로만 찾아요): %s", type(e).__name__)
        return []


class CatalogCache:
    """코인 목록을 잠깐 기억해 둬요. DB를 못 읽으면 빈 목록 (코인 이름 검사를 건너뛰어요)"""

    def __init__(self, markets: Callable[[], list[str]] = load_db_markets,
                 market_list: Callable[[], list[dict]] = load_market_list, clock: Callable[[], float] = time.monotonic):
        self._markets, self._market_list, self._clock = markets, market_list, clock
        self._catalog: CoinCatalog | None = None
        self._expires = 0.0

    def __call__(self) -> CoinCatalog:
        if self._catalog is not None and self._clock() < self._expires:
            return self._catalog
        try:
            markets = self._markets()
        except Exception as e:   # DB 문제로 답 전체가 실패하면 안 돼서, 넓게 잡고 빈 목록
            log.warning("DB에서 코인 목록을 못 읽었어요 (코인 이름 검사 건너뜀): %s", type(e).__name__)
            self._catalog, self._expires = CoinCatalog(), self._clock() + RETRY_AFTER_FAILURE_SECONDS
            return self._catalog
        try:
            market_list = self._market_list()
        except Exception as e:   # 이름 목록은 있으면 좋은 것이라, 무슨 일이 있어도 DB 마켓 코드로 계속해요
            log.warning("빗썸 마켓 이름 목록 처리 실패 (코드로만 찾아요): %s", type(e).__name__)
            market_list = []
        ttl = CACHE_SECONDS if market_list else RETRY_AFTER_FAILURE_SECONDS
        self._catalog, self._expires = build_catalog(markets, market_list), self._clock() + ttl
        return self._catalog


get_catalog = CatalogCache()


_EMPTY_DASHBOARD = {"byMarket": [], "byMonth": [], "byWeekday": [], "byHour": [], "byHoldPeriod": []}


def _code(market: str) -> str:
    return market.split("-", 1)[-1]


def coin_rows(tool_results: list[dict]) -> dict[str, list[dict]]:
    """도구 결과(Spring 원본)에서 코인별 줄 모으기: 코인 코드 → 그 코인의 줄들.
    전체 요약(get_summary)에는 코인별 줄이 없어서, 요약만 불렀으면 빈 dict예요"""
    rows: dict[str, list[dict]] = {}

    def add(code: str, row: dict, to_view=None) -> None:
        # LLM이 읽은 글자(view)와 같은 모양으로 숫자를 비교해요. 모양이 다르면 원본 그대로
        try:
            row = to_view(row) if to_view else row
        except (KeyError, TypeError, ValueError):
            pass
        rows.setdefault(code, []).append(row)

    for r in tool_results:
        raw = r.get("raw")
        if r["tool"] == "get_by_market" and isinstance(raw, list):
            for row in raw:
                add(row["label"], row, lambda x: views._group(x, "코인"))
        elif r["tool"] == "get_positions" and isinstance(raw, list):
            for row in raw:
                add(_code(row["market"]), row, lambda x: views.positions_view([x])[0])
        elif r["tool"] == "get_dashboard" and isinstance(raw, dict):
            for row in raw.get("byMarket", []):
                add(row["label"], row, lambda x: views._group(x, "코인"))
            for trade in raw.get("recentTrades", []):
                add(_code(trade["market"]), trade, lambda x: views.dashboard_view(
                    {**_EMPTY_DASHBOARD, "summary": raw["summary"], "recentTrades": [x]})["기간 안 최근 매도"][0])
    return rows
