# 배포 순서 (Neon + Render + GitHub Pages)

> 값(비밀번호·키·토큰)은 이 파일에 적지 않아요. 모두 Neon·Render 화면에 직접 넣어요.
> 빗썸 수집은 배포하지 않아요. 로컬에서 수집 → 옮기기 스크립트로 Neon에 올려요.

```
[로컬] 빗썸 수집 → PostgreSQL ──migrate_to_neon.py──▶ [Neon] 표 4개 (주문 ID·금액 원본 없음)
                                                         ▲ 읽기 전용(analyst, SSL)
GitHub Pages(대시보드) ──▶ Render Spring ──내부 토큰──▶ Render FastAPI ──▶ Gemini
                              ▲  └──────── 도구 호출(통계 API) ◀────────┘
                              └ /actuator/health 로 깨우기 (Spring이 FastAPI도 깨움)
```

## 1. Neon (DB)

1. Neon에서 프로젝트를 만들어요 (지역은 Render와 가까운 곳, 예: Singapore).
2. **SQL Editor**에서 `deploy/neon_readonly_role.sql`을 열어 `<비밀번호>`만 바꿔 실행해요.
   - 콘솔의 "Roles" 화면으로 만들면 쓰기 권한이 있는 `neon_superuser`에 들어가요. 그래서 SQL로 만들어요.
   - 마지막 확인 쿼리 결과가 `false`여야 해요.
3. 대시보드의 **Connection string**(소유자 계정, 쓰기 가능)을 복사해 두어요. 옮기기에만 써요.

## 2. 데이터 옮기기 (로컬, 수집이 끝난 뒤)

PowerShell, `analysis-service` 폴더에서:

```powershell
$env:NEON_DATABASE_URL = "<Neon 소유자 연결 문자열>"
uv run python -m scripts.migrate_to_neon --dry-run
uv run python -m scripts.migrate_to_neon
Remove-Item Env:NEON_DATABASE_URL
```

- 옮기는 표: `trade_sell`(주문 ID 칸은 비움), `trade_cycle`, `market_list`(마켓 이름만), `excluded_sell`(시각만).
- Neon의 같은 이름 표는 지우고 다시 만들어요. 끝나면 줄 수와 손익 합계를 로컬과 비교해 보여 줘요.
- 다시 수집하면 이 단계만 다시 하면 돼요.

## 3. Render: FastAPI (먼저 만들어요. 주소가 Spring 설정에 필요해요)

New → **Web Service** → GitHub 저장소 연결

| 항목 | 값 |
|---|---|
| Root Directory | `portfolio2/analysis-service` |
| Language | Python 3 (`.python-version` = 3.13) |
| Build Command | `pip install uv && uv sync --frozen --no-dev` |
| Start Command | `uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |
| Instance Type | Free |

환경 변수 (Environment):

| 이름 | 설명 |
|---|---|
| `DB_HOST`, `DB_PORT`(5432), `DB_NAME` | Neon 연결 정보 |
| `DB_USER`, `DB_PASSWORD` | **analyst** (1번에서 만든 읽기 전용 계정) |
| `DB_SSLMODE` | `require` |
| `GEMINI_API_KEY` | Gemini 키 |
| `GEMINI_MODELS` | (선택) 쉼표로 구분한 모델 목록 |
| `INTERNAL_API_TOKEN` | Spring과 **같은 값**. 로컬과 다른 새 값을 써요 |
| `SPRING_BASE_URL` | Render Spring 주소 (4번을 만든 뒤 넣어요) |
| `LANGSMITH_TRACING` | `true` (끄려면 빼거나 `false`) |
| `LANGSMITH_API_KEY` | 배포용 Tracing Only 키 |
| `LANGSMITH_WORKSPACE_ID` | 워크스페이스 ID (서비스 키면 꼭 필요) |
| `LANGSMITH_PROJECT` | 예: `bitanalyzer-agent` |

LangSmith 값이 없거나 모자라면 추적만 꺼지고 서버는 정상으로 켜져요 (로그에 경고 한 줄).

## 4. Render: Spring

New → **Web Service** → 같은 저장소

| 항목 | 값 |
|---|---|
| Root Directory | `portfolio2/backend` |
| Language | Docker (`Dockerfile` 자동 인식, `prod` 프로필·`-Xmx300m`이 들어 있어요) |
| Health Check Path | `/actuator/health` |
| Instance Type | Free |

환경 변수:

| 이름 | 설명 |
|---|---|
| `DB_HOST`, `DB_NAME` | Neon 연결 정보 (`DB_PORT`는 선택, 기본 5432) |
| `DB_USER`, `DB_PASSWORD` | **analyst** |
| `ANALYSIS_BASE_URL` | Render FastAPI 주소 (`https://….onrender.com`, 끝에 `/` 없이) |
| `INTERNAL_API_TOKEN` | FastAPI와 같은 값 |
| `CORS_ALLOWED_ORIGINS` | (선택) 기본값 `https://yubincho.github.io,http://localhost:[*]` |

빗썸 키는 넣지 않아요 (prod에서는 수집이 꺼져 있어요).
Spring을 만든 뒤 FastAPI의 `SPRING_BASE_URL`에 Spring 주소를 넣고 FastAPI를 다시 배포해요.

## 5. 대시보드

1. `dashboard/js/config.js`의 `API_BASE` 한 줄을 Render Spring 주소로 바꿔요 (다른 파일은 안 바꿔도 돼요).
2. `analysis-service`에서 `uv run python -m scripts.stamp_assets` → `index.html`의 `?v=`가 바뀌어요.
3. 커밋 → push → GitHub Actions(`.github/workflows/pages.yml`)가 `index.html`·`css`·`js`·`data`만 올려요.
   - 처음 한 번: Settings → Pages → Source를 **GitHub Actions**로 고르고, Actions 탭에서 워크플로를 손으로 실행해요.
   - 주소: https://yubincho.github.io/Portfolio_yubin/

## 6. 배포 뒤 확인

```powershell
$B = "https://<spring>.onrender.com"
curl.exe -s "$B/actuator/health"
curl.exe -s "$B/api/stats/summary?from=2025-01-01&to=2026-12-31"
curl.exe -s -o NUL -w "%{http_code}" -X POST "https://<fastapi>.onrender.com/agent/ask"
```

- health는 `{"status":"UP"}`만 보여야 해요 (DB·서킷 정보 없음).
- FastAPI를 토큰 없이 부르면 `401`, `/health`는 `200`.
- 대시보드 채팅에서 1분 안에 4번째 질문 → "1분에 3번까지 물어볼 수 있어요." (429)
- 리뷰·에이전트 질문이 답하는지.
