# BitAnalyzer — Claude 작업 지침

**보안 규칙은 @SECURITY_GUIDE.md를 반드시 따른다.**

## 나(사용자)에 대해, 그리고 답변 방식

- 개발을 오랜만에 다시 공부하는 초보예요. 백엔드 + AI 엔지니어 직무로 포트폴리오를 만들고 있어요.
- 한국어 해요체로, 쉽고 친절하게 설명해 주세요. 전문 용어는 처음 나올 때 한 줄로 풀어 주세요.
- 한 번에 많이 바꾸지 말고 단계별로 진행해 주세요. 큰 변경 전에는 무엇을 왜 바꾸는지 먼저 짧게 설명해 주세요.
- 파일을 만들거나 고치면 "파일 | 위치 | 할 일(새 파일/덮어쓰기)" 표로 알려 주세요.
- 에러가 나면 원인을 비유로 쉽게 설명하고, 확인할 명령어/쿼리를 같이 알려 주세요.
- 면접에서 말할 수 있는 설계 포인트가 있으면 짧게 짚어 주세요.

## 프로젝트 한 줄 요약

빗썸 거래 기록을 자동 수집 → 평균 단가 방식으로 손익 계산 → 통계 API + LLM 매매 리뷰 → 대시보드로 보여주는 프로젝트.

## 구조

```
code/                          ← Git 저장소 루트 (커밋은 여기서!)
├── portfolio1/                ← 다른 프로젝트 (서울시 상권 분석, Airflow+BigQuery). 지금은 손대지 않음
└── portfolio2/
    ├── backend/               ← Spring Boot 3.4.3, Java 17, Gradle (IntelliJ 창 1)
    └── analysis-service/      ← FastAPI, Python 3.13, uv (IntelliJ 창 2)
```

- PostgreSQL(로컬) DB 이름: `dev`
  - Spring: `postgres` 계정 (쓰기)
  - Python: `analyst` 계정 (읽기 전용. SELECT만 가능)
- 포트: Spring 8081 (8080은 다른 애플리케이션이 사용 중, `application.yml`의 `server.port`), FastAPI 8000 (`/docs` = Swagger)

## 실행 방법

- **사용자가 켜 둔 서버(Spring 8081, FastAPI 8000)가 있으면 그걸 써요. 서버를 새로 켜거나 Gradle 빌드(`bootRun`, `build`, `test` 포함)를 하기 전에 먼저 물어봐요.**
  이유: Spring이 재시작되면 빗썸 동기화 → 손익 재계산이 돌아요. Gradle이 `build/` 폴더를 바꾸면 devtools가 켜 둔 Spring을 혼자 재시작시켜요 (2026-12-05에 실제로 있었음).
- Spring: IntelliJ에서 `BitanalyzerApplication` 실행. 켜질 때 주문·출금 동기화 → 손익 재계산이 자동으로 돌아요.
- FastAPI: `analysis-service` 폴더에서 `uv run uvicorn app.main:app --reload --port 8000`
- Python 스크립트: `uv run python -m scripts.<파일이름>` (`-m`으로 실행해야 `app` 패키지를 찾아요)
- 대시보드 데이터 내보내기 (Spring·FastAPI 켠 상태): `uv run python -m scripts.export_dashboard` (통계만: `--skip-review`, 리뷰만 다시: `--only-review all` — 통계는 그대로, 1번만 시도, 실패하면 파일 안 바꾸고 멈춤, 서킷 OPEN이면 안 부름)
  → `portfolio2/dashboard/data/dashboard.json`
- 에이전트 평가 (Spring 켠 상태, FastAPI 불필요, 15~20분): `uv run python -m scripts.evaluate_agent` (`--only verify-on`, `--limit 3`, `--plan-version agent_plan_v1`)
  - 경계 질문 반복 측정 (4개×5번, 약 5분): `uv run python -m scripts.boundary_check --plan-version agent_plan_v2`, 비교표: `--compare <전.json> <후.json>`
  - 데이터셋에는 질문과 기대 행동만(정답 숫자 없음). 숫자는 채점 때 Spring API에서 받아 비교. 검증 끄기는 스크립트 안에서만(API엔 없음)
  - 두 실험 모두 성공한 질문끼리만 비교. LLM 실패는 0점이 아니라 "실패"로 따로. 답 원문은 `analysis-service/eval_results/`(gitignore)
- 채팅 예시 답변 내보내기 (Spring·FastAPI 켠 상태): `uv run python -m scripts.export_agent_examples` → `dashboard/data/agent_examples.json`
  - 질문별로 합쳐 저장: 이번에 성공한 질문만 새 값, 실패한 질문은 기존 값 유지(파일 되돌릴 필요 없음). 예시마다 `savedAt`(받은 시각). 하나도 못 받으면 파일 안 건드림
