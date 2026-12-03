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

- Spring: IntelliJ에서 `BitanalyzerApplication` 실행. 켜질 때 주문·출금 동기화 → 손익 재계산이 자동으로 돌아요.
- FastAPI: `analysis-service` 폴더에서 `uv run uvicorn app.main:app --reload --port 8000`
- Python 스크립트: `uv run python -m scripts.<파일이름>` (`-m`으로 실행해야 `app` 패키지를 찾아요)
- 대시보드 데이터 내보내기 (Spring·FastAPI 켠 상태): `uv run python -m scripts.export_dashboard` (통계만: `--skip-review`)
  → `portfolio2/dashboard/data/dashboard.json`
- Java 테스트 (Spring 없이 실행되는 순수 단위 테스트):
  - `AverageCostCalculatorTest` (8개)
  - `ReviewServiceTest` (6개, 가짜 서버로 FastAPI 응답 흉내)
- Python 테스트: `analysis-service` 폴더에서 `uv run pytest` (DB·Gemini 없이 실행)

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
7. LLM: Gemini 무료. 모델 목록은 `.env`의 `GEMINI_MODELS`(쉼표 구분)에서 앞부터 시도, 404/429/500/503/시간 초과면 다음 모델로. 모델당 30초 제한.
8. LLM 응답은 Pydantic(`TradeReview`)으로 모양 고정. 프롬프트는 `app/prompts/review_vN.md`로 버전 관리(`REVIEW_PROMPT_VERSION`).
9. 배포: 서버는 로컬에서만 돌리고, 대시보드는 정적 HTML + data.json → GitHub Pages (빗썸 IP 제한·DB 배포 문제를 피하고, 개인 금액 정보도 조절 가능).
   - 대시보드에는 실제 금액을 공개해요(2026-12-04 결정). 주문 ID·키·계좌 정보는 넣지 않아요. 자세한 건 SECURITY_GUIDE.md 3번.
10. 화면은 Streamlit 대신 HTML + CSS(Tailwind) + 차트 라이브러리로 직접 만들기.
11. Spring → FastAPI 호출은 Feign 대신 RestClient (기존 `BithumbRestClient`와 방식 통일, `@EnableFeignClients` 불필요).
    - 연결 3초, 읽기 100초 (Gemini 모델 3개 × 30초 + 여유). `application.yml`의 `analysis.*`로 바꿀 수 있어요.
    - FastAPI 실패(503, 그 밖의 오류, 연결 실패, 시간 초과) 때는 에러 대신 `status=UNAVAILABLE` + 안내 문구를 돌려줘요.
    - `build.gradle`의 openfeign 의존성은 안 쓰지만 지금은 그대로 둬요.

## 코드 규칙

- 패키지 줄과 폴더 위치를 꼭 맞추기. 실제 구조: `config/`(analysis, jwt, restApi, security, websocket), `domain/<엔티티>/repository/`, `service/`, `dto/`, `web/controller/`, `exception/`. (`domain/bithumOrder` 폴더 이름은 오타지만 그대로 둠)
- 계산 로직은 Spring과 분리된 순수 클래스로 만들고 단위 테스트를 붙이기.
- 돈·수량은 `BigDecimal`. 시각은 `OffsetDateTime`(DB에는 UTC로 저장).
- 요일·시간·월 집계는 반드시 한국 시간: `AT TIME ZONE 'Asia/Seoul'`.
- PostgreSQL native query 별칭은 큰따옴표: `AS "sellCount"` (안 그러면 소문자로 바뀌어 projection이 null).
- 주석은 한국어로, 초보가 읽어도 이해되게.
- 외부 API 호출에는 항상 타임아웃.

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
  - `--skip-review`는 기존 리뷰를 유지하고, 리뷰 기간이 지금 기간과 다르면 `"stale": true` (화면에서 "이전 기간 기준 리뷰" 안내용)
  - `dashboard/data/dashboard.json`은 루트 `.gitignore`의 `data/` 규칙에서 예외(`!portfolio2/dashboard/data/`)로 올려요

진행 중 / 다음 할 일 (순서대로):

1. HTML 대시보드 (어두운 배경 + 주황 포인트, 로고는 BitAnalyzer. 빗썸 로고 사용 금지)
2. GitHub Pages 배포 + GitHub Actions CI (테스트용 application-test.yml, 테스트 때 빗썸 연결 끄기 필요)
3. README 정리 (구조 그림, 설계 결정, 한계: 입금 코인 원가, 빗썸 앱과의 차이)

보류: 빗썸 웹소켓 v1 → v2 마이그레이션, `BithumbOrderCheckRunner`(주석 처리된 확인용, 삭제 가능), portfolio1 README 정리, 구글 클라우드 요금(Cloud Composer) 확인, 안 쓰는 openfeign 의존성 정리.
