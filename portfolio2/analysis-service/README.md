# analysis-service

BitAnalyzer의 LLM 매매 리뷰 서버 (FastAPI + Gemini).
Spring이 기간만 보내면, 이 서버가 DB(읽기 전용 계정)에서 매매 기록을 읽어 pandas로 요약하고 Gemini에게 리뷰를 받아요.

```
POST /review {"from_date": "2026-01-01", "to_date": "2026-06-30"}
  → load_trades() (DB) → build_context() (숫자 요약) → to_prompt_view() (글자로 바꾸기, v2부터)
  → app/prompts/review_vN.md → Gemini (모델 자동 전환, 모델당 30초) → TradeReview (Pydantic으로 모양 고정)
```

## 실행

```powershell
uv run uvicorn app.main:app --reload --port 8000   # http://localhost:8000/docs
uv run pytest                                       # 단위 테스트 (DB·Gemini 없이)
uv run python -m scripts.compare_prompts            # 같은 기간을 프롬프트 v1/v2로 비교
```

`.env` (커밋 금지): DB 접속 정보, `GEMINI_API_KEY`, `GEMINI_MODELS`, `REVIEW_PROMPT_VERSION`(기본 `review_v2`)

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