- 대시보드 보기: `dashboard` 폴더에서 `python -m http.server 5500` → `http://localhost:5500` (파일을 직접 열면 CORS·fetch가 막혀요)
  - 캐시 막기: index.html의 CSS·JS 주소 뒤 `?v=`는 파일 내용 지문(sha256 앞 10글자). `export_dashboard`가 저장 뒤 자동 갱신, CSS·JS만 고쳤으면 `uv run python -m scripts.stamp_assets` (서버 필요 없음). 손으로 고치지 않기
  - 서버 주소는 `dashboard/js/config.js`의 `API_BASE` 한 곳. 서버가 꺼져 있으면 예시 모드
- Java 테스트 (Spring 없이 실행되는 순수 단위 테스트):
  - `AverageCostCalculatorTest` (8개)
  - `ReviewServiceTest` (6개, 가짜 서버로 FastAPI 응답 흉내)
  - `AgentServiceTest` (7개, 거절 이유·걸린 시간 포함), `RequestUserResolverTest` (6개, 내부 토큰이 맞을 때만 X-User-Id 인정)
  - `RequestRateLimiterTest` (8개, 1분 3번·하루 20번·서버 전체 200번·한국 자정 초기화·막힌 요청은 안 셈), `RateLimitFilterTest` (5개, 429 + ErrorResponse + Retry-After, AI 주소만, X-Forwarded-For 첫 값), `AnalysisWakeUpTest` (3개, 5분에 한 번)
  - `AnalysisCircuitBreakerTest` (5개, CLOSED → OPEN → HALF_OPEN → CLOSED, 4xx는 실패로 안 셈)
  - `CorsConfigTest` (4개, localhost·GitHub Pages만 허용, `*` 금지)
  - `StatsServiceTest` (6개, 요약의 `lastSoldDate`·`lastExcludedSellDate`를 한국 시간으로, 보유 기간별 칸 이름·매도 기준 승률·합 = 요약 손익)
  - `GlobalExceptionHandlerTest` (14개, 400/404/405/415/원래 상태 코드/500, 500 응답에 내부 정보 없음)
- Python 테스트: `analysis-service` 폴더에서 `uv run pytest` (DB·Gemini·Spring 없이 실행, 256개)
- 대시보드 테스트: `dashboard` 폴더에서 `node --test tests/format.test.js tests/totals.test.js` (숫자 표시·도넛 조각·코인 색 16개 + data.json 두 기간의 "모든 차트 손익 합 = 총손익"·판 금액 4개. data.json을 다시 만든 뒤에 돌려요)
- 에이전트 질문 (Spring·FastAPI 켠 상태): `POST http://localhost:8081/api/agent/ask` {"question": "..."}

## 데이터 흐름과 테이블

```
빗썸 REST API ─▶ bithumb_order (주문: done + 부분 체결 후 cancel)
              └▶ bithumb_withdraw (코인 출금)
                     │ AverageCostCalculator (평균 단가, 순수 Java)
                     ▼
               trade_sell (매도 1건 = 1줄)   trade_cycle (0개→다 팔 때까지 = 1줄)
                     │                              │
        Spring StatsService (SQL 집계)     FastAPI trade_context (pandas) → Gemini 리뷰
                                                    ▲
                     Spring GET /api/review ──(RestClient, 기간만 전달)──┘
```

- `bithumb_order`, `bithumb_withdraw`는 원본, `trade_sell`, `trade_cycle`은 계산 결과(서버 켤 때마다 전부 지우고 다시 계산).
- `temp/` 패키지는 예전 웹소켓 방식 코드(보류). 새 코드에서 쓰지 않아요.

## 확정된 설계 결정 (바꾸기 전에 꼭 물어보기)

