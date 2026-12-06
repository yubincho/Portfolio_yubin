# analysis-service

BitAnalyzer의 LLM 서버(FastAPI + Gemini + LangGraph)입니다. 기간 리뷰와 매매 일지 Q&A 에이전트를 맡습니다.
Spring이 기간만 보내면, 이 서버가 DB(읽기 전용 계정)에서 매매 기록을 읽어 pandas로 요약하고 Gemini에게 리뷰를 받습니다.

```
POST /review {"from_date": "2026-01-01", "to_date": "2026-06-30"}
  → load_trades() (DB) → build_context() (숫자 요약) → to_prompt_view() (글자로 바꾸기, v2부터)
  → app/prompts/review_vN.md → Gemini (모델 자동 전환, 모델당 30초) → TradeReview (Pydantic으로 모양 고정)
```

## 실행

```powershell
uv run uvicorn app.main:app --reload --port 8000   # http://localhost:8000/docs
uv run pytest                                       # 단위 테스트 256개 (DB·Gemini·Spring 없이)
uv run python -m scripts.compare_prompts            # 같은 기간을 프롬프트 v1/v2로 비교
uv run python -m scripts.evaluate_agent            # LangSmith 평가 verify-on vs verify-off (Spring만 켜면 됨, 15~20분)
uv run python -m scripts.boundary_check            # 경계 질문 4개 × 5번 (섞인 질문 판단이 흔들리는지)
uv run python -m scripts.boundary_check --set coin  # 코인 질문 2개 × 5번 (이름 맞음 + 다시 쓰기 횟수, --no-coin-checks로 고치기 전)
uv run python -m scripts.migrate_to_neon --dry-run  # 배포 DB(Neon)로 옮길 표 미리 보기 (DEPLOY.md 2번)
```

`.env`(커밋 금지)는 `.env.example`을 복사해서 채웁니다. DB 접속 정보, `GEMINI_API_KEY`, `GEMINI_MODELS`, `REVIEW_PROMPT_VERSION`(기본 `review_v2`), `AGENT_PLAN_PROMPT_VERSION`(기본 `agent_plan_v2`), `SPRING_BASE_URL`, `INTERNAL_API_TOKEN`, LangSmith 설정(`LANGSMITH_*`)이 들어갑니다.

### 배포 (Render, Oregon)

- Build: `pip install uv && uv sync --frozen --no-dev`, Start: `uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port $PORT`, Health Check: `/health`
- 지역: Oregon. Gemini API가 Render 싱가포르 IP를 `User location is not supported`로 거절해서 이 서버만 미국에 배치
- 모든 요청은 `X-Internal-Token`이 `INTERNAL_API_TOKEN`과 같아야 통과 (`/health`만 예외, 토큰 미설정이면 모두 401)
- DB는 Neon `analyst` + `DB_SSLMODE=require`. 환경 변수 목록: [../deploy/DEPLOY.md](../deploy/DEPLOY.md)
- LangSmith 값이 없거나 모자라면 추적만 끄고 서버는 정상 시작 (시작 로그에 경고 한 줄)

## 매매 일지 Q&A 에이전트 (`POST /agent/ask`)

사용자가 "최근 3개월 코인별 손익은?"처럼 물으면, Spring 통계 API를 도구로 불러 숫자 근거가 있는 답을 줍니다.
채팅창은 Spring `POST /api/agent/ask`를 부르고, Spring이 user_id를 정해서 이 서버로 넘깁니다.

```
START → guard ─(투자 권유·예측: "살까?", "오를까?")→ refuse (INVESTMENT_ADVICE) → END
          └→ plan_tools (LLM) ─(범위 밖: 날씨, 주식, 일반 상식)→ refuse_out_of_scope (OUT_OF_SCOPE) → END
                └→ run_tools (코드) ─(기간 매도 0건)→ no_sells (코드, Gemini 안 부름) → END
                      └→ write_answer (LLM) → verify (코드)
                                                                      ├─ 통과 → END
                                                                      ├─ 실패(처음) → rewrite (LLM) → verify
                                                                      └─ 또 실패 → fallback → END
```

