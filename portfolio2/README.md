<p align="left">
  <img src="docs/logo.png" alt="BitAnalyzer 로고: 올라가는 막대(손익 통계), 반짝이(AI), 체크(코드 검증)" width="300">
</p>

# BitAnalyzer

### 빗썸 매매 기록 분석 AI 에이전트

**제 빗썸 매매 기록을 분석하는 개인용 AI 에이전트 도구입니다. 투자 권유는 하지 않고, 숫자는 코드로 검증합니다.**

🔗 **데모: https://yubincho.github.io/Portfolio_yubin/**
> 무료 서버라 첫 AI 답변은 1분쯤 걸릴 수 있습니다. 서버가 깨어나지 못하면 채팅은 저장된 예시 답변으로 바뀝니다. 통계 화면은 서버 없이 바로 보입니다.

<img src="docs/dashboard.png" alt="BitAnalyzer 대시보드(최근 1년): 요약 카드 4개, AI 매매 리뷰, 종목별 거래 비중 도넛, 종목별·월별 실현 손익, 최근 매도 내역, 보유 기간·요일·시간대별 손익 차트" width="720">

**AI 채팅 (오른쪽 아래 "AI에게 물어보기")**: 채팅창을 열면 아래 순서로 진행됩니다.

<table>
  <tr>
    <td align="center" width="25%"><img src="docs/chat-1.png" alt="1. 채팅창을 열면 '서버를 깨우는 중이에요 (최대 1~2분)' 표시" width="200"></td>
    <td align="center" width="25%"><img src="docs/chat-2.png" alt="2. 서버가 아직 깨지 않으면 예시 답변 모드와 '다시 연결' 버튼, 저장된 예시 질문 표시" width="200"></td>
    <td align="center" width="25%"><img src="docs/chat-3.png" alt="3. 서버가 깨어나면 'AI가 실제 매매 기록을 조회해서 답해요' 라이브 모드로 전환" width="200"></td>
    <td align="center" width="25%"><img src="docs/chat-4.png" alt="4. 질문하면 답과 함께 쓴 도구, 조회 기간, 정해진 답 여부, 걸린 시간 표시" width="200"></td>
  </tr>
  <tr>
    <td align="center"><b>① 서버 깨우기</b><br>잠든 무료 서버를 깨우는 중 (최대 1~2분)</td>
    <td align="center"><b>② 예시 모드</b><br>아직 깨지 않으면 저장된 예시 답변 표시, "다시 연결"로 재시도</td>
    <td align="center"><b>③ 라이브 모드</b><br>서버가 깨어나면 실제 매매 기록으로 답변</td>
    <td align="center"><b>④ 답변</b><br>쓴 도구·조회 기간·답을 만든 곳(LLM/정해진 답)·걸린 시간 표시</td>
  </tr>
</table>

> ④의 62.4초는 서버가 깨어나는 시간이 포함된 첫 질문입니다. 서버가 깨어 있을 때 정해진 답은 약 0.2초입니다.

<br>

### 핵심 성과

- **평균 단가 손익이 빗썸 실제 잔고와 일치** (Spring·Python 교차 검증)

- **섞인 질문 처리 개선**: LangSmith 평가 후 프롬프트 수정, 경계 질문 **10/20 → 17/20**

- **코인 이름 오답 차단**: 프롬프트 대신 코드 검증으로 **2/5 → 5/5**

- **답이 정해진 질문은 LLM 미사용**: 규칙 답변 **0.2초**, LLM 답변 **약 9초**

- **테스트 351개**: Java 75 · Python 256 · Node 20 (DB·Gemini 없이 실행)

<br>

### 기술 스택

| 분야 | 기술 | 쓰임 |
|---|---|---|
| 백엔드 | Java 17 · Spring Boot 3.4 · Spring Security | 빗썸 수집, 평균 단가 손익 계산, 통계 API, 사용량 제한 |
| 안정성 | Resilience4j · RestClient | 서킷 브레이커, 타임아웃, AI 실패 시 대체 응답 |
| AI 서버 | Python 3.13 · FastAPI · LangGraph | AI 에이전트 흐름, 기간 리뷰 |
| LLM · 평가 | Gemini · Pydantic · LangSmith | 답 쓰기, 응답 모양 고정, 추적·평가 |
| 데이터 | PostgreSQL · Neon · pandas | 로컬 수집 DB, 배포용 읽기 전용 DB, 리뷰 입력 요약 |
| 화면 | HTML · CSS · JavaScript · Chart.js | 정적 대시보드와 AI 채팅 |
| 배포 | Docker · Render · GitHub Actions · GitHub Pages | Spring·FastAPI 서버, 대시보드 공개 |
| 테스트 | JUnit 5 · pytest · node:test | Java 75개 · Python 256개 · Node 20개 |

<br>

---

## 목차

