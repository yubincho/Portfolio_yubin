
 <img src="docs/logo.jpg" alt="BitAnalyzer" width="160" height="200">

# BitAnalyzer — 개인 암호화폐 거래 분석 시스템

빗썸 API로 개인 거래 데이터를 수집하고, 거래 내역을 정제·저장하는
데이터 파이프라인을 구축한 개인 프로젝트입니다.
Java Spring 백엔드와 Python 분석 서비스를 분리한
세미 마이크로서비스 구조로 설계했습니다.

<br>

## 프로젝트 목표
개인 거래 데이터를 수집·정제·저장하는 파이프라인을 만들고,
운영 DB(PostgreSQL)에 적재한 데이터를 분석용 웨어하우스(BigQuery)로
이관하는 흐름까지 구성하는 것을 목표로 합니다.

<br>

## 기술 스택
| 영역 | 기술 |
|------|------|
| Backend | Java, Spring Boot, Gradle |
| Database | PostgreSQL (운영/트랜잭션 데이터) |
| Data Warehouse | Google BigQuery (분석용, 이관 예정) |
| Analysis | Python |
| Data Source | 빗썸 API, 개인 거래 내역 파일 |

<br>

## 아키텍처
- `backend/` — Spring Boot 기반 API 서버 (데이터 수집·저장)
- `ml-service/` — Python 기반 데이터 정제 및 분석 서비스
- PostgreSQL — 수집·정제한 거래 데이터를 적재하는 운영 DB

<br>

## API 응답 규칙: 에러 응답 vs 부가 기능 대체 응답

| 경우 | 예 | HTTP 상태 | 응답 모양 |
|---|---|---|---|
| **요청 자체가 실패** (고객 요청이 잘못됨) | 깨진 JSON, 빈 질문, `from > to`, 잘못된 날짜 형식 | 400 | `ErrorResponse` {status, code, message, detail} |
| | 없는 주소 / 지원하지 않는 메서드 / 지원하지 않는 Content-Type | 404 / 405 / 415 | `ErrorResponse` |
| **서버 오류** (예상 못 한 에러) | 버그, DB 오류 | 500 | `ErrorResponse` (내부 정보 없이 고정 문구, 자세한 건 로그에만) |
| **부가 기능(AI) 실패** (요청은 정상) | Gemini 바쁨(503), FastAPI 꺼짐, 시간 초과, 서킷 OPEN | **200** | `status: "UNAVAILABLE"` + `message` (안내 문구) |
| 부가 기능 정상 | 리뷰 생성, 에이전트 답 | 200 | `status: "OK"` (리뷰는 매도가 없으면 `"NO_TRADES"`) |

- 에러 응답의 `code`·`message`는 `ErrorCode` 한 곳에서 관리해요. 우리 코드는 `BitAnalyzerException(ErrorCode, 자세한 이유)`를 던지고, `GlobalExceptionHandler`가 `ErrorResponse`로 바꿔요.
- AI 실패를 200으로 주는 이유: 고객 요청은 잘못이 없고, 리뷰·채팅은 "있으면 좋은" 기능이라 대시보드의 나머지는 그대로 써야 해요. 화면은 `status`를 보고 안내 문구를 보여줘요.

<br>

## 현재까지 구현
- 빗썸 API 연동으로 개인 거래·자산 데이터 수집
- 거래 데이터 저장용 테이블 설계
- 거래 내역 파일 정제·표준화

<br>

## 진행 예정
- PostgreSQL → BigQuery 데이터 이관(마이그레이션) 배치 구성
- BigQuery 기반 거래 패턴 분석
- (검토 중) 분석 지표 대시보드