| 노드 | LLM | 하는 일 |
|---|---|---|
| `guard` | ✕ | 문형 정규식으로 투자 권유·가격 예측·종목 추천 질문 차단. "언제 팔았어?"(통과) / "지금 팔까?"(거절) |
| `plan_tools` | ○ | 오늘 날짜(한국 시간, 요일)를 받아 도구와 기간 선택. 모양은 `ToolPlan`으로 고정, 미래 날짜·중복은 코드가 정리. 프롬프트 `agent_plan_v2`: 매매 기록 부분이 조금이라도 있으면 범위 밖으로 거절하지 않음. 범위 밖이라면서 도구를 고르면 섞인 질문으로 보고 도구 호출. 질문에 코인 이름이 있는데 코인별 도구(`get_by_market`/`get_dashboard`)가 없으면 코드가 `get_by_market`을 같은 기간으로 추가 (도구를 하나도 안 고른 거절은 그대로) |
| `refuse_out_of_scope` | ✕ | `out_of_scope=true`(매매 기록과 관계없는 질문)이면 도구 없이 정해진 문구로 거절 |
| `run_tools` | ✕ | Spring 호출 (도구당 10초). user_id와 내부 토큰은 코드가 넣음. 결과는 `views.py`가 부호·단위·이긴/진 횟수가 붙은 한국어로 변환 |
| `no_sells` | ✕ | 매도 통계 도구만 불렀고 그 기간 매도가 0건이면 손익·수익률·수수료를 말하지 않고 "이 기간(9/5~12/5)에는 매도 기록이 없어요. 손익을 계산할 수 있는 가장 최근 매도는 ○월 ○일이에요. 기간을 넓혀서 물어보시겠어요?"로 답함. 그 날짜 뒤에 손익에서 뺀 매도(밖에서 입금한 코인)가 있으면 이유를 한 줄 덧붙임. 날짜는 Spring 요약의 `lastSoldDate`·`lastExcludedSellDate`(코인별 도구만 불렀으면 요약 API를 한 번 더 호출). 보유 현황을 같이 물으면 LLM이 답함 |
| `write_answer` | ○ | 도구 결과 글자만 근거로 답 |
| `verify` | ✕ | 숫자가 도구 결과에 있는지, 손실 숫자에 `-`가 있는지, "사세요" 같은 권유 표현이 없는지, 금액과 같은 문장에 나온 코인이 코인별 결과에 있고 그 금액이 그 코인 줄의 숫자인지 확인 (`coins.py`, `verify_coin_names`) |
| `rewrite` | ○ | 검증 실패 이유를 알려 주고 한 번만 다시 씀 |
| `fallback` | ✕ | 또 실패하면: 권유 표현은 안전 문구, 코인 이름 문제는 "그 코인 기록을 확인하지 못했다"는 정해진 문구로 교체. 숫자 문제는 답을 두고 `verified=false` |

**코인 이름 목록** (`app/agent/coins.py`, 하드코딩 없음): 거래한 코인은 DB `market_list`(마켓 이름만 담은 표/뷰, analyst로 SELECT만), 한글·영어 이름과 거래 안 한 코인은 빗썸 공개 API `/v1/market/all`(키 없음, 3초 타임아웃)에서 받아 1시간 기억합니다.
`market_list`는 로컬에서는 Spring이 `bithumb_order`로 만드는 뷰이고, 배포 DB(Neon)에서는 옮기기 스크립트가 마켓 이름만 넣은 표입니다. 그래서 Neon에는 주문 ID나 금액이 없습니다.

- 거래한 코인은 모든 이름(비트코인, Bitcoin, BTC, KRW-BTC), 거래 안 한 코인은 3글자 이상 한글 이름과 `KRW-XXX`만 검색 ("우", "알파" 같은 짧은 이름은 보통 단어와 헷갈려서 제외)
- "비트코인"과 "비트코인캐시"처럼 겹치면 긴 이름부터 검색
- DB를 못 읽으면 코인 검사를 건너뜀. 빗썸 목록이 실패·느림·끊김·깨진 응답이면 DB 마켓 코드(BTC, KRW-BTC)로만 검색 (답 전체가 실패하지 않게, 5분 뒤 재시도)

도구 4개 (LLM이 고르는 값에 user_id 칸은 없음):

| 도구 | Spring API |
|---|---|
| `get_summary(from, to)` | `/api/stats/summary` |
| `get_by_market(from, to)` | `/api/stats/by-market` |
| `get_positions()` | `/api/positions` |
| `get_dashboard(from, to)` | `/api/dashboard` |

