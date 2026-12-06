<br>


# 조유빈(Yubin Cho) | Data Engineer Portfolio 🤗
웹 개발 경력을 바탕으로 데이터 엔지니어링으로 전환 중입니다.

GCP 환경에서 Airflow로 오케스트레이션한 ELT 데이터 파이프라인을
설계·구현합니다.

**핵심 기술 스택**
GCP (GCS, BigQuery) · Apache Airflow · dbt · Python · SQL · Streamlit

---
<br>

## Portfolio 1 — 서울시 상권 분석 데이터 파이프라인

GCS → Airflow → BigQuery → dbt → Data Mart 로 이어지는
엔드투엔드 ELT 파이프라인을 구축했습니다.

- **수집/적재**: 원천 데이터를 GCS에 적재하고, Airflow DAG로 BigQuery까지 자동 적재
- **오케스트레이션**: Airflow DAG 2종으로 수집·적재 파이프라인 스케줄링/운영
- **변환(ELT)**: dbt로 Raw → Staging → Mart 3계층 데이터 모델링
- **데이터 마트**: mart_sales_dong_quarter 등 분석용 마트 테이블 설계
- **시각화**: Streamlit 대시보드 https://seoul-commercial-insight.streamlit.app/

➡️ 자세한 내용은 [`portfolio1/`](https://github.com/yubincho/Portfolio_yubin/tree/main/portfolio1) 폴더에서 확인할 수 있습니다.

<br><br>

## Portfolio 2 — BitAnalyzer: 빗썸 매매 기록 분석 AI 에이전트

제 빗썸 매매 기록을 분석하는 개인용 AI 에이전트 도구입니다. 투자 권유는 하지 않고, 숫자는 코드로 검증합니다.

- **데모**: https://yubincho.github.io/Portfolio_yubin/ (무료 서버라 첫 AI 답변은 1분쯤 걸릴 수 있습니다)
- **손익 계산**: 빗썸 주문·출금 수집 → 평균 단가(이동평균법) 손익 계산, 보유 수량이 빗썸 실제 잔고와 일치
- **AI 에이전트**: LangGraph로 질문 검사 → 도구(Spring 통계 API) 호출 → 답 쓰기 → 코드 검증 흐름 구성
- **평가**: LangSmith 평가와 반복 측정으로 섞인 질문 처리 10/20 → 17/20, 코인 이름 오답 2/5 → 5/5
- **배포**: Spring(Render 싱가포르) + FastAPI(Render Oregon) + Neon PostgreSQL + GitHub Pages
- **기술 스택**: Java 17 · Spring Boot · Python · FastAPI · LangGraph · Gemini · LangSmith · PostgreSQL · Docker

➡️ 자세한 내용은 [`portfolio2/`](https://github.com/yubincho/Portfolio_yubin/tree/main/portfolio2) 폴더에서 확인할 수 있습니다.

<br><br>