1. 손익은 평균 단가(이동평균법) — 빗썸 앱과 숫자를 맞추기 위해 FIFO 대신 선택.
2. 출금은 "판 것"이 아니라 "옮긴 것" — 손익 없이 수량·원가만 비율대로 줄여요. 출금 수수료(코인)도 같이 빼요.
3. 수수료 단위(원화/코인)는 "0.15%에 더 가까운 쪽"으로 추측. 남은 가치 1,000원 미만은 "다 판 것"으로 봐요(`DUST_KRW`).
4. 외부에서 입금한 코인은 원가를 몰라서 손익 계산에서 제외(경고만 남김).
5. 통계는 Spring + SQL, Python은 LLM 리뷰 전용. Python은 DB를 직접 읽어요(Spring은 기간만 보냄).
6. ML은 이 프로젝트에서 하지 않아요 (데이터 100여 건으로 너무 적음, 가짜 데이터 금지). 다른 프로젝트에서 검토 예정.
7. LLM: Gemini 무료. 모델 목록은 `.env`의 `GEMINI_MODELS`(쉼표 구분)에서 앞부터 시도, 404/429/500/503/504/시간 초과면 다음 모델로. 모델당 30초 제한.
8. LLM 응답은 Pydantic(`TradeReview`)으로 모양 고정. 프롬프트는 `app/prompts/review_vN.md`로 버전 관리(`REVIEW_PROMPT_VERSION`).
9. 배포(2026-12-06 변경): **수집은 로컬, 조회·AI 서버는 Render** (Spring·FastAPI 무료 웹 서비스) + Neon(PostgreSQL, 계산 결과 표만) + 대시보드는 GitHub Pages. 빗썸 키·수집은 배포하지 않아요(빗썸 IP 제한). 순서·환경 변수는 `deploy/DEPLOY.md`.
   - `market_list`·`excluded_sell`: 로컬은 뷰(`LocalViewInitializer`, prod 아닐 때 켜질 때 만듦), Neon은 `scripts/migrate_to_neon.py`가 넣은 표. 코드(coins.py, `TradeSellRepository`)는 이 이름만 읽어요.
   - prod 프로필(`application-prod.yml`, git에 올라감, 값은 `${환경 변수}`만): 수집 끔, 읽기 전용 DB, health만 공개, 사용량 제한·FastAPI 깨우기 켬.
   - 지역(12-06 배포 완료): Spring·Neon은 싱가포르, **FastAPI는 Oregon** (Gemini가 Render 싱가포르 IP를 "User location is not supported"로 거절). FastAPI 지역을 바꾸기 전에 Gemini 지원 지역인지 먼저 확인.
   - 주소: Spring `https://bitanalyzer-api.onrender.com`, FastAPI `https://bitanalyzer-ai.onrender.com`, 대시보드 `https://yubincho.github.io/Portfolio_yubin/`
   - 대시보드에는 실제 금액을 공개해요(2026-12-04 결정). 주문 ID·키·계좌 정보는 넣지 않아요. 자세한 건 SECURITY_GUIDE.md 3번.
10. 화면은 Streamlit 대신 HTML + CSS(Tailwind) + 차트 라이브러리로 직접 만들기.
11. Spring → FastAPI 호출은 Feign 대신 RestClient (기존 `BithumbRestClient`와 방식 통일, `@EnableFeignClients` 불필요).
    - 연결 3초, 읽기 100초 (Gemini 모델 3개 × 30초 + 여유). `application.yml`의 `analysis.*`로 바꿀 수 있어요.
    - FastAPI 실패(503, 그 밖의 오류, 연결 실패, 시간 초과) 때는 에러 대신 `status=UNAVAILABLE` + 안내 문구를 돌려줘요.
    - 서킷 브레이커(Resilience4j, 2026-12-05): 리뷰·에이전트가 같은 서킷 `analysisService`를 써요. 기준은 `application.yml`의 `resilience4j.circuitbreaker.instances.analysisService`.
      상태는 `/actuator/circuitbreakers`, `/actuator/health` (Actuator는 이 둘만 열어요). 시연 방법은 analysis-service README.
    - `build.gradle`의 openfeign 의존성은 안 쓰지만 지금은 그대로 둬요.
12. 에이전트 도구는 DB가 아니라 Spring 통계 API를 불러요 (2026-12-05). 그래서 호출이 Spring → FastAPI → Spring으로 돌아와요.
    - 이유: 통계 숫자를 계산하는 곳을 Spring 한 곳으로 두어 대시보드와 에이전트의 숫자가 항상 같게 하려고.
    - 리뷰(`/review`)는 기존처럼 Python이 DB를 직접 읽어요 (5번 유지).
    - user_id: Spring `CurrentUserProvider`가 정해서 FastAPI에 넘기고, 도구 호출 때 코드가 `X-User-Id`로 넣어요. Spring은 내부 토큰이 맞을 때만 이 헤더를 믿어요.
    - 사용자가 많아지면 요청 하나가 Spring 스레드를 오래 잡는 문제가 있어요 (analysis-service README "확장 시 고려 사항").

## 코드 규칙