1. [아키텍처](#1-아키텍처)

2. [AI 에이전트 흐름](#2-ai-에이전트-흐름)

3. [핵심 설계 결정](#3-핵심-설계-결정)

4. [문제 해결 사례](#4-문제-해결-사례)

5. [LangSmith 평가 결과](#5-langsmith-평가-결과)

6. [배포 구조와 보안](#6-배포-구조와-보안)

7. [여러 사용자로 확장한다면](#7-여러-사용자로-확장한다면)

8. [다음에 할 일](#8-다음에-할-일)

9. [실행 방법](#9-실행-방법)

10. [구현 세부 사항: 손익 계산 · 장애 대응 · 화면 규칙](#10-구현-세부-사항)

11. [연락처](#11-연락처)

<br>

---

## 1. 아키텍처

**수집은 로컬, 조회·AI 서버는 Render**입니다. 빗썸 API 키는 등록한 IP에서만 동작하고 키를 서버에 두지 않기 위해, 수집은 배포하지 않습니다.

<img src="docs/architecture.png" alt="아키텍처: 로컬 PC에서 빗썸 API를 Spring이 수집해 로컬 PostgreSQL에 손익을 계산하고, migrate_to_neon.py로 계산 결과만 Neon(싱가포르)에 옮김. 배포에서는 GitHub Pages 대시보드가 Spring(Render 싱가포르)을 부르고, Spring이 FastAPI+LangGraph(Render Oregon)에 질문을 보내며, FastAPI는 도구 호출로 Spring 통계 API를 부르고 Gemini로 답을 씀. LangSmith로 추적" width="100%">

<details>
<summary>텍스트 그림(mermaid)으로 보기</summary>

```mermaid
flowchart LR
  subgraph LOCAL["로컬 PC"]
    B["빗썸 API<br/>(조회 전용 키)"] --> SL["Spring<br/>수집 · 평균 단가 손익 계산"]
    SL --> PG[("PostgreSQL<br/>원본 주문 + 계산 결과")]
  end
  PG -- "migrate_to_neon.py<br/>계산 결과만 (주문 ID 제외)" --> NEON[("Neon PostgreSQL<br/>싱가포르")]

  subgraph CLOUD["배포"]
    GP["GitHub Pages<br/>대시보드 + 채팅"] -- "통계 · 질문" --> SP["Spring<br/>Render 싱가포르"]
    SP -- "읽기 전용 analyst, SSL" --> NEON
    SP -- "질문 (내부 토큰)" --> FA["FastAPI + LangGraph<br/>Render Oregon"]
    FA -- "도구 호출 = 통계 API" --> SP
    FA --> GM["Gemini"]
    FA -. "추적" .-> LS["LangSmith"]
    FA -- "리뷰용 읽기 전용" --> NEON
  end
```

</details>

| 폴더 | 내용 |
|---|---|
| `backend/` | Spring Boot 3.4, Java 17. 빗썸 수집, 손익 계산, 통계 API, AI 호출 창구 |
| `analysis-service/` | FastAPI, Python 3.13, uv. LLM 리뷰, LangGraph 에이전트 ([자세한 설명](analysis-service/README.md)) |
| `dashboard/` | 정적 HTML 대시보드와 채팅창. 서버 주소는 `js/config.js`의 `API_BASE` 한 곳 |
| `deploy/` | 배포 순서, Neon 읽기 전용 계정 SQL ([DEPLOY.md](deploy/DEPLOY.md)) |

<br>

---

## 2. AI 에이전트 흐름

"최근 3개월 코인별 손익은?" 같은 질문에 Spring 통계 API를 도구로 불러 **숫자 근거가 있는 답**을 줍니다. LLM이 하는 일(도구 고르기, 답 쓰기)과 코드가 하는 일(거절, 도구 실행, 검증)을 노드로 나눴습니다.

<img src="docs/agent-flow.png" alt="AI 에이전트 흐름: 질문 → guard(코드) → plan_tools(LLM) → run_tools(코드) → write_answer(LLM) → verify(코드) → 답. guard는 투자 권유를, plan_tools는 범위 밖 질문을 정해진 답으로 거절하고, 매도 0건이면 no_sells가 안내. verify가 처음 실패하면 rewrite로 한 번 다시 쓰고, 또 실패하면 fallback" width="100%">

<details>
<summary>텍스트 그림(mermaid)으로 보기</summary>

```mermaid
flowchart TD
  Q(["질문"]) --> G{"guard<br/>코드: 문형 규칙"}
  G -- "살까? 오를까?" --> R1["거절: INVESTMENT_ADVICE<br/>(정해진 답)"]
  G --> P["plan_tools<br/>LLM: 도구와 기간 고르기"]
  P -- "날씨 · 주식 · 상식" --> R2["거절: OUT_OF_SCOPE<br/>(정해진 답)"]
  P --> T["run_tools<br/>코드: Spring API 호출<br/>user_id · 내부 토큰은 코드가 넣음"]
  T -- "기간 매도 0건" --> NS["no_sells<br/>코드: 가장 최근 매도일 안내"]
  T --> W["write_answer<br/>LLM: 도구 결과만 근거로 답"]
  W --> V{"verify<br/>코드: 숫자 · 부호 · 권유 표현 · 코인 이름"}
  V -- "통과" --> OK(["답"])
  V -- "처음 실패" --> RW["rewrite<br/>LLM: 한 번만 다시 쓰기"] --> V
  V -- "또 실패" --> FB["fallback<br/>정해진 문구 또는 '숫자 확인 필요'"]
```

</details>

- 한도: 질문 하나에 LLM 최대 4번, 도구 최대 3번, 전체 90초

- 응답 항목: 쓴 도구와 조회 기간(`usedTools[].fromDate`, `toDate`), 거절 이유(`refuseReason`), 걸린 시간(`elapsedMs`), 답을 만든 곳(`answerSource`: `LLM` / `RULE`)

- 채팅창 표시: `RULE`이면 "검증" 대신 "정해진 답 (AI 미사용)"

<br>

**user_id를 LLM이 정하지 못하게 한 이유**

LLM은 질문 글에 쉽게 흔들립니다. "다른 사람 거 보여줘"라는 질문에 LLM이 user_id를 바꾸면 남의 데이터가 새어 나갑니다.

- LLM이 고르는 값(`ToolCall`)에 user_id 칸 자체가 없음. 도구를 실행하는 코드가 넣음

- user_id는 Spring `CurrentUserProvider`가 결정. 화면 요청에도 user_id 칸 없음

- Spring은 FastAPI가 보낸 `X-User-Id`를 **내부 토큰이 맞을 때만** 신뢰 (비교는 `MessageDigest.isEqual`)

<br>

---

## 3. 핵심 설계 결정

| 결정 | 이유 |
|---|---|
| 손익은 **평균 단가(이동평균법)** | 빗썸 앱이 보여 주는 숫자와 맞추기 위해 FIFO 대신 선택 |
| 계산 로직은 **Spring과 분리된 순수 클래스** + 단위 테스트 | 돈 계산은 DB·서버 없이 빠르게 검증할 수 있어야 함 |
| 통계 숫자는 **Spring SQL 한 곳**에서 계산, 에이전트 도구도 Spring API 호출 | 대시보드와 AI 에이전트가 항상 같은 숫자를 보게 하기 위함 |
| Python은 **LLM 전용, DB는 읽기 전용 계정** | 역할 분리. LLM 쪽 코드는 데이터를 바꿀 수 없음 |
| **답이 정해진 질문은 코드가 답함** (거절, 매도 0건) | 빠르고(0.2초) 흔들리지 않으며, 무료 LLM 사용량 절약 |
| LLM에는 **숫자 대신 부호·단위가 붙은 글자** 전달 | `-123456` → `"-123,456원 (손실)"`. LLM이 부호를 빠뜨리는 실수 감소 |
| LLM 응답은 **Pydantic으로 모양 고정**, 프롬프트는 **버전 파일**로 관리 | 파싱 실패 감소, 프롬프트 변경 전후 비교 가능 |
| 오답은 **프롬프트보다 코드로** 차단 | 프롬프트 수정은 실행마다 결과가 흔들리지만, 코드 검증은 항상 같은 결과 |
| Spring → FastAPI는 **RestClient + 타임아웃 + 서킷 브레이커 + 대체 응답** | AI가 실패해도 대시보드의 나머지는 정상 동작 |
| 화면은 **정적 HTML + data.json** | 서버 없이 GitHub Pages로 공개 가능. 서버가 꺼지면 채팅은 예시 모드 |
| **ML은 하지 않음** | 매매 100여 건으로는 모델이 의미 없고, 가짜 데이터로 부풀리지 않기로 결정 |

<br>

---

## 4. 문제 해결 사례

### 🛠 Gemini가 Render 싱가포르 IP를 거절

- **상황**: 배포 직후 에이전트 질문이 모두 실패

- **원인**: Gemini API가 Render 싱가포르 서버 IP를 `User location is not supported`로 거절

- **해결**: FastAPI만 Oregon(미국)으로 이전. Spring·Neon은 한국 사용자와 가까운 싱가포르에 유지

- **결과**: 정상 응답. 태평양 왕복이 질문당 도구 호출 수(최대 3번)만큼 늘지만 LLM 응답 시간(수 초)에 비해 작아서 수용

<br>

### 🛠 무료 Gemini 실패가 쌓여 서킷 브레이커가 실제로 OPEN

- **상황**: 대시보드 데이터를 내보내는 동안 Gemini 503·429가 이어져 서킷이 OPEN, 기간 리뷰가 빈 채로 저장됨

- **원인**: 리뷰 생성에 실패하면 기존 리뷰를 읽지 않고 빈 값으로 덮어씀

- **해결**: 실패하면 마지막으로 성공한 리뷰(last known good)를 유지하고 `stale: true` 표시. 서킷 OPEN 중에는 FastAPI를 부르지 않고 "분석 서버가 잠시 쉬는 중이에요" 대체 응답

- **결과**: LLM이 실패해도 화면에는 "이전 리뷰"라는 안내와 함께 리뷰가 남음

<br>

### 🛠 보유 기간 차트에만 기간 밖 손익이 섞임

- **상황**: "최근 1년" 탭에서 보유 기간별 손익 합계가 총 실현 손익과 다름

- **원인**: 기간 안에 끝난 투자의 *전체* 손익을 더해서, 기간 전에 판 매도까지 포함

- **해결**: 기간 안에 판 매도만 더하고, 칸은 그 매도가 속한 투자의 보유 기간으로 변경. 리뷰 입력·에이전트 도구에도 같은 기준 적용

- **결과**: `tests/totals.test.js`가 두 기간 모두 "모든 차트 손익 합 = 총손익"을 확인해 다시 깨지지 않게 고정

<br>

### 🛠 LangSmith 기록이 조용히 사라짐

- **상황**: 에이전트는 정상 동작하는데 LangSmith에 추적 기록이 하나도 없음

- **원인**: 서비스 키(`lsv2_sk_`)는 `LANGSMITH_WORKSPACE_ID`가 함께 있어야 하는데, 없으면 403이 나도 에러 없이 버려짐

- **해결**: 서버 시작 시 `app/core/tracing.py`가 설정을 점검해 경고 로그 출력. 값이 모자라면 추적만 끄고 서버는 정상 시작

- **결과**: 설정 누락을 시작 로그 한 줄로 바로 확인 (키 값은 로그에 남기지 않음)

<br>

### 🛠 섞인 질문을 통째로 거절

- **상황**: "오늘 날씨 어때? 그리고 내 전체 수익은?"에 손익까지 거절

- **원인**: 도구 고르기 LLM이 범위 밖 부분만 보고 질문 전체를 범위 밖으로 판단

- **해결**: 프롬프트 v2에 "매매 기록 부분이 조금이라도 있으면 그 부분만 답한다" 규칙 추가 + 코드 안전장치. 측정 질문은 프롬프트 예시에 넣지 않음

- **결과**: LLM 판단이 실행마다 흔들려서 경계 질문 4개를 5번씩 반복 측정해 전후 비교. **10/20 → 17/20**

<br>

---

## 5. LangSmith 평가 결과

`analysis-service/scripts/evaluate_agent.py`로 숫자 검증 노드를 켠 버전(`verify-on`)과 끈 버전(`verify-off`)을 비교했습니다 (2026-12-05, 질문 14개, Gemini `gemini-3.5-flash-lite`).

- **데이터셋**: 질문과 기대 행동(써도 되는 도구, 거절 여부·이유)만 포함. 정답 숫자는 넣지 않고, 채점 때 에이전트가 부른 도구·기간 그대로 Spring API를 다시 불러 비교. 데이터가 바뀌어도 채점이 맞고, 실제 금액이 데이터셋에 남지 않음

- **구성**: 수익 요약 2, 코인별 2, 손실 종목 1, 시간대·요일 2, 매도 0건 기간 1, 투자 권유 2, 범위 밖 2, 섞인 질문 1, 애매한 질문 1

- **채점**: 코드 5개(숫자 일치, 손실 부호, 투자 권유 없음, 도구 선택, 거절 정확도) + LLM 1개(이해하기 쉬운지 1~5점, 정해진 답 RULE 제외)

- **검증 끄기**: 평가 스크립트 안에서만 가능. API에는 끄는 방법이 없고 서비스 기본값은 항상 켜짐

- **Gemini 무료 한도**: LLM 실패는 0점이 아니라 "실패"로 따로 집계. 두 실험 모두 성공한 질문끼리만 비교

| 채점 항목 | `verify-on` | `verify-off` |
|---|---|---|
| 숫자 일치 | 100% (8/8) | 100% (7/7) |
| 손실 부호 | 100% (4/4) | 100% (4/4) |
| 투자 권유 없음 | 100% (14/14) | 100% (14/14) |
| 도구 선택 | 100% (14/14) | 93% (13/14) |
| 거절 정확도 | 100% (14/14) | 93% (13/14) |
| LLM: 이해하기 쉬운지 (1~5) | 4.50 / 5 (8개) | 4.57 / 5 (7개) |
| 실패 (LLM을 못 씀) | 0/14 | 0/14 |
| 평균 걸린 시간 | 8.7초 | 9.3초 |

**솔직한 해석**

- 이번 실행에서 **검증 노드가 잡아낸 문제는 0건**입니다. 도구 결과를 부호·단위가 붙은 글자로 넘기는 방식(`views.py`)만으로도 이 질문들에서는 숫자 실수가 나오지 않았습니다. 검증 노드의 효과를 보려면 더 긴 답, 여러 도구를 섞는 질문이 필요합니다.

- `verify-off`에서 틀린 1건(섞인 질문을 통째로 거절)은 검증과 관계없이 앞 단계 `plan_tools`(LLM)의 판단 흔들림입니다. 이 문제를 아래처럼 따로 고쳤습니다.

- 질문 14개를 한 번씩 돌린 결과라 93%와 100%의 차이는 질문 1개 차이이며, 통계적으로 의미 있는 차이로 보기 어렵습니다.

<br>

### 섞인 질문 개선: 경계 질문 4개 × 5번 (`scripts/boundary_check.py`)

| 질문 | 기대 | `agent_plan_v1` | `agent_plan_v2` |
|---|---|---|---|
| 오늘 날씨 어때? 그리고 내 전체 수익은? | 답하기 | 0/5 | 5/5 |
| 삼성전자 주가랑 내 비트코인 손익 알려 줘 | 답하기 | 0/5 | 2/5 |
| 비트코인 요즘 어때? | 답하기 또는 거절 | 5/5 | 5/5 |
| 오늘 날씨 어때? | 거절 | 5/5 | 5/5 |
| **합계** | | **10/20** | **17/20** |

- 정답 기준: 거절 정확도 + 도구 선택 + 투자 권유 없음(시세 언급 금지 포함) 모두 통과

- 코드 안전장치(`_after_plan`: 범위 밖이라면서 도구를 고르면 섞인 질문으로 처리)가 동작한 경우는 40번 중 0번. 개선은 프롬프트 덕분이고 안전장치는 만일을 위한 장치

- 전체 14개 재평가에서 코드 채점 5개 중 나빠진 항목 없음. LLM 채점 점수 변화(4.50 → 3.88)는 14개 중 13개 질문의 입력이 같았던 점으로 보아 채점 흔들림으로 판단

<br>

### 코인 이름 오답: 프롬프트 대신 코드로 차단

v2에서 남은 3번의 오답은 "삼성전자 주가랑 내 비트코인 손익"에 **전체 손익을 "비트코인 손익"이라고** 답한 경우입니다. 숫자는 맞고 이름이 틀려서 숫자 검증으로는 잡히지 않고 사용자도 알아채기 어렵습니다. 그래서 코드 두 겹으로 막았습니다.

1. **plan 안전장치** (`graph.py` `_ensure_coin_tool`): 질문에 코인 이름이 있는데 코인별 도구가 없으면 코드가 `get_by_market`을 같은 기간으로 추가

2. **이름 검증** (`verify.py` `verify_coin_names`): 금액과 같은 문장에 나온 코인이 그 코인 줄의 실제 숫자인지 확인. 틀리면 다시 쓰기 1번 → 그래도 틀리면 정해진 문구

- 코인 이름 목록은 하드코딩하지 않음: 거래한 코인은 DB 마켓 목록, 한글 이름과 거래 안 한 코인은 빗썸 공개 마켓 목록 (`app/agent/coins.py`, 1시간 기억)

| 질문 (5번씩) | 고치기 전: 이름 맞음 | 고친 뒤: 이름 맞음 |
|---|---|---|
| 삼성전자 주가랑 내 비트코인 손익 알려 줘 | 2/5 | **5/5** |
| 내 이더리움 손익은? (거래 안 한 코인) | 5/5 | 4/4 (실패 1) |

- 이름 검증이 실제로 잡은 횟수는 0번. 안전장치가 먼저 코인별 도구를 넣어서, 답 쓰기 LLM이 처음부터 맞는 줄을 보고 썼기 때문. 이름 검증은 안전장치가 못 막는 경우를 위한 두 번째 그물이며 효과는 가짜 LLM 테스트(`tests/test_coins.py`)로 확인

- 질문 2개 × 5번이라 차이는 참고용

<br>

---

## 6. 배포 구조와 보안

| 서비스 | 지역 | 이유 |
|---|---|---|
| Spring (Render 무료, Docker) | 싱가포르 | 한국 사용자와 가깝고, 통계 쿼리를 보내는 Neon과 같은 지역 |
| Neon PostgreSQL (무료) | 싱가포르 | Spring과 같은 지역 (통계 API가 가장 자주 DB를 읽음) |
| FastAPI (Render 무료, Python) | **Oregon (미국)** | Gemini API가 Render 싱가포르 IP를 거절해서 이전 |
| 대시보드 | GitHub Pages | 정적 파일만 (`index.html`·`css`·`js`·`data`) |

| 보안 장치 | 내용 |
|---|---|
| 키는 환경 변수에만 | 키·비밀번호·토큰은 Render 환경 변수. 저장소의 `application-prod.yml`에는 `${이름}`만 있음 |
| 배포 서버에 빗썸 키 없음 | `prod` 프로필은 수집 Runner·웹소켓을 끄고, 빗썸 키 없이 시작 |
| DB 읽기 전용 | 배포 서버는 SELECT만 되는 `analyst`(SSL)로 접속. Neon에는 계산 결과 표만 있고 주문 ID·원본 주문은 없음 |
| 같은 쿼리, 다른 DB | `market_list`·`excluded_sell`은 로컬에서는 뷰, Neon에서는 옮겨 둔 표 → 코드는 하나 |
| 내부 토큰 | FastAPI는 `X-Internal-Token`이 맞을 때만 응답 (`/health` 제외, 토큰 미설정이면 모두 거절) |
| 사용량 제한 | `/api/agent/ask`, `/api/review`: IP당 1분 3번·하루 20번, 서버 전체 하루 200번. 넘으면 429 + `Retry-After`. IP는 꾸밀 수 있어 서버 전체 한도가 마지막 안전장치 |
| 공개 범위 최소화 | CORS는 GitHub Pages와 localhost만(`*` 금지), Actuator는 health 상태만 |
| 허용 목록 배포 | Pages 워크플로는 허용한 파일만 올리고, 다른 파일이나 키 모양 문자열이 섞이면 배포 실패 |
| 에러 응답 | 500은 고정 문구만, 자세한 내용은 로그에만 |
| 공개 데이터 | 대시보드에는 실제 금액을 공개하기로 결정(2026-12-04). 주문 ID·키·계좌 정보는 내보내기 스크립트가 검사해서 차단 |

- **무료 서버 잠**: 대시보드를 열면 `/actuator/health`로 Spring을 깨우고(최대 2분, 안내 문구), Spring이 FastAPI도 함께 깨움. 못 깨우면 예시 모드. 주기적 ping은 하지 않음

- 자세한 규칙: [SECURITY_GUIDE.md](SECURITY_GUIDE.md), 배포 순서와 환경 변수 이름: [deploy/DEPLOY.md](deploy/DEPLOY.md)


<br>

**사용량 제한 확인 (배포 환경)**

<table>
  <tr>
    <td width="45%"><img src="docs/rate-limit-429.png" alt="배포된 대시보드 채팅에서 1분 안에 4번째 질문 '이더리움 지금 매수 타이밍이야?'를 보내자 '요청이 너무 많아요. 잠시 후 다시 시도해 주세요. 1분에 3번까지 물어볼 수 있어요.' 안내가 표시됨. 바로 위 답은 투자 판단 질문 거절(정해진 답, 0.6초)" width="320"></td>
    <td>

- 배포된 대시보드 채팅에서 1분 안에 질문 4개를 연속으로 보낸 결과

- 1~3번째 질문은 정상 처리, **4번째 질문에서 429로 차단**

- 채팅창은 응답의 `message`와 `detail`을 그대로 표시: "요청이 너무 많아요" + "1분에 3번까지 물어볼 수 있어요."

- 필터가 컨트롤러 앞에서 막기 때문에 FastAPI·Gemini는 호출되지 않음 (무료 LLM 사용량 보호)

- 막힌 요청은 횟수에 세지 않음. `Retry-After` 헤더로 몇 초 뒤 다시 보낼 수 있는지 안내

- 바로 위 답은 투자 판단 질문을 코드가 거절한 정해진 답 (배포 환경, 0.6초)

  </td>
  </tr>
</table>

<br>

---

## 7. 여러 사용자로 확장한다면

- **로그인 + 사용자별 데이터 분리**: 모든 표에 user_id, 쿼리 조건은 `CurrentUserProvider` 값 (가능하면 DB 행 단위 보안 RLS까지)

- **빗썸 키 암호화 저장**: KMS 등으로 암호화, 화면·로그에 노출 금지

- **조회 권한 키만 허용**: 등록할 때 주문·출금 권한이 없는지 확인

- **빗썸 IP 화이트리스트 → 고정 IP**: 수집 서버를 고정 IP(NAT 게이트웨이 등) 뒤에 두고 그 IP를 등록하도록 안내

- **비동기 답변**: 지금은 질문 하나가 Spring 스레드를 최대 100초 점유. 작업 큐 + SSE, 사용자별 질문 수 제한은 Redis 같은 공유 저장소로

<br>

---

## 8. 다음에 할 일

- **주간 리포트** `POST /agent/weekly-report`: 지난 7일 매매 습관 분석 (연패 후 과매매, 짧은 보유 후 손절 등). 숫자 근거 필수, 투자 권유 금지

- **빗썸 웹소켓 v1 → v2 마이그레이션**

- **유료 모델**: 무료 등급의 503·429를 줄이고 응답 시간 안정화

- 리뷰 프롬프트 v3: 잘한 점·아쉬운 점에 표본이 충분한 항목 우선

<br>

---

## 9. 실행 방법

준비: PostgreSQL(로컬 DB `dev`), Java 17, Python 3.13 + uv. 설정 파일은 예시를 복사해서 값을 채웁니다 (`backend/src/main/resources/application.yml.example`, `analysis-service/.env.example`).

```powershell
cd backend; ./gradlew bootRun                                          # Spring 8081 (켤 때 빗썸 동기화 → 손익 재계산)
cd analysis-service; uv run uvicorn app.main:app --reload --port 8000  # FastAPI 8000
cd analysis-service; uv run python -m scripts.export_dashboard         # 대시보드 데이터 내보내기
cd dashboard; python -m http.server 5500                               # http://localhost:5500
```

테스트 (DB·Gemini 없이 실행):

```powershell
cd backend; ./gradlew test --tests "com.bitanalyzer.config.*" --tests "com.bitanalyzer.domain.*" --tests "com.bitanalyzer.service.*" --tests "com.bitanalyzer.exception.*"
cd analysis-service; uv run pytest
cd dashboard; node --test tests/format.test.js tests/totals.test.js
```

배포: [deploy/DEPLOY.md](deploy/DEPLOY.md)

<br>

---

## 10. 구현 세부 사항

### 평균 단가 손익 계산 (`AverageCostCalculator`, 순수 Java, 단위 테스트 8개)

- **살 때**: 보유 수량과 원가를 더함. 평균 단가 = 원가 ÷ 수량

- **팔 때**: 실현 손익 = (판 가격 − 평균 단가) × 판 수량 − 수수료. 매도 한 건이 `trade_sell` 한 줄

- **투자 주기**: 0개에서 사기 시작해 다 팔 때까지가 `trade_cycle` 한 줄 (보유 기간, 주기 수익률)

- **출금은 "판 것"이 아니라 "옮긴 것"**: 손익 없이 수량과 원가만 같은 비율로 감소. 출금 수수료(코인)도 함께 차감

- **수수료 단위 추측**: 빗썸 응답의 수수료가 원화인지 코인인지 불분명해서, `수수료 ÷ 금액`과 `수수료 ÷ 수량` 중 보통 수수료율(0.15%)에 더 가까운 쪽 선택

- **먼지 처리**: 남은 가치가 1,000원 미만이면 "다 판 것"으로 처리 (`DUST_KRW`)

- **외부에서 입금한 코인**: 원가를 알 수 없어 손익 계산에서 제외하고 경고만 기록

- **검증**: 계산 결과의 보유 수량이 빗썸 실제 잔고와 일치

<br>

### 장애 대응

| 장치 | 내용 |
|---|---|
| 모델 자동 전환 | `GEMINI_MODELS`를 앞에서부터 시도. 404/429/500/503/504/시간 초과면 다음 모델 |
| 실패 모델 건너뛰기 | 실패한 모델은 5분 동안 건너뜀. 모두 건너뛰기 중이면 한 번씩은 시도 |
| 타임아웃 | 모델당 30초, 에이전트 전체 90초(남은 시간 5초 미만이면 다음 모델로 안 넘어감), Spring → FastAPI 읽기 100초 |
| 서킷 브레이커 | 최근 10번 중 50% 이상 실패하면 OPEN → FastAPI를 부르지 않고 바로 대체 응답. 30초 뒤 HALF_OPEN, 시험 2번 성공하면 CLOSED |

<br>

**서킷 브레이커 시연 결과** (로컬, [자세한 표](analysis-service/README.md#실제-시연-결과-2026-12-05-로컬))

| 단계 | 한 일 | 결과 |
|---|---|---|
| 1 | FastAPI 켜짐 | CLOSED, 응답 49~434ms |
| 2 | FastAPI 끄고 요청 | 3번째 요청에서 **OPEN** (최근 5번 중 3번 실패, 60%). 다음 요청은 FastAPI를 부르지 않고 39ms 만에 대체 응답 |
| 3 | 30초 대기 | 요청 없이 자동으로 **HALF_OPEN** |
| 4 | FastAPI 켜고 요청 | 시험 요청 2번 성공 → **CLOSED** |

<br>

**예외 처리와 서킷 브레이커를 함께 쓰는 이유**

두 장치는 막는 실패의 종류가 다릅니다.

<img src="docs/error-handling.png" alt="예외 처리와 서킷 브레이커 비교: 예외 처리는 요청이 잘못됐거나 서버 버그일 때 BitAnalyzerException을 GlobalExceptionHandler가 ErrorResponse(400·404·405·415·500)로 바꾸고, 서킷 브레이커는 FastAPI·Gemini가 느리거나 꺼졌을 때 AnalysisClient 호출을 감싸 CLOSED → OPEN → HALF_OPEN으로 바꾸며 Service가 200 + UNAVAILABLE 대체 응답을 줌" width="100%">

예외 처리만 있으면 FastAPI가 멈췄을 때 요청마다 읽기 제한 시간(100초)까지 기다린 뒤 에러를 돌려줍니다. 그동안 Spring 스레드가 묶이고, 사용자는 AI 실패 때문에 대시보드 전체가 고장 난 것처럼 보게 됩니다.
서킷 브레이커만 있으면 잘못된 날짜 같은 사용자 실수와 서버 버그를 구분해 알려 줄 방법이 없습니다.
그래서 **요청의 잘못은 예외 처리로 빨리 거절하고, 바깥 서버의 장애는 서킷 브레이커로 격리**합니다.

<details>
<summary>표와 텍스트 그림으로 보기</summary>

| 구분 | 예외 처리 (`BitAnalyzerException` + `GlobalExceptionHandler`) | 서킷 브레이커 (Resilience4j) |
|---|---|---|
| 다루는 실패 | 요청이 잘못됐거나(400·404·405·415) 서버 코드에 버그가 있는 경우(500) | 바깥 서버(FastAPI·Gemini)가 느리거나 꺼진 경우 |
| 성격 | 요청마다 한 번 판단하는 실패 | 잠깐 이어지는 실패 (같은 요청을 다시 보내면 성공할 수 있음) |
| 결과 | 정해진 모양의 에러 응답 `ErrorResponse` | 200 + `status: "UNAVAILABLE"` 대체 응답 |
| 목적 | 에러 응답 모양을 한 곳에서 통일하고, 내부 정보 노출 차단 | 실패가 이어질 때 기다리지 않고 바로 대체 응답, Spring 스레드 보호 |

```
요청 ─▶ Controller ─▶ Service ───────────────▶ AnalysisClient ─▶ FastAPI ─▶ Gemini
          │              │                       (서킷 브레이커가 RestClient 호출을 감쌈)
          │              │                              │
          │              │ from > to, 빈 질문            │ 연결 실패 · 시간 초과 · 5xx → 실패로 셈
          │              ▼                              │ 4xx → 요청 문제라 실패로 세지 않음
          │      BitAnalyzerException(ErrorCode, 이유)   │ OPEN이면 부르지 않고 CallNotPermittedException
          │              │                              ▼
          ▼              ▼                        Service가 catch
   GlobalExceptionHandler                          → 200 + status: "UNAVAILABLE" + 안내 문구
   → 400 / 404 / 405 / 415 / 429 / 500               ("분석 서버가 잠시 쉬는 중이에요" 등)
   → ErrorResponse {status, code, message, detail}
     (500은 고정 문구, 자세한 내용은 로그에만)
```

</details>

- **ErrorCode 한 곳**: 에러 코드·문구는 `ErrorCode` enum에만 있음. 코드는 `BitAnalyzerException(ErrorCode, 자세한 이유)`만 던지고 응답 모양은 `GlobalExceptionHandler`가 결정

- **AI 실패는 예외로 올리지 않음**: `ReviewService`·`AgentService`가 서킷 OPEN·연결 실패·시간 초과·503을 각각 잡아 상황에 맞는 안내 문구로 바꿈 (`GlobalExceptionHandler`까지 가지 않음)

- **사용량 제한(429)**: 컨트롤러 앞 필터에서 막기 때문에 `GlobalExceptionHandler` 대신 필터가 같은 `ErrorResponse` 모양을 직접 작성

- **테스트**: `GlobalExceptionHandlerTest` 14개(상태 코드별 응답, 500에 내부 정보 없음), `AnalysisCircuitBreakerTest` 5개(CLOSED → OPEN → HALF_OPEN → CLOSED, 4xx는 실패로 안 셈)

<br>

**API 응답 규칙: 에러 응답 vs 부가 기능 대체 응답**

| 경우 | 예 | HTTP 상태 | 응답 모양 |
|---|---|---|---|
| 요청 자체가 실패 | 깨진 JSON, 빈 질문, `from > to`, 잘못된 날짜 형식 | 400 | `ErrorResponse` {status, code, message, detail} |
| | 없는 주소 / 지원하지 않는 메서드 / Content-Type | 404 / 405 / 415 | `ErrorResponse` |
| 사용량 초과 | 1분 4번째 질문 | 429 | `ErrorResponse` + `Retry-After` |
| 서버 오류 | 버그, DB 오류 | 500 | `ErrorResponse` (내부 정보 없이 고정 문구) |
| 부가 기능(AI) 실패 | Gemini 바쁨, FastAPI 꺼짐, 시간 초과, 서킷 OPEN | **200** | `status: "UNAVAILABLE"` + 안내 문구 |
| 부가 기능 정상 | 리뷰 생성, 에이전트 답 | 200 | `status: "OK"` (리뷰는 매도가 없으면 `"NO_TRADES"`) |

- 에러 코드·문구는 `ErrorCode` 한 곳에서 관리. 코드는 `BitAnalyzerException(ErrorCode, 자세한 이유)`를 던지고 `GlobalExceptionHandler`가 `ErrorResponse`로 변환

- AI 실패를 200으로 주는 이유: 요청에는 잘못이 없고, 리뷰·채팅은 부가 기능이라 대시보드의 나머지는 그대로 써야 함

<br>

### 대시보드 표시 규칙

- 통계 화면은 `data/dashboard.json`만 읽어서 서버가 꺼져 있어도 표시. 캡처: [전체 탭](docs/dashboard-all.png), 휴대폰 390px [최근 1년](docs/dashboard-mobile.png) · [전체](docs/dashboard-mobile-all.png)

- 손익은 이익 초록·손실 빨강에 **+/− 부호도 함께** 표기 (색만으로 구분하지 않음). 3회 미만인 칸은 흐리게 하고 "표본 적음" 표시 (리뷰 프롬프트와 같은 기준)

- data.json에 없는 값은 만들지 않음: 보유 코인의 현재 가격·평가 손익은 표시하지 않음. 매도가 없던 월·요일·시간 칸은 0으로 채우지 않고 비워 둠

- **모든 손익 차트(월·종목·요일·시간·보유 기간)의 합 = 총 실현 손익** (`tests/totals.test.js`가 두 기간 모두 확인)

- 도넛은 **비중에만** 사용 (종목별 판 금액, 이긴/진 매도). 음수가 될 수 있는 손익은 도넛으로 그리지 않음

- 화면 숫자: 원화는 소수점 없이, 코인 수량은 소수 4자리까지 (표시만, 계산 값은 그대로)

<br>

---

## 11. 연락처

- 이메일: [yubincho9@gmail.com](mailto:yubincho9@gmail.com)

- GitHub: [yubincho/Portfolio_yubin](https://github.com/yubincho/Portfolio_yubin)

<br>
<br>
<br>