응답의 `used_tools`에는 부른 도구와 **조회 기간**이 들어갑니다. 화면에서 "어느 기간 숫자인지" 보여 줄 수 있습니다.

```json
"used_tools": [
  {"tool": "get_summary", "from_date": "2026-09-05", "to_date": "2026-12-05"},
  {"tool": "get_positions", "from_date": null, "to_date": null}
]
```
- `from_date`가 `null`이면 처음 거래부터, `to_date`를 정하지 않았으면 오늘까지
- 보유 현황처럼 기간이 없는 도구는 둘 다 `null`

한도 (Gemini 무료 사용량 절약):
- 질문 하나에 LLM 최대 4번(보통 2번), 도구 최대 3번
- 전체 90초. LLM을 부를 때 남은 시간을 넘기고, 남은 시간이 5초보다 적으면 다음 모델로 넘어가지 않고 중단 (`app/core/llm.py`)
- 다시 쓰기는 남은 시간이 10초 이상일 때만
- 실패한 모델(404/429/500/503/504/시간 초과)은 **5분 동안 건너뜀**. 모든 모델이 건너뛰기 중이면 한 번씩은 시도
  (건너뛰기 목록은 서버 메모리에만 있어서 서버를 여러 대 띄우면 서버마다 따로 관리됨)
- 끝내 LLM을 못 쓰면 503 → Spring이 `status=UNAVAILABLE`과 안내 문구 반환

user_id와 내부 토큰:
- Spring `CurrentUserProvider`가 user_id 결정 (지금은 고정값 `owner`, 확장 시 로그인 정보)
- 도구가 Spring을 부를 때 `X-User-Id`와 `X-Internal-Token`(`INTERNAL_API_TOKEN`)을 함께 전송
- Spring은 토큰이 `agent.internal-token`과 같을 때만 `X-User-Id`를 신뢰하고, 아니면 무시

### 확장 시 고려 사항

- **스레드를 오래 잡는 구조**: 질문 하나가 `Spring(/api/agent/ask) → FastAPI → Spring(/api/stats/...)`로 돌아옵니다.
  Spring은 FastAPI 답을 기다리는 동안(최대 100초) 요청 스레드 하나를 계속 잡고 있고, 도구 호출마다 스레드를 하나 더 씁니다.
  사용자가 적을 때는 괜찮지만, 동시 질문이 많아지면 Tomcat 스레드(기본 200개)가 LLM 대기로 묶여 대시보드 같은 다른 요청까지 느려질 수 있습니다.
  - 대안 1: 채팅 요청은 바로 "접수"만 하고, 답은 작업 큐 + 폴링/SSE로 반환 (비동기)
  - 대안 2: Spring에서 가상 스레드(Java 21) 또는 WebClient(논블로킹) 사용
  - 대안 3: 에이전트 도구가 읽기 전용 DB나 캐시를 직접 읽게 변경 (대신 숫자 계산 위치가 두 곳이 됨)
- **사용자별 데이터 분리**: 지금 통계 API는 사용자가 한 명이라 user_id로 데이터를 거르지 않습니다. 여러 사용자로 확장하면 통계 쿼리 조건에 `CurrentUserProvider` 값을 넣어야 합니다.
- **사용자별 하루 질문 수 제한**: 지금은 Spring이 IP당(1분 3번, 하루 20번)과 서버 전체(하루 200번)로 제한합니다. 로그인이 생기면 사용자 기준으로 바꿔야 합니다.

## 서킷 브레이커 (Spring → analysis-service)

FastAPI가 꺼져 있거나 계속 실패하면, Spring이 요청마다 기다리지 않도록 **두꺼비집**처럼 잠시 연결을 끊습니다. (Resilience4j)

```
CLOSED (평소: 그대로 호출)
  │ 최근 10번 중 50% 이상 실패 (최소 5번 호출 뒤 판단)
  ▼
OPEN (FastAPI를 부르지 않고 바로 "분석 서버가 잠시 쉬는 중이에요" 대체 응답)
  │ 30초 뒤 자동으로
  ▼
HALF_OPEN (2번만 시험 호출)
  ├─ 성공 → CLOSED
  └─ 실패 → 다시 OPEN
```

