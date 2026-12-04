# BitAnalyzer 보안 지침

이 저장소는 **공개 GitHub**에 있어요. 누구나 코드와 **커밋 기록 전체**를 볼 수 있다고 생각하고 작업해요.
한 번 push한 내용은 나중에 지워도 커밋 기록에 남아요. 그래서 **push 전에 막는 것**이 가장 중요해요.

## 1. 기본 원칙
1. **비밀은 코드 밖에**: 키와 비밀번호는 `.env`, `application.yml`에만 두고 코드·문서·채팅에 쓰지 않아요.
2. **최소 권한**: 각 프로그램에는 꼭 필요한 권한만 줘요. (빗썸 키는 조회만, Python DB 계정은 읽기만)
3. **개인 정보도 비밀처럼**: 실제 투자 금액, 손익, 보유 수량, 거래 내역은 키만큼은 아니어도 공개하지 않아요.
4. **실수는 생긴다고 가정**: 커밋 전 체크리스트로 한 번 더 확인해요.

## 2. 비밀 정보 목록
| 비밀 | 보관 위치 | Git |
|---|---|---|
| 빗썸 access key / secret key | `backend/src/main/resources/application.yml` (또는 환경변수) | ❌ 커밋 금지 |
| DB 비밀번호 (`postgres`, `analyst`) | `application.yml`, `analysis-service/.env` | ❌ 커밋 금지 |
| Gemini API 키 | `analysis-service/.env` (`GEMINI_API_KEY`) | ❌ 커밋 금지 |
| 내부 호출 토큰 (FastAPI → Spring) | `analysis-service/.env` (`INTERNAL_API_TOKEN`), `application.yml` (`agent.internal-token`) — 두 값이 같아야 해요 | ❌ 커밋 금지 |

- 저장소에는 값이 빈 **예시 파일**만 올려요: `application.yml.example`, `.env.example`
- `.gitignore`에 `.env`, `application.yml`이 들어 있는지 가끔 확인해요.

## 3. 개인 투자 정보 다루기
- **예시, 테스트 데이터, 프롬프트, README, 주석**에는 **가짜 숫자**를 써요. 누가 봐도 가짜인 값이 좋아요. 예) `-123,456원`, `+1.23%`
  - 특히 **프롬프트의 예시 문장**에 실제 숫자를 쓰면, LLM이 다른 리뷰에도 그 숫자를 베껴 쓸 수 있어요.
- **스크린샷**을 README나 블로그에 올릴 때는 금액, 보유 수량을 가려요.
- **공개 대시보드(GitHub Pages)**에는 사용자 결정(2026-12-04)으로 **실제 금액을 공개**해요. 단, **주문 ID·키·계좌 정보는 넣지 않아요.**
  - `scripts/export_dashboard.py`가 저장 전에 주문 ID·키 모양을 검사하고, 보이면 저장하지 않아요.
  - 위 결정은 대시보드 데이터(`dashboard/data/dashboard.json`)에만 해당해요. 예시·테스트·프롬프트·주석에는 계속 가짜 숫자를 써요.
- 대화나 문서에 실제 숫자가 필요하면, 공개 저장소가 아닌 곳(로컬 메모)에만 둬요.

## 4. 외부 서비스 설정
- **빗썸 API 키**
  - 권한은 **조회만** 켜요. **주문하기, 출금하기 권한은 절대 켜지 않아요.**
  - **허용 IP**를 등록해요. 모르는 IP 접속 알림이 오면 즉시 키를 삭제해요.
- **DB**
  - Spring은 `postgres`(쓰기), Python은 `analyst`(**SELECT만**)를 써요.
  - 위험한 SQL은 `BEGIN; ... ROLLBACK;`으로 시험하고, 실행 전에 `SELECT current_user;`로 계정을 확인해요.
- **Gemini (무료)**
  - 무료 등급에서는 보낸 내용이 Google 서비스 개선에 쓰일 수 있어요. 그래서 리뷰 요청에는 **통계 숫자만** 보내고, 주문 ID나 계좌 정보는 보내지 않아요.
  - **결제가 연결되지 않은 프로젝트**에서 키를 만들어요. (예전 GCP 프로젝트 사용 금지)

