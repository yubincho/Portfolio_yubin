"""
같은 기간을 프롬프트 v1, v2로 리뷰해서 나란히 보여줘요.

실행 (analysis-service 폴더에서):
  uv run python -m scripts.compare_prompts                         ← 기본 기간 2025-11-23 ~ 2026-11-23
  uv run python -m scripts.compare_prompts 2026-01-01 2026-06-30   ← 기간 직접 지정

주의: 로컬 DB를 읽고, Gemini를 버전 수만큼 호출해요(무료 사용량 차감).
결과는 artifacts/ 폴더에 JSON으로도 저장돼요. (.gitignore 처리됨: 개인 금액 정보)
"""

import json
import sys
from datetime import date
from pathlib import Path

from app.schemas.review import ReviewRequest
from app.services.review_service import create_review

VERSIONS = ["review_v1", "review_v2"]
DEFAULT_FROM = date(2025, 11, 23)
DEFAULT_TO = date(2026, 11, 23)
OUT_DIR = Path(__file__).parent.parent / "artifacts"


def main() -> None:
    from_date = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FROM
    to_date = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_TO
    req = ReviewRequest(from_date=from_date, to_date=to_date)

    OUT_DIR.mkdir(exist_ok=True)
    for version in VERSIONS:
        result = create_review(req, prompt_version=version)
        text = json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2)

        print(f"\n========== {version} (모델: {result.model}) ==========")
        print(text)
        (OUT_DIR / f"compare_{version}_{from_date}_{to_date}.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