- 패키지 줄과 폴더 위치를 꼭 맞추기. 실제 구조: `config/`(analysis, jwt, restApi, security, websocket), `domain/<엔티티>/repository/`, `service/`, `dto/`, `web/controller/`, `exception/`. (`domain/bithumOrder` 폴더 이름은 오타지만 그대로 둠)
- 계산 로직은 Spring과 분리된 순수 클래스로 만들고 단위 테스트를 붙이기.
- 돈·수량은 `BigDecimal`. 시각은 `OffsetDateTime`(DB에는 UTC로 저장).
- 요일·시간·월 집계는 반드시 한국 시간: `AT TIME ZONE 'Asia/Seoul'`.
- PostgreSQL native query 별칭은 큰따옴표: `AS "sellCount"` (안 그러면 소문자로 바뀌어 projection이 null).
- 주석은 한국어로, 초보가 읽어도 이해되게.
- 외부 API 호출에는 항상 타임아웃.
- 에러는 `BitAnalyzerException(ErrorCode, 자세한 이유)`로 던져요 (`ResponseStatusException` 쓰지 않기). 코드·문구는 `ErrorCode` 한 곳에서만. AI 실패는 에러가 아니라 200 + `status=UNAVAILABLE`.
- 에러 응답은 `GlobalExceptionHandler`가 정해요: 요청 문제 400, 없는 주소 404, 메서드 405, `ResponseStatusException`은 그 코드 그대로, 예상 못 한 에러만 500 (응답에 내부 정보 금지, 로그에만).

## 환경 주의사항 (Windows)

- 프로젝트 경로에 한글 금지 (Gradle 테스트가 `ClassNotFoundException`으로 전부 실패했었음).
- PowerShell 한글 깨짐: `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`
- `uvicorn --reload`가 안 꺼지면: `netstat -ano | findstr :8000` → LISTENING의 PID만 `taskkill /PID <PID> /F`. `.env` 변경은 서버를 껐다 켜야 반영.
- IntelliJ 창이 2개(backend / analysis-service)지만 Git 저장소는 하나. 커밋은 `code` 폴더에서.
- 커밋 전 `git status`로 빨간 파일(미스테이징) 확인 → `git add` → commit. IntelliJ에서 빈 파일만 커밋된 적 있음.
- 파일을 붙여 넣은 뒤 `Ctrl + End`로 끝까지 들어갔는지 확인 (마지막 줄이 잘린 적이 여러 번 있음).
- 빗썸 API 키는 등록된 IP에서만 동작. 집 IP가 바뀌면 빗썸 API 관리에서 다시 등록. 키 권한은 조회만(출금하기 권한 금지).
- `application.yml`의 `ddl-auto`는 `update` (create-drop 금지).

## 비밀 정보 (절대 출력·커밋 금지)

- `backend/src/main/resources/application.yml`, `analysis-service/.env` (둘 다 .gitignore)
- 빗썸 access/secret key, DB 비밀번호, `GEMINI_API_KEY`
- **설정 파일(`application*.yml`, `.env`)을 확인할 때는 내용을 출력하지 않아요** (`cat`, `Read`, 값까지 보이는 `grep` 금지, 2026-12-06 사고 뒤 추가).
  키 이름만 검색해요: 예) `grep -noE "^\s*[A-Za-z_.-]+:" application.yml`, `grep -oE "^[A-Z_]+=" .env`. 값이 있는지만 알고 싶으면 코드에서 길이·존재 여부만 출력.
  (값이 `${환경 변수}`뿐인 `application-prod.yml`은 예외로 읽어도 돼요)
- 위험한 SQL(DELETE 등)을 시험할 때는 `BEGIN; ... ROLLBACK;`으로 감싸고, 실행 전 `SELECT current_user;` 확인.
- `git push`, 테이블 삭제처럼 되돌리기 어려운 작업은 먼저 물어보기.

## 진행 상황

완료:

- 빗썸 REST 동기화(전체 코인, 페이지네이션, 중복 방지, 부분 체결 취소 주문, 출금)
- 평균 단가 손익 + 투자 기간 계산, 단위 테스트 8개 (보유 수량이 실제 잔고와 일치 확인)
- Spring 통계 API 8개: `/api/stats/{summary,by-market,by-month,by-weekday,by-hour,by-hold-period}`, `/api/trades/recent`, `/api/positions` (모두 `from`, `to` 기간 선택)
- FastAPI `POST /review` (Gemini, 모델 자동 전환, 30초 타임아웃, 매도 없으면 LLM 호출 안 함, LLM 실패 시 503)
- Spring → FastAPI 연결 (RestClient): `GET /api/review?from=&to=`, 타임아웃 + 실패 시 대체 응답(`status`: OK / NO_TRADES / UNAVAILABLE), 단위 테스트 6개
- 리뷰 프롬프트 v2: `to_prompt_view()`로 LLM 입력을 부호·단위·`(표본 적음)`이 붙은 글자로 변환, `REVIEW_PROMPT_VERSION`(기본 `review_v2`)으로 선택, pytest 10개, v1/v2 비교 결과는 `analysis-service/README.md`
  - 남은 한계: 잘한 점에 표본 1회 항목이 들어가기도 함 → v3 후보 규칙(표본 충분한 항목 우선)