- 리뷰(`/api/review`)와 에이전트(`/api/agent/ask`)가 **같은 서킷** 사용 (같은 FastAPI 서버를 부르기 때문)
- 실패로 세는 것: 연결 실패, 시간 초과, 5xx(FastAPI가 "LLM을 지금 못 쓴다"고 주는 503 포함). 4xx는 서버 고장이 아니라 요청 문제라 제외
- 기준은 `application.yml`의 `resilience4j.circuitbreaker.instances.analysisService`에서 변경
  (`failure-rate-threshold`, `wait-duration-in-open-state`, `sliding-window-size`, `permitted-number-of-calls-in-half-open-state` 등)
- 상태 보기(로컬): `GET http://localhost:8081/actuator/circuitbreakers`, `GET http://localhost:8081/actuator/health`
  - 서킷이 OPEN이어도 Spring 자체는 살아 있으므로 health 전체를 DOWN으로 만들지 않음
  - 배포(prod)에서는 health 상태만 공개하고 서킷 정보는 숨김

### 시연 방법

1. Spring, FastAPI를 켜고 상태 확인 → `"state": "CLOSED"`
   ```powershell
   Invoke-RestMethod http://localhost:8081/actuator/circuitbreakers | ConvertTo-Json -Depth 5
   ```
2. **FastAPI 끄기** (uvicorn 창에서 `Ctrl + C`)
3. 질문을 5번 보내기 → 모두 "분석 서버에 연결할 수 없어요"
   ```powershell
   1..5 | % { Invoke-RestMethod -Method Post http://localhost:8081/api/agent/ask -ContentType "application/json; charset=utf-8" -Body '{"question":"최근 3개월 손익은?"}' }
   ```
4. 상태 확인 → `"state": "OPEN"`. 이때 질문하면 기다리지 않고 바로 "분석 서버가 잠시 쉬는 중이에요"
5. **30초 기다리기** → 상태 확인 → `"state": "HALF_OPEN"`
6. **FastAPI 켜기** → 질문 2번(시험 호출) → 상태 확인 → `"state": "CLOSED"`
   - FastAPI를 켜기 전에 질문하면 시험 호출이 실패해서 다시 OPEN

### 실제 시연 결과 (2026-12-05, 로컬)

질문은 "지금 팔까?"를 사용했습니다. guard가 LLM 없이 바로 거절하는 질문이라 Gemini 상태와 관계없이 FastAPI 연결만 시험할 수 있습니다.
상태 값은 요청 직후 `GET /actuator/circuitbreakers`의 `analysisService` 값입니다.

| 단계 | 한 일 | 요청 | 응답 시간 | 응답 | 서킷 상태 (실패율, 실패 수, 차단 수) |
|---|---|---|---|---|---|
| 1 | FastAPI 켜진 상태 | 1 | 434ms | OK (거절 답) | CLOSED |
| | | 2 | 49ms | OK | CLOSED (버퍼 2, 실패 0) |
| 2 | FastAPI 끄고 요청 | 1 | 44ms | UNAVAILABLE "분석 서버에 연결할 수 없어요" | CLOSED |
| | | 2 | 44ms | UNAVAILABLE (연결 실패) | CLOSED |
| | | 3 | 56ms | UNAVAILABLE (연결 실패) | **OPEN** (60%, 실패 3/5) |
| | | 4 | 39ms | UNAVAILABLE "분석 서버가 잠시 쉬는 중이에요" (FastAPI 안 부름) | OPEN (차단 1) |
| 3 | 30초 기다림 (요청 없음) | - | - | - | **HALF_OPEN** (자동) |
| 4 | FastAPI 켜고 요청 | 1 | 139ms | OK (시험 호출 1) | HALF_OPEN |
| | | 2 | 18ms | OK (시험 호출 2) | **CLOSED** |
| | | 3 | 23ms | OK | CLOSED |

- 최근 5번 중 3번 실패(60% ≥ 50%)에서 OPEN (최소 5번 호출 뒤 판단, 앞의 성공 2번 포함)
- 로컬에서는 FastAPI가 꺼지면 "연결 거부"가 바로 와서 실패도 빠릅니다(약 40ms). 서킷의 효과가 크게 보이는 경우는 **FastAPI가 멈춰서 응답이 없을 때**입니다.
  서킷이 없으면 요청마다 읽기 제한 시간(100초)까지 Spring 스레드를 잡고 기다리지만, OPEN이면 바로 대체 응답을 줍니다.

