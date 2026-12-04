"""
LLM 매매 리뷰 만들기

흐름: DB에서 매매 읽기 → pandas로 요약 숫자 만들기 → 프롬프트에 넣기 → Gemini 호출 → 정해진 모양(TradeReview)으로 받기

Gemini 호출(모델 자동 전환, 30초 타임아웃)은 app/core/llm.py를 같이 써요.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import REVIEW_PROMPT_VERSION
from app.core.llm import LlmUnavailableError, generate_structured  # noqa: F401 (router가 여기서 가져가요)
from app.schemas.review import ReviewRequest, ReviewResponse, TradeReview
from app.services.trade_context import build_context, load_trades, to_prompt_view

log = logging.getLogger(__name__)

PROMPT_DIR = Path(__file__).parent.parent / "prompts"

# v1은 build_context()의 숫자를 그대로 넣어요. 그 뒤 버전은 to_prompt_view()로 바꾼 글자를 넣어요.
RAW_CONTEXT_VERSIONS = {"review_v1"}


def _load_prompt(version: str) -> str:
    path = PROMPT_DIR / f"{version}.md"
    if not path.exists():
        raise RuntimeError(f"프롬프트 파일이 없어요: {path} (.env의 REVIEW_PROMPT_VERSION 확인)")
    return path.read_text(encoding="utf-8")


# 서버가 켜질 때 바로 읽어서, 버전 이름이 틀렸으면 첫 요청 전에 알 수 있게 해요
_PROMPTS = {REVIEW_PROMPT_VERSION: _load_prompt(REVIEW_PROMPT_VERSION)}


def _prompt_template(version: str) -> str:
    if version not in _PROMPTS:
        _PROMPTS[version] = _load_prompt(version)
    return _PROMPTS[version]


def create_review(req: ReviewRequest, prompt_version: str = REVIEW_PROMPT_VERSION) -> ReviewResponse:
    """prompt_version은 v1/v2 비교 스크립트에서만 바꿔요. API는 .env 설정을 따라요."""
    sells, cycles = load_trades(req.from_date, req.to_date)
    context = build_context(sells, cycles)
    now = datetime.now(ZoneInfo("Asia/Seoul"))

    # 매도가 없으면 LLM을 부르지 않아요 (돈과 시간 아끼기)
    if context["sell_count"] == 0:
        return ReviewResponse(from_date=req.from_date, to_date=req.to_date, sell_count=0,
                              review=None, message="이 기간에는 매도 기록이 없어요.", generated_at=now)

    prompt_context = context if prompt_version in RAW_CONTEXT_VERSIONS else to_prompt_view(context)
    prompt = _prompt_template(prompt_version).format(
        from_date=req.from_date, to_date=req.to_date,
        context=json.dumps(prompt_context, ensure_ascii=False, indent=2),
    )
    review, used_model = generate_structured(prompt, TradeReview)

    return ReviewResponse(from_date=req.from_date, to_date=req.to_date,
                          sell_count=context["sell_count"], review=review,
                          model=used_model, prompt_version=prompt_version, generated_at=now)
