"""LangSmith 추적 설정 점검 (가짜 키만 써요)"""

import logging

from app.core.tracing import log_tracing_status, tracing_enabled, tracing_warnings

FAKE_SERVICE_KEY = "lsv2_sk_fake0000000000000000000000000000000000_abcd"
FAKE_PERSONAL_KEY = "lsv2_pt_fake0000000000000000000000000000000000_abcd"


def test_tracing_off_has_no_warnings():
    assert tracing_warnings({}) == []
    assert tracing_warnings({"LANGSMITH_TRACING": "false", "LANGSMITH_API_KEY": FAKE_SERVICE_KEY}) == []


def test_old_env_names_also_count():
    assert tracing_enabled({"LANGCHAIN_TRACING_V2": "true"})
    assert tracing_enabled({"LANGSMITH_TRACING": "TRUE"})


def test_missing_key_warns():
    [warning] = tracing_warnings({"LANGSMITH_TRACING": "true"})
    assert "LANGSMITH_API_KEY" in warning


def test_service_key_without_workspace_warns():
    [warning] = tracing_warnings({"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_SERVICE_KEY})
    assert "LANGSMITH_WORKSPACE_ID" in warning


def test_service_key_with_workspace_is_ok():
    env = {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_SERVICE_KEY,
           "LANGSMITH_WORKSPACE_ID": "00000000-0000-0000-0000-000000000000"}
    assert tracing_warnings(env) == []


def test_personal_key_needs_no_workspace():
    assert tracing_warnings({"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_PERSONAL_KEY}) == []


def test_log_never_contains_key(caplog):
    caplog.set_level(logging.INFO)
    log_tracing_status({"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_SERVICE_KEY})
    log_tracing_status({"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_PERSONAL_KEY,
                        "LANGSMITH_PROJECT": "demo"})
    assert "LANGSMITH_WORKSPACE_ID" in caplog.text
    assert "프로젝트 demo" in caplog.text
    assert "fake0000" not in caplog.text