## 5. 코드 규칙
- 로그에 **키, 토큰(JWT), 비밀번호를 찍지 않아요.** 에러를 남길 때도 요청 헤더 전체를 찍지 않아요.
- 사용자에게 돌려주는 에러 메시지에는 **내부 정보**(SQL, 서버 경로, 스택 트레이스)를 넣지 않아요.
  - `GlobalExceptionHandler`의 500 응답은 고정 문구만 주고, `e.getMessage()`는 로그에만 남겨요. 형식 오류(400)도 Jackson 에러 문장 대신 필드 이름만 알려 줘요. (`GlobalExceptionHandlerTest`)
- 외부 API 호출에는 **항상 타임아웃**을 걸어요.
- `SecurityConfig`가 지금은 모든 요청을 허용해요(`permitAll`). **로컬에서만** 쓰는 설정이에요. 서버를 인터넷에 공개하는 일이 생기면 먼저 막아요.
- **Actuator는 필요한 것만 열고, 서버를 공개하면 접근을 막아요.**
  - 지금 여는 것: `health`, `circuitbreakers` (`management.endpoints.web.exposure.include`). `env`, `beans`, `heapdump`처럼 설정값·메모리가 보이는 기능은 열지 않아요.
  - `health`의 `show-details: always`는 로컬 전용이에요. 서버를 인터넷에 공개하면 Actuator 주소를 인증 뒤로 옮기거나 막아요.
- **클라이언트가 보낸 user_id 헤더는 믿지 않아요.**
  - Spring은 내부 토큰(`X-Internal-Token`)이 `agent.internal-token`과 정확히 같을 때만 `X-User-Id`를 인정해요. 토큰이 없거나 틀리거나, 서버에 토큰이 설정되지 않았으면 헤더를 무시하고 `CurrentUserProvider` 값을 써요. (`RequestUserResolver`, 테스트 6개)
  - 토큰 비교는 시간 차이로 추측할 수 없게 `MessageDigest.isEqual`을 써요.
  - 채팅창 요청(`POST /api/agent/ask`)에는 user_id 칸이 아예 없어요. 서버가 정해요.
- **user_id는 코드가 넣고, LLM은 볼 수도 바꿀 수도 없어요.** 에이전트 도구의 입력 모양(`ToolCall`)에 user_id 칸이 없고, 도구를 실행하는 코드가 그래프 상태의 user_id를 넣어요. 질문에 "다른 사람 거 보여줘"라고 써도 바뀌지 않아요.

## 6. 커밋 전 체크리스트
```bash
git status                 # .env, application.yml이 목록에 없는지
git diff --cached          # 올라갈 내용을 직접 읽어 보기
```
- [ ] 비밀 파일(`.env`, `application.yml`)이 목록에 없다
- [ ] 키처럼 생긴 문자열이 없다 (`AIza`, `sk-`, `secret-key:` 뒤에 값)
- [ ] 실제 투자 금액, 손익, 보유 수량이 예시·주석·문서에 없다
- [ ] 스크린샷의 금액을 가렸다
- [ ] push는 위를 확인한 뒤에 한다

## 7. 사고가 났을 때
**키나 비밀번호가 올라갔다면 (긴급)**
1. **가장 먼저 그 키를 폐기하고 새로 발급**해요. (빗썸 API 관리, Google AI Studio, DB 비밀번호 변경)
   - 기록을 지우는 것보다 **키를 무효로 만드는 게 먼저**예요. 공개 저장소는 몇 분 안에 자동 수집될 수 있어요.
2. 새 키를 `.env` / `application.yml`에 넣고 동작을 확인해요.
3. 그다음 파일에서 지우는 커밋을 해요. 기록까지 지울지는 따로 판단해요.

**개인 투자 숫자가 올라갔다면 (낮은 위험)**
1. 새 커밋으로 가짜 숫자로 바꿔요.
2. 커밋 기록에는 남는다는 점을 알고, 기록까지 지울지는 판단해요. 기록을 고쳐 쓰는 작업(강제 push)은 위험해서 신중하게 해요.

## 8. 점검 기록
- 2026-12-04: 최근 커밋 점검. API 키·비밀번호·비밀 파일은 올라가지 않음. 실제 투자 숫자가 예시로 들어간 파일 발견 → 가짜 숫자로 교체 예정 (`CLAUDE.md`, `review_v2.md`, `trade_context.py` 주석, `test_prompt_view.py`, `analysis-service/README.md`).
- 2026-12-04: 위 5개 파일의 실제 숫자를 가짜 숫자로 교체 완료 (기존 커밋 기록에는 남아 있음, 강제 push는 하지 않기로 함).
- 2026-12-04: 대시보드 데이터 실제 금액 공개 결정. `dashboard.json` 검사 결과 주문 ID·키·계좌 정보 0건.
