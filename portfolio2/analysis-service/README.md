# analysis-service

BitAnalyzer의 LLM 서버 (FastAPI + Gemini + LangGraph). 기간 리뷰와 매매 일지 Q&A 에이전트를 맡아요.
Spring이 기간만 보내면, 이 서버가 DB(읽기 전용 계정)에서 매매 기록을 읽어 pandas로 요약하고 Gemini에게 리뷰를 받아요.

```
POST /review {"from_date": "2026-01-01", "to_date": "2026-06-30"}
  → load_trades() (DB) → build_context() (숫자 요약) → to_prompt_view() (글자로 바꾸기, v2부터)
  → app/prompts/review_vN.md → Gemini (모델 자동 전환, 모델당 30초) → TradeReview (Pydantic으로 모양 고정)
```

## 실행

```powershell
uv run uvicorn app.main:app --reload --port 8000   # http://localhost:8000/docs
uv run pytest                                       # 단위 테스트 57개 (DB·Gemini·Spring 없이)
uv run python -m scripts.compare_prompts            # 같은 기간을 프롬프트 v1/v2로 비교
```

`.env` (커밋 금지): `.env.example`을 복사해서 채워요. DB 접속 정보, `GEMINI_API_KEY`, `GEMINI_MODELS`, `REVIEW_PROMPT_VERSION`(기본 `review_v2`), `SPRING_BASE_URL`, `INTERNAL_API_TOKEN`

## 매매 일지 Q&A 에이전트 (`POST /agent/ask`)

고객이 "최근 3개월 코인별 손익은?"처럼 물으면, Spring 통계 API를 도구로 불러 숫자 근거가 있는 답을 줘요.
채팅창은 Spring `POST /api/agent/ask`를 부르고, Spring이 user_id를 정해서 이 서버로 넘겨요.

```
START → guard ─(투자 권유·예측: "살까?", "오를까?")→ refuse (거절 + 대신 물어볼 질문) → END
          └→ plan_tools (LLM) → run_tools (코드) → write_answer (LLM) → verify (코드)
                                                                      ├─ 통과 → END
                                                                      ├─ 실패(처음) → rewrite (LLM) → verify
                                                                      └─ 또 실패 → fallback → END
```

| 노드 | LLM | 하는 일 |
|---|---|---|
| `guard` | ✕ | 문형 정규식으로 투자 권유·가격 예측·종목 추천 질문을 걸러요. "언제 팔았어?"(통과) / "지금 팔까?"(거절) |
| `plan_tools` | ○ | 오늘 날짜(한국 시간, 요일)를 받아 도구와 기간을 고름. 모양은 `ToolPlan`으로 고정. 미래 날짜·중복은 코드가 정리 |
| `run_tools` | ✕ | Spring 호출 (도구당 10초). user_id와 내부 토큰은 코드가 넣음. 결과는 `views.py`가 부호·단위·이긴/진 횟수가 붙은 한국어로 바꿈 |
| `write_answer` | ○ | 도구 결과 글자만 근거로 답 |
| `verify` | ✕ | 숫자가 도구 결과에 있는지, 손실 숫자에 `-`가 있는지, "사세요" 같은 권유 표현이 없는지 |
| `rewrite` | ○ | 검증 실패 이유를 알려 주고 한 번만 다시 씀 |
| `fallback` | ✕ | 또 실패하면: 권유 표현이 있으면 안전 문구로 바꾸고, 숫자 문제면 답은 두고 `verified=false` |

도구 4개 (LLM이 고르는 값에 user_id 칸은 없음):

| 도구 | Spring API |
|---|---|
| `get_summary(from, to)` | `/api/stats/summary` |
| `get_by_market(from, to)` | `/api/stats/by-market` |
| `get_positions()` | `/api/positions` |
| `get_dashboard(from, to)` | `/api/dashboard` |

한도 (Gemini 무료 사용량 아끼기):
- 질문 하나에 LLM 최대 4번(보통 2번), 도구 최대 3번
- 전체 90초. LLM을 부를 때 남은 시간을 넘기고, 남은 시간이 5초보다 적으면 다음 모델로 넘어가지 않고 멈춰요 (`app/core/llm.py`)
- 다시 쓰기는 남은 시간이 10초 이상일 때만
- 끝내 LLM을 못 쓰면 503 → Spring이 `status=UNAVAILABLE`과 안내 문구를 돌려줘요

user_id와 내부 토큰:
- Spring `CurrentUserProvider`가 user_id를 정해요 (지금은 고정값 `owner`, 나중에 로그인 정보).
- 도구가 Spring을 부를 때 `X-User-Id`와 `X-Internal-Token`(`.env`의 `INTERNAL_API_TOKEN`)을 같이 보내요.
- Spring은 토큰이 `agent.internal-token`과 같을 때만 `X-User-Id`를 믿고, 아니면 무시해요.