- 대시보드 데이터 내보내기: Spring `GET /api/dashboard?from=&to=` (통계 묶음 + 기간 안 최근 매도 20건, 리뷰 제외)
  + `scripts/export_dashboard.py` (urllib, 기간: 최근 1년·전체 — 스크립트 맨 위 `PERIODS`에서 추가, 리뷰 사이 5초 쉼, UNAVAILABLE이면 20초 뒤 1회 재시도, 저장 전 민감 정보 검사)
  - `--skip-review`는 기존 리뷰를 유지하고, 리뷰 기간이 지금 기간과 다르면 `"stale": true` + `"staleReason": "PERIOD"` (화면에서 "이전 기간 기준 리뷰" 안내용)
  - 리뷰를 새로 못 만들면(UNAVAILABLE) 기존 OK 리뷰를 남기고 `"stale": true` + `"staleReason": "KEPT_AFTER_FAILURE"` (12-05 수정: 전에는 기존 리뷰를 `--skip-review` 때만 읽어서, 실패하면 리뷰가 비었음)
  - 대시보드는 정적 화면이라 리뷰가 없으면 서버 문구(`message`) 대신 "이 기간의 AI 리뷰를 아직 만들지 못했어요" (채팅창 라이브 문구는 그대로)
  - 리뷰 연속 실패는 서킷도 열어요: 최근 10번 중 최소 5번, 50% 이상 실패면 OPEN 30초 → 그동안 리뷰는 "분석 서버가 잠시 쉬는 중이에요"(FastAPI 안 부름)
  - `dashboard/data/dashboard.json`은 루트 `.gitignore`의 `data/` 규칙에서 예외(`!portfolio2/dashboard/data/`)로 올려요

진행 중 / 다음 할 일 (순서대로):

> 목표 변경(2026-12-05): 개인용 AI 에이전트 도구 + 공개 데모 (12-06 표현 정리: "고객용" 대신 "개인용 도구 + 공개 데모", 확장 이야기는 "여러 사용자로 확장한다면"). 각 단계가 끝나면 커밋만 하고, push는 사용자 확인 뒤에.

토 (12-05)
1. ✅ 매매 일지 Q&A 에이전트 (LangGraph, analysis-service) — 완료. 남은 시간 전달(90초 중 남은 시간이 5초 미만이면 다음 모델로 안 넘어감), 내부 토큰, 이긴·진 횟수 포함
   - FastAPI `POST /agent/ask` {question} → {answer, used_tools, verified, model}
   - Spring `POST /api/agent/ask` → FastAPI 호출 (타임아웃 + 실패 시 대체 응답, 리뷰 API와 같은 방식)
   - 도구 4개(Spring API): summary, by-market, positions, dashboard. user_id는 코드가 넣고 LLM은 못 바꿈 (지금은 고정값, 나중에 로그인 정보)
   - 흐름: 질문 검사(키워드, LLM 없이) → 도구 선택·실행 → 답 쓰기 → 숫자 검증(코드) → 틀리면 한 번만 다시 쓰기
   - ✅ 추가: 기간 매도 0건이면 답 쓰기 LLM 없이 코드(`no_sells.py`)가 "손익을 계산할 수 있는 가장 최근 매도는 ○월 ○일" 안내. 그 뒤에 손익에서 뺀 매도(입금 코인)가 있으면 이유 한 줄 추가. Spring 요약에 `lastSoldDate`, `lastExcludedSellDate`(체결된 매도인데 trade_sell에 없는 주문) 추가
     (9/5~12/5 0건은 버그 아님: trade_sell 마지막 매도 1/30, 그 뒤 매도 주문은 입금 USDT라 설계 결정 4번으로 제외)
   - 질문 하나에 LLM 최대 4번, 도구 최대 3번. 기존 `GEMINI_MODELS` 자동 전환·타임아웃 재사용
   - ✅ 추가: 응답 `used_tools`에 도구별 조회 기간(from_date, to_date), Spring 서킷 브레이커, 실패한 Gemini 모델 5분 건너뛰기
   - ✅ 추가: 범위 밖 질문 거절(plan_tools의 `out_of_scope`) + `refuseReason`(INVESTMENT_ADVICE / OUT_OF_SCOPE), Spring 응답에 `elapsedMs`(요청 받은 순간~응답)
   - ✅ 추가: 응답에 `answerSource`(LLM / RULE). 거절·매도 0건·안전 문구는 RULE → 채팅창에 "정해진 답 (AI 미사용)"
