"""모든 테스트 공통: 코인 이름 목록은 DB·빗썸 대신 빈 목록 (코인 이름 테스트는 각자 가짜 목록을 넣어요)"""

import pytest

from app.agent import coins


@pytest.fixture(autouse=True)
def _no_real_coin_catalog(monkeypatch):
    monkeypatch.setattr(coins, "get_catalog", lambda: coins.CoinCatalog())