### 확장 시 고려 사항

- **스레드를 오래 잡는 구조**: 질문 하나가 `Spring(/api/agent/ask) → FastAPI → Spring(/api/stats/...)`로 돌아와요.
  Spring은 FastAPI 답을 기다리는 동안(최대 100초) 요청 스레드 하나를 계속 잡고 있고, 도구 호출마다 스레드를 하나 더 써요.
  고객이 적을 땐 괜찮지만, 동시에 질문이 많아지면 Tomcat 스레드(기본 200개)가 LLM 대기로 묶여서 대시보드 같은 다른 요청까지 느려질 수 있어요.
  - 대안 1: 채팅 요청은 바로 "접수"만 하고, 답은 작업 큐 + 폴링/SSE로 돌려주기 (비동기)
  - 대안 2: Spring에서 가상 스레드(Java 21) 또는 WebClient(논블로킹) 사용
  - 대안 3: 에이전트 도구가 읽기 전용 DB나 캐시를 직접 읽게 바꾸기 (대신 숫자 계산 위치가 두 곳이 됨)
- **고객별 데이터 분리**: 지금 통계 API는 고객이 한 명이라 user_id로 데이터를 거르지 않아요. 고객이 늘면 통계 쿼리 조건에 `CurrentUserProvider` 값을 넣어야 해요.
- **고객별 하루 질문 수 제한**: Gemini 비용과 남용을 막으려면 필요해요. (일요일 README 설계에 포함 예정)

## 프롬프트 v1 → v2 개선

### 문제
v1은 `build_context()`의 숫자를 그대로(`"realized_pnl": -123456`, `"avg_win_return_pct": 4.56`) 넘겼어요.
LLM이 이 숫자를 문장으로 옮기면서 실수를 했어요.

### 해결 방향
프롬프트 문장만 고치지 않고, **LLM이 읽는 데이터 자체를 사람이 읽기 쉬운 모양으로** 바꿨어요.
`to_prompt_view()`가 부호·단위·표본 표시를 코드로 미리 붙이고, LLM은 그대로 옮겨 쓰기만 해요.

| 숫자 (v1 입력) | 글자 (v2 입력) |
|---|---|
| `"realized_pnl": -123456` | `"실현 손익": "-123,456원 (손실)"` |
| `"avg_win_return_pct": 4.56` | `"이긴 매매만의 평균 수익률": "+4.56%"` |
| `"sell_count": 2` | `"매도 횟수": "2회 (표본 적음)"` (3회 미만은 코드가 표시) |

`build_context()`는 그대로 두고(숫자는 테스트·다른 용도로 유지), 버전은 `REVIEW_PROMPT_VERSION`으로 골라요. v1 파일도 비교용으로 남겨 뒀어요.

### 결과 비교 (같은 기간 1년, 같은 모델 `gemini-3.5-flash-lite`)

금액·수익률은 개인 정보라 형태만 적고, 예시 숫자는 가짜(+4.56% 등)로 바꿨어요.

| 확인 항목 | v1 | v2 |
|---|---|---|
| 손실 금액에 부호 붙이기 | 이전 실행에서 부호가 빠져 이익처럼 읽힘 ("OOO원의 실현 손익") | 모든 금액이 `-OOO원 (손실)` / `+OOO원 (이익)` 형태 |
| 항목 이름 그대로 쓰기 | "이긴 매매만의 평균 수익률"을 **"평균 수익률은 4.56%"**로 바꿔 불러서 잘한 점에 씀 (재현됨, 전체 수익률은 마이너스) | **"이긴 매매만의 평균 수익률은 +4.56%"**로 이름과 부호를 그대로 씀 |
| 표본 적음 판단 | 이전 실행에서 표본이 충분한(3회 이상) 코인을 "표본 적음"이라고 함 | `(표본 적음)` 붙은 1회짜리 항목에만 "참고만" 표시, 표본이 충분한 코인에는 안 씀 |
| 전체 손실인데 성과 칭찬 | 잘한 점에 "평균 수익률"을 써서 전체 성과가 좋은 것처럼 읽힘 | 잘한 점이 부분(이긴 매매, 특정 요일)에 한정됨 |
| 맞춤법 | 이전 실행에서 "휫수" 오타 | 오타 없음 |

### 남은 한계
- LLM 출력은 매번 조금씩 달라요(temperature 0.4). 위 결과는 버전별 1회 실행 비교예요.
- v2의 잘한 점에 표본 1회 항목이 들어가기도 해요("참고만" 표시는 지켰지만 근거로는 약함). 다음 버전 후보: 잘한 점·아쉬운 점에는 표본이 충분한 항목을 먼저 쓰도록 규칙 추가.
