# .env에서 DB 접속정보 읽기

import os
from dotenv import load_dotenv

load_dotenv()  # .env 파일 로드

# LangSmith 설정에 문제가 있으면(키 없음 등) 추적만 꺼요. langsmith가 환경 변수를 읽기 전에 해야 해서 여기서 해요
from app.core.tracing import apply_tracing_settings  # noqa: E402

TRACING_PROBLEMS = apply_tracing_settings()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    # 배포 DB(Neon)는 암호화 연결만 받아서 DB_SSLMODE=require. 비우면 psycopg2 기본값(prefer)
    "sslmode": os.getenv("DB_SSLMODE") or None,
}

# Gemini (Google AI Studio에서 발급한 키)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
# 무료로 쓸 수 있는 모델 이름은 바뀔 수 있어서 .env에서 바꿀 수 있게 함.
# GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# 쓸 모델 목록 (쉼표로 구분, 앞에서부터 시도)
# 앞 모델이 바쁘거나(503) 없거나(404) 한도 초과(429)면 다음 모델로 넘어가.
# 무료로 쓸 수 있는 모델 이름은 바뀔 수 있어서 .env에서 바꿀 수 있게.
GEMINI_MODELS = [
    m.strip()
    for m in os.getenv("GEMINI_MODELS", "gemini-3.8-flash,gemini-3.7-flash,gemini-3.5-flash-lite").split(",")
    if m.strip()
]







# 리뷰 프롬프트 버전 (app/prompts/<버전>.md). v1과 비교하고 싶으면 .env에서 review_v1로 바꿔요.
REVIEW_PROMPT_VERSION = os.getenv("REVIEW_PROMPT_VERSION", "review_v2").strip()

# ----- 에이전트 -----
# 도구 고르기(plan_tools) 프롬프트 버전 (app/prompts/<버전>.md). 예전 버전과 비교하려면 .env에서 바꿔요.
# v2: 질문에 매매 기록 부분이 조금이라도 있으면 범위 밖으로 거절하지 않아요 (섞인 질문)
AGENT_PLAN_PROMPT_VERSION = os.getenv("AGENT_PLAN_PROMPT_VERSION", "agent_plan_v2").strip()
# 도구가 부를 Spring 주소
SPRING_BASE_URL = os.getenv("SPRING_BASE_URL", "http://localhost:8081").rstrip("/")
# FastAPI → Spring 내부 호출 비밀 토큰. Spring의 agent.internal-token과 같은 값이어야
# Spring이 X-User-Id 헤더를 믿어 줘요. 비어 있으면 Spring은 헤더를 무시하고 기본 사용자를 써요.
INTERNAL_API_TOKEN = os.getenv("INTERNAL_API_TOKEN", "").strip()
# Spring이 user_id를 안 보냈을 때 쓰는 기본값 (지금은 고객이 한 명)
AGENT_DEFAULT_USER_ID = os.getenv("AGENT_DEFAULT_USER_ID", "owner").strip()