2. LangSmith 추적 + 평가
   - ✅ 추적 연결 (12-05): LangGraph가 `.env`의 `LANGSMITH_*`를 읽어 자동 기록 (프로젝트 `bitanalyzer-agent`).
     서비스 키(`lsv2_sk_`)는 `LANGSMITH_WORKSPACE_ID`도 있어야 해요 (없으면 403으로 조용히 안 들어감).
     서버 켤 때 `app/core/tracing.py`가 설정을 점검해 경고 로그 (키 값은 로그에 안 남김)
   - ✅ 평가 (12-05): `scripts/evaluate_agent.py`, 질문 14개(요약 2, 코인별 2, 손실 1, 시간대·요일 2, 매도 0건 1,
     투자 권유 2, 범위 밖 2, 섞인 1, 애매한 1), 코드 채점 5개 + LLM 채점 1개, `verify-on` vs `verify-off` → README 6번 표
   - ✅ 섞인 질문 개선 (12-05): `agent_plan_v2.md`(기본값, v1 보존, `AGENT_PLAN_PROMPT_VERSION`) + 범위 밖인데 도구를 고르면 섞인 질문으로 처리.
     경계 질문 4개×5번(`scripts/boundary_check.py`): v1 10/20 → v2 17/20. README 6번 "v1 → v2 개선"
   - 결과에서 나온 고칠 후보 (사용자가 고칠지 정함, 아직 안 고침):
   - ✅ 코인 이름 문제 (12-05, 코드로): plan 안전장치(질문에 코인 이름 + 코인별 도구 없음 → get_by_market 추가) + 검증 노드 이름 검증(금액과 같이 나온 코인이 그 코인 줄 숫자인지 → 다시 쓰기 → 정해진 문구).
     코인 목록은 `app/agent/coins.py` (DB 마켓 + 빗썸 공개 마켓 목록, 1시간 기억). `boundary_check --set coin` 이름 맞음 2/5 → 5/5, 다시 쓰기 0번 (안전장치가 먼저 막음)
     - 검증 노드가 이번 14개에서 잡은 문제 0건 → 효과를 보려면 더 어려운 질문(여러 도구, 긴 답) 추가 필요
3. 주간 리포트 `POST /agent/weekly-report`
   - 지난 7일(매도가 없으면 최근 30일) 매매 습관 분석: 연패 후 과매매, 짧은 보유 후 손절, 특정 시간대 손실 등. 숫자 근거 필수, 투자 권유 금지
   - 지금은 API만. 자동 실행(예약)은 README에 설계만
4. SECURITY_GUIDE.md 추가: LangSmith에 질문·답·도구 결과(투자 숫자)가 기록됨, user_id는 코드가 넣고 LLM은 못 바꿈, 사용자별 하루 질문 수 제한 필요 (지금은 IP당·서버 전체 제한)

