"""
LangSmith 추적 설정 점검 (서버 켤 때 한 번)

LangSmith는 설정이 틀려도 에러를 내지 않고, 기록을 조용히 버려요 (요청마다 403만 로그에 남아요).
그래서 켤 때 흔한 실수를 미리 찾아서 경고를 남겨요.

- 서비스 키(lsv2_sk_)는 조직 전체용 키라 어느 워크스페이스에 기록할지 알려 줘야 해요
  → .env에 LANGSMITH_WORKSPACE_ID가 없으면 프로젝트 조회·기록이 모두 403이에요.
  (개인 키 lsv2_pt_는 워크스페이스가 정해져 있어서 필요 없어요)

키 값은 절대 로그에 남기지 않아요. "있다/없다"와 키 종류만 말해요.
"""

import logging
import os
from collections.abc import Mapping

log = logging.getLogger(__name__)

SERVICE_KEY_PREFIX = "lsv2_sk_"


def _env(env: Mapping[str, str], name: str) -> str:
    """LANGSMITH_ 이름을 먼저, 예전 이름(LANGCHAIN_)을 다음으로 봐요 (langsmith 패키지와 같은 순서)"""
    return (env.get(f"LANGSMITH_{name}") or env.get(f"LANGCHAIN_{name}") or "").strip()


def tracing_enabled(env: Mapping[str, str]) -> bool:
    return (_env(env, "TRACING") or _env(env, "TRACING_V2")).lower() == "true"


def tracing_warnings(env: Mapping[str, str]) -> list[str]:
    """추적을 켰는데 기록이 안 들어갈 설정이면 그 이유들. 문제 없거나 추적을 껐으면 빈 리스트"""
    if not tracing_enabled(env):
        return []
    key = _env(env, "API_KEY")
    if not key:
        return ["LANGSMITH_TRACING=true인데 LANGSMITH_API_KEY가 없어요. 추적 기록이 들어가지 않아요."]
    if key.startswith(SERVICE_KEY_PREFIX) and not _env(env, "WORKSPACE_ID"):
        return ["서비스 키(lsv2_sk_)를 쓰는데 LANGSMITH_WORKSPACE_ID가 없어요. "
                "LangSmith가 403으로 거절해서 추적 기록이 들어가지 않아요. "
                "LangSmith 설정 화면의 Workspace ID를 .env에 넣어 주세요."]
    return []


def log_tracing_status(env: Mapping[str, str] | None = None) -> None:
    env = os.environ if env is None else env
    if not tracing_enabled(env):
        log.info("LangSmith 추적: 꺼짐")
        return
    problems = tracing_warnings(env)
    for problem in problems:
        log.warning("LangSmith 추적 설정 문제: %s", problem)
    if not problems:
        log.info("LangSmith 추적: 켜짐 (프로젝트 %s)", _env(env, "PROJECT") or "default")
