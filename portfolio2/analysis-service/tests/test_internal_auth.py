"""내부 토큰 검사: /health만 열리고, 나머지는 토큰이 맞아야 해요"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.internal_auth import TOKEN_HEADER, internal_token_guard, token_matches

TOKEN = "test-token-not-a-real-secret"


def _client(expected: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(internal_token_guard(expected))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/agent/ask")
    def ask():
        return {"answer": "ok"}

    return TestClient(app)


def test_health_is_open_without_token():
    assert _client(TOKEN).get("/health").status_code == 200


@pytest.mark.parametrize("headers", [{}, {TOKEN_HEADER: ""}, {TOKEN_HEADER: "wrong"}, {TOKEN_HEADER: TOKEN + "x"}])
def test_missing_or_wrong_token_is_401(headers):
    res = _client(TOKEN).post("/agent/ask", headers=headers)
    assert res.status_code == 401
    assert TOKEN not in res.text


def test_right_token_passes():
    assert _client(TOKEN).post("/agent/ask", headers={TOKEN_HEADER: TOKEN}).json() == {"answer": "ok"}


def test_docs_are_closed_too():
    assert _client(TOKEN).get("/docs").status_code == 401
    assert _client(TOKEN).get("/openapi.json").status_code == 401


def test_server_without_token_refuses_everything_but_health():
    client = _client("")
    assert client.get("/health").status_code == 200
    assert client.post("/agent/ask", headers={TOKEN_HEADER: ""}).status_code == 401
    assert client.post("/agent/ask", headers={TOKEN_HEADER: "anything"}).status_code == 401


def test_token_matches_needs_both_values():
    assert token_matches("a", "a")
    assert not token_matches("", "")
    assert not token_matches("a", None)
    assert not token_matches("a", "b")


def test_real_app_guards_every_route_but_health():
    from app.main import app
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.post("/agent/ask", json={"question": "요약"}).status_code == 401
    assert client.post("/review", json={}).status_code == 401
    assert client.get("/docs").status_code == 401