일 (12-06)
5. HTML 대시보드 + 채팅창 (어두운 배경 + 주황 포인트, 로고는 BitAnalyzer. 빗썸 로고 사용 금지). 채팅창은 Spring `POST /api/agent/ask` 호출
   - ✅ 채팅창(라이브/예시 모드, CORS)은 토요일에 먼저 만듦
   - ✅ 통계 화면 (12-05): `data/dashboard.json`만 읽음(서버 안 부름), Chart.js CDN 하나, 기간 탭·요약 카드·차트 5개·최근 매도·보유 코인·AI 리뷰(stale 표시), 채팅은 오른쪽 아래 버튼. 캡처 `docs/dashboard.png`, `docs/chat.png`
     - data.json에 없어서 안 보여 주는 것: 보유 코인 지금 가격·평가 손익
     - 월(기간 안 첫 매도 달~기간 끝)·요일 7칸·시간 24칸: 매도 없는 칸은 비워 둠(0 아님), 모두 표본 적음이면 제목 옆에 한 번
   - ✅ 보유 기간 차트 방법 1 (12-05): 기간 안 매도만 더하고, 칸은 그 매도가 속한 투자의 보유 기간 (trade_sell ⨝ trade_cycle).
     다 팔지 않은 투자의 매도는 "아직 보유 중" 칸. `HoldPeriodStat`은 `cycleCount, sellCount, winRatePct(매도 기준), realizedPnl, returnRatePct(손익÷원가)`.
     같은 기준을 리뷰 입력(trade_context)·에이전트 도구 글자(views.py)에도 적용. 평균 보유 기간 카드는 그대로 "끝난 투자 기준"
     (예전: 기간 안에 끝난 투자의 '전체' 손익이라 기간 전 매도가 섞였음 → 1년 탭에서 합계 ≠ 총손익)
   - ✅ 도넛 2개 (12-05): 종목별 거래 비중(판 금액 = Spring 그룹 통계의 `sellAmount`, 5조각 넘으면 위 4개 + 기타), 승률 카드 안 이긴/진 매도. 손익은 도넛 금지
     캡처 `docs/dashboard.png`(최근 1년), `docs/dashboard-all.png`(전체), `docs/dashboard-mobile.png`·`dashboard-mobile-all.png`(390px)
   - ✅ 새 디자인(12-05 사용자 커밋 8c7bbe0, 배치·메뉴·글꼴은 그대로 둠) 뒤 고친 것 (12-06): 시간대 24시간 모두 보이게(PC 세로, 휴대폰 가로+카드 높이),
     표본 적음 흐리게+이름 아래 표시 되살림, 이익 초록·손실 빨강 통일(총 손익 카드·막대·범례. 승률 고리는 연두(이긴 매도)+연회색 `--winrate-*`, 진한 막대 안 숫자는 진한 글자),
     도넛 가운데 총 판 금액(글자는 "총 거래금액")·코인 색 고정, 표·메뉴 끝 흐림(navigation.js), 범례를 첫 차트 위로
   - ✅ (12-06) 가로 막대: 숫자가 들어갈 자리가 모자라면 축 범위를 넓혀 막대 밖에 쓰고(이름과 안 겹침), 긴 막대는 막대 안에 씀.
     "표본 적음" 두 줄이 있는 가로 차트는 줄마다 44px 이상(차트 높이를 늘림). CSS·JS `?v=` 캐시 막기(`scripts/stamp_assets.py`)
   - ✅ 흰 바탕·연두 디자인 (12-06, 사용자가 시안 3개 중 고름 · 디자인만): 흰 바탕 + 얇은 회색 테두리 카드 + 연두 강조(`--accent*`), 글꼴 Pretendard.
     왼쪽 글자 메뉴(순서: 대시보드·거래 내역·AI 리뷰·코인 현황·수익 분석, 화면 순서와 달라서 navigation.js가 화면 위치로 지금 섹션을 고름),
     요약 카드 4개(총 손익 카드는 손실 연분홍/이익 연두 + 수익률 알약 + 매도마다 더한 작은 선(기간 매도가 data.json에 다 있을 때만), 승률은 끝이 둥근 연두 고리 + 가운데 %, 매도 횟수는 월평균),
     [AI 리뷰(로봇 · 연두 바탕 한 줄 요약 · 3칸) | 종목별 거래 비중(연두 계열 도넛, 가운데 "거래 비중", 아래 총 거래금액·수수료)],
     [종목별 실현 손익 **표**(판 금액 순, 3회 미만 "표본 적음") | 월별 막대 + "기간 합계" | 최근 매도 내역(접힘: 날짜·종목·수량·매도 금액·손익·수익률 5건, 전체 보기: 시각·평균 매수가·판 가격 포함)],
     그 아래 수익 분석(보유 기간·요일·시간대, 기존 차트 규칙 그대로), 보유 코인. 제목 옆 ⓘ는 계산 기준(title).
     색·그림자는 전부 `css/variables.css` 변수 (dashboard.css·chat.css에 색 값 직접 쓰지 않기). 시안 미리보기 파일은 `dashboard/preview/`(커밋 안 함)
     - (12-06 세부) 회색 글자는 모두 `--muted-weight`(600)로 굵게, 매도 횟수·평균 보유 기간 아이콘은 숫자 줄 오른쪽 + 강조 연두(모든 폭), 제목 아래 설명 한 줄(`.overview-desc`). 승률 고리는 모든 폭에서 오른쪽 세로 가운데에 띄움(크기 `--ring`: 92px, 1400px 이하 72px, 휴대폰 76px), 숫자 줄만 고리 자리를 비우고 회색 설명은 한 줄(nowrap). AI 리뷰는 접힌 채 시작(칸마다 첫 항목) + 펼치기 버튼 1개로 세 칸 모두(`review-open`, 기간을 바꿔도 유지). 펼치면 넓은 화면에서 거래 비중 카드가 도넛 위·범례 아래 세로 배치
     - 카드 제목은 모두 `--title-font` · `--title-size` · `--title-weight: 800` (이 PC의 Pretendard는 700이 SemiBold로 그려짐)
     - 안 쓰게 된 파일(지울지 사용자가 정함): `dashboard/header-wave.svg`, `kpi-wave.svg`, `review-robot.png`, `bitAnalyzer_logo.jpg`(로고는 SVG 막대로), `js/node-background.js`는 12-06에 지움. `docs/chat.png`는 예전 어두운 채팅창 캡처
6. README (개인용 도구 + 공개 데모, 여러 사용자로 확장 설계 포함: 구조 그림, 에이전트 흐름, 보안, 사용자별 하루 질문 수 제한, 주간 리포트 예약 설계, 한계: 입금 코인 원가, 빗썸 앱과의 차이)
   - 뼈대는 토요일에 먼저 씀. ✅ 12-06 다시 정리: 맨 위 한 화면(소개·데모·캡처·성과·스택) + mermaid 그림 2개 + 문제 해결 사례 5개. 문체는 "~합니다", 표·목록은 명사형 (CLAUDE.md만 해요체). 주간 리포트는 "다음에 할 일"
