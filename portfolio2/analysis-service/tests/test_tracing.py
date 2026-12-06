"""LangSmith 추적 설정 점검 (가짜 키만 써요)"""

import logging

from app.core.tracing import apply_tracing_settings, log_tracing_status, tracing_enabled, tracing_warnings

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


def test_missing_key_turns_off_only_tracing():
    env = {"LANGSMITH_TRACING": "true", "LANGCHAIN_TRACING_V2": "true"}
    problems = apply_tracing_settings(env)
    assert len(problems) == 1
    assert env["LANGSMITH_TRACING"] == "false" and env["LANGCHAIN_TRACING_V2"] == "false"
    assert not tracing_enabled(env)


def test_service_key_without_workspace_turns_off_tracing():
    env = {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_SERVICE_KEY}
    assert apply_tracing_settings(env)
    assert not tracing_enabled(env)
    assert env["LANGSMITH_API_KEY"] == FAKE_SERVICE_KEY   # 키는 건드리지 않아요


def test_good_settings_are_left_alone():
    env = {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_SERVICE_KEY, "LANGSMITH_WORKSPACE_ID": "ws-1"}
    assert apply_tracing_settings(env) == []
    assert tracing_enabled(env)


def test_tracing_off_and_no_key_is_fine():
    env = {}
    assert apply_tracing_settings(env) == []
    assert env == {}


def test_disabled_reasons_are_logged_without_key(caplog):
    caplog.set_level(logging.INFO)
    env = {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": FAKE_SERVICE_KEY}
    reasons = apply_tracing_settings(env)
    log_tracing_status(env, disabled_reasons=reasons)
    assert "추적만 껐어요" in caplog.text
    assert "fake0000" not in caplog.text
