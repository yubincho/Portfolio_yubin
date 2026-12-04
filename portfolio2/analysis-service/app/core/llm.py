"""
Gemini 호출 공용 함수 (리뷰, 에이전트가 같이 써요)

- 정해진 모양(Pydantic)으로만 답하게 해요.
- GEMINI_MODELS를 앞에서부터 시도하고, 바쁘거나(503) 한도 초과(429), 시간 초과(504) 등이면 다음 모델로 넘어가요.
- 모델 하나당 최대 30초를 기다려요.
- 실패한 모델(404/429/500/503/504/시간 초과)은 5분 동안 건너뛰어요. 바쁜 모델에 30초씩 다시 기다리지 않으려고요.
  모든 모델이 건너뛰기 상태면, 그래도 한 번은 전부 시도해요. (아무것도 안 부르고 실패하는 것보다 나아요)
- deadline(마감 시각)을 주면, 남은 시간이 부족할 때 다음 모델로 넘어가지 않고 멈춰요.
  예) 에이전트는 질문 하나에 전체 90초. 남은 시간이 3초인데 새 모델을 부르면 어차피 시간 안에 못 끝나요.

LLM 회사를 바꾸고 싶으면 이 파일만 바꾸면 돼요.
"""

import logging
import time

from google import genai
from pydantic import BaseModel

from app.core.config import GEMINI_API_KEY, GEMINI_MODELS

log = logging.getLogger(__name__)

# 모델 하나당 최대 대기 시간
LLM_TIMEOUT_SECONDS = 30
# 남은 시간이 이것보다 적으면 새 호출을 시작하지 않아요 (답 하나 받는 데 보통 몇 초는 걸려요)
MIN_SECONDS_PER_CALL = 5

# 이 에러들은 "다른 모델로 다시 해 보면 될 수도 있는" 에러예요.
#   404: 이 모델을 쓸 수 없음 / 429: 무료 사용량 초과 / 500, 503: Google 서버가 바쁘거나 일시 오류
#   504: Google 쪽 시간 초과 (DEADLINE_EXCEEDED)
RETRYABLE_CODES = {404, 429, 500, 503, 504}

# 실패한 모델을 건너뛰는 시간 (초)
MODEL_COOLDOWN_SECONDS = 300
# 모델 이름 → 이 시각(time.monotonic())까지 건너뛰기. 서버를 껐다 켜면 비어요 (서버 한 대 기준의 간단한 방식)
_cooldown_until: dict[str, float] = {}

_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


class LlmUnavailableError(Exception):
    """LLM을 부를 수 없거나, 응답이 이상하거나, 시간이 부족할 때"""


def remaining_seconds(deadline: float | None) -> float:
    """마감까지 남은 초. deadline이 없으면 무한대"""
    return float("inf") if deadline is None else deadline - time.monotonic()


def _models_to_try() -> list[str]:
    """건너뛰기 중이 아닌 모델만 (순서는 GEMINI_MODELS 그대로). 전부 건너뛰기 중이면 전부"""
    now = time.monotonic()
    ready = [m for m in GEMINI_MODELS if _cooldown_until.get(m, 0) <= now]
    if ready:
        return ready
    log.warning("모든 모델이 건너뛰기 중이에요 → 그래도 한 번씩 시도")
    return list(GEMINI_MODELS)


def _mark_failed(model: str) -> None:
    _cooldown_until[model] = time.monotonic() + MODEL_COOLDOWN_SECONDS


def generate_structured(prompt: str, schema: type[BaseModel], *,
                        deadline: float | None = None, temperature: float = 0.4) -> tuple[BaseModel, str]:
    """GEMINI_MODELS를 앞에서부터 시도해요. 성공하면 (정해진 모양의 답, 쓴 모델 이름)을 돌려줘요.

    deadline: time.monotonic() 기준 마감 시각. 남은 시간이 MIN_SECONDS_PER_CALL보다 적으면
              다음 모델을 부르지 않고 LlmUnavailableError를 던져요.
    """
    if _client is None:
        raise LlmUnavailableError(".env에 GEMINI_API_KEY가 없어요")

    last_error = "사용할 모델이 없어요 (.env의 GEMINI_MODELS 확인)"
    for model in _models_to_try():
        left = remaining_seconds(deadline)
        if left < MIN_SECONDS_PER_CALL:
            log.warning("남은 시간 %.1f초 → %s 호출 안 하고 멈춤", left, model)
            raise LlmUnavailableError(f"시간 부족 (남은 {max(left, 0):.0f}초, 마지막 오류: {last_error})")

        # 이번 호출은 "모델당 30초"와 "전체 남은 시간" 중 짧은 쪽까지만 기다려요
        timeout = min(LLM_TIMEOUT_SECONDS, left)
        log.info("Gemini %s 호출 시작 (최대 %.0f초)", model, timeout)
        try:
            response = _client.models.generate_content(
                model=model,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": schema,        # 이 모양으로만 답하게 강제
                    "temperature": temperature,       # 낮을수록 차분하고 일관된 답
                    "http_options": {"timeout": int(timeout * 1000)},   # 밀리초 단위
                },
            )
        except Exception as e:
            code = getattr(e, "code", None)
            timed_out = "timeout" in type(e).__name__.lower()   # 시간 초과도 다음 모델로
            last_error = f"{model}: {'시간 초과' if timed_out else e}"
            if code in RETRYABLE_CODES or timed_out:
                _mark_failed(model)
                log.warning("Gemini %s 실패(%s) → 다음 모델 시도", model, "시간 초과" if timed_out else code)
                continue
            log.warning("Gemini 호출 실패: %s", e)   # 키가 틀렸거나(401/403) 요청 자체가 잘못된 경우
            raise LlmUnavailableError(last_error) from e

        if response.parsed is None:
            log.warning("Gemini %s 응답이 정해진 모양이 아니에요: %s", model, response.text)
            last_error = f"{model}: 응답 형식 오류"
            continue

        _cooldown_until.pop(model, None)
        log.info("Gemini 응답 성공 (모델: %s)", model)
        return response.parsed, model

    raise LlmUnavailableError(last_error)