7. 배포 (사용자 지시 원문 요약, 일요일에 실행)
   - ✅ 코드 준비 (12-06, 커밋만): Dockerfile·prod 프로필·사용량 제한·FastAPI 토큰 검사·옮기기 스크립트·서버 깨우기(Spring `AnalysisWakeUp` + 대시보드 최대 2분)·LangSmith 값 없으면 추적만 끔.
     로컬 확인: prod 이미지(310MB 메모리)로 health 상태만, 통계 같은 숫자, 4번째 질문 429(CORS 헤더 있음), 다른 Origin 403, FastAPI 토큰 없이 401, `migrate_to_neon --dry-run`.
   - ✅ 배포 완료 (12-06): Neon·Render(Spring 싱가포르, FastAPI Oregon)·GitHub Pages(`.github/workflows/pages.yml`). API_BASE는 Render Spring 주소
   Render(Spring, FastAPI 무료 웹 서비스) + Neon(PostgreSQL 무료) + GitHub Pages(대시보드). 빗썸 수집은 배포하지 않고 로컬에서만.
   0) 설계 결정 9번(서버는 로컬에서만)을 '수집은 로컬, 조회·AI 서버는 Render'로 바꾸기
   1) DB (Neon)
      - 필요한 테이블만 로컬 DB → Neon으로 옮기는 스크립트 (수집이 끝난 뒤 사용자가 실행). 기존 데이터는 지우고 다시 넣기
      - Neon에도 SELECT만 되는 analyst 계정, 배포된 서버는 이 계정으로만 접속. 연결은 SSL(sslmode=require)
      - 주문 ID·계좌 정보처럼 대시보드에 필요 없는 컬럼은 옮기지 않기
      - Neon으로 옮길 때 FastAPI가 읽는 마켓 목록(bithumb_order의 market 컬럼)도 옮기기. 주문 ID, 금액 같은 다른 컬럼은 빼고, 필요하면 마켓 목록만 담은 뷰나 테이블로 옮기기 (`app/agent/coins.py`의 `load_db_markets` 쿼리도 같이 바꾸기)
   2) Spring (Render, Docker)
      - Dockerfile, 메모리 한도 `-Xmx300m` 정도
      - `prod` 프로필: 빗썸 수집 Runner 끄기, 빗썸 키 넣지 않기
      - DB 주소·비밀번호·내부 토큰·FastAPI 주소는 모두 Render 환경 변수 (파일에 적지 않기)
      - CORS: GitHub Pages 주소와 `http://localhost:*`만
      - Actuator: prod에서는 health만 공개
      - 사용량 제한: `/api/agent/ask`, `/api/review`에 IP당 1분 3번, 하루 20번, 서버 전체 하루 200번. 넘으면 429 + ErrorResponse, ErrorCode에 TOO_MANY_REQUESTS 추가
   3) FastAPI (Render, Python)
      - 내부 토큰이 없거나 틀리면 모든 요청 401 (`/health`만 예외)
      - GEMINI_API_KEY, LangSmith 키, DB 접속 정보는 Render 환경 변수
   4) 대시보드
      - API_BASE를 Render의 Spring 주소로 바꾸기
      - 배포 전에 ?v= 바꾸기: `export_dashboard`(또는 CSS·JS만 고쳤으면 `scripts.stamp_assets`)를 돌려 index.html의 버전 갱신 후 커밋
      - 열자마자 Spring `/actuator/health`로 서버 깨우기 + "서버를 깨우는 중이에요 (최대 1~2분)" 표시
      - 깨우지 못하거나 시간이 넘으면 예시 모드로
      - 서버를 계속 깨워 두는 주기적 ping은 넣지 않기 (무료 시간 아끼기)
   5) 확인과 문서
      - 배포 후 확인: 통계 API, 리뷰, 에이전트 질문, 사용량 제한(1분 안 4번째 요청이 429), 토큰 없이 FastAPI 부르면 401
      - SECURITY_GUIDE.md에 배포 규칙(환경 변수, Neon analyst 계정, 공개 범위, 사용량 제한)
      - README "배포 구조" TODO를 그림과 함께 채우기
      - 비밀 정보 검사 후 커밋까지만, push는 사용자 확인 뒤

보류: GitHub Actions CI (Pages 배포는 12-06 `.github/workflows/pages.yml`로 완료: 대시보드 폴더 바뀔 때만, index.html·css·js·data만 올림, https://yubincho.github.io/Portfolio_yubin/) (테스트용 application-test.yml, 테스트 때 빗썸 연결 끄기 필요), 빗썸 웹소켓 v1 → v2 마이그레이션, `BithumbOrderCheckRunner`(주석 처리된 확인용, 삭제 가능), portfolio1 README 정리, 구글 클라우드 요금(Cloud Composer) 확인, 안 쓰는 openfeign 의존성 정리, 리뷰 프롬프트 v3(표본 충분한 항목 우선).