## 운영 확장 시 고려 사항

- **유료 모델 + 서킷 브레이커**: 지금은 Gemini 무료 등급이라 503(바쁨)·429(한도 초과)가 자주 납니다.
  안정적으로 운영하려면 유료 등급(사용량 보장)으로 바꾸고, 서킷 브레이커로 장애가 길어질 때 빨리 대체 응답을 줘야 합니다.
  - 지금 서킷은 Spring → FastAPI 한 곳에만 있음. LLM 쪽은 "실패한 모델 5분 건너뛰기"가 비슷한 역할
  - 서버를 여러 대 띄우면 서킷 상태와 모델 건너뛰기 목록이 서버마다 따로 관리됨. 필요하면 Redis 같은 공유 저장소로 이전
- **모델 비용 관리**: 질문당 LLM 호출 수(최대 4번)와 사용량 제한으로 비용 상한 설정
- **장애 알림**: 서킷이 OPEN이 되면 알림(슬랙 등)을 보내도록 Actuator 지표를 모니터링에 연결

## 프롬프트 v1 → v2 개선

### 문제
v1은 `build_context()`의 숫자를 그대로(`"realized_pnl": -123456`, `"avg_win_return_pct": 4.56`) 넘겼습니다.
LLM이 이 숫자를 문장으로 옮기면서 실수를 했습니다.

### 해결 방향
프롬프트 문장만 고치지 않고, **LLM이 읽는 데이터 자체를 사람이 읽기 쉬운 모양으로** 바꿨습니다.
`to_prompt_view()`가 부호·단위·표본 표시를 코드로 미리 붙이고, LLM은 그대로 옮겨 쓰기만 합니다.

| 숫자 (v1 입력) | 글자 (v2 입력) |
|---|---|
| `"realized_pnl": -123456` | `"실현 손익": "-123,456원 (손실)"` |
| `"avg_win_return_pct": 4.56` | `"이긴 매매만의 평균 수익률": "+4.56%"` |
| `"sell_count": 2` | `"매도 횟수": "2회 (표본 적음)"` (3회 미만은 코드가 표시) |

`build_context()`는 그대로 두고(숫자는 테스트·다른 용도로 유지), 버전은 `REVIEW_PROMPT_VERSION`으로 고릅니다. v1 파일도 비교용으로 남겨 두었습니다.

### 결과 비교 (같은 기간 1년, 같은 모델 `gemini-3.5-flash-lite`)

금액·수익률은 개인 정보라 형태만 적고, 예시 숫자는 가짜(+4.56% 등)로 바꿨습니다.

| 확인 항목 | v1 | v2 |
|---|---|---|
| 손실 금액에 부호 붙이기 | 이전 실행에서 부호가 빠져 이익처럼 읽힘 ("OOO원의 실현 손익") | 모든 금액이 `-OOO원 (손실)` / `+OOO원 (이익)` 형태 |
| 항목 이름 그대로 쓰기 | "이긴 매매만의 평균 수익률"을 **"평균 수익률은 4.56%"**로 바꿔 불러서 잘한 점에 씀 (재현됨, 전체 수익률은 마이너스) | **"이긴 매매만의 평균 수익률은 +4.56%"**로 이름과 부호를 그대로 씀 |
| 표본 적음 판단 | 이전 실행에서 표본이 충분한(3회 이상) 코인을 "표본 적음"이라고 함 | `(표본 적음)` 붙은 1회짜리 항목에만 "참고만" 표시, 표본이 충분한 코인에는 안 씀 |
| 전체 손실인데 성과 칭찬 | 잘한 점에 "평균 수익률"을 써서 전체 성과가 좋은 것처럼 읽힘 | 잘한 점이 부분(이긴 매매, 특정 요일)에 한정됨 |
| 맞춤법 | 이전 실행에서 "휫수" 오타 | 오타 없음 |

### 남은 한계
- LLM 출력은 매번 조금씩 다름(temperature 0.4). 위 결과는 버전별 1회 실행 비교
- v2의 잘한 점에 표본 1회 항목이 들어가기도 함("참고만" 표시는 지켰지만 근거로는 약함). 다음 버전 후보: 잘한 점·아쉬운 점에는 표본이 충분한 항목을 먼저 쓰도록 규칙 추가
