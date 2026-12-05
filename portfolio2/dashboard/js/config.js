/*
 * 대시보드 설정 (서버 주소는 여기 한 곳에만 둬요)
 *
 * 배포할 때는 API_BASE 한 줄만 Render의 Spring 주소로 바꾸면 돼요.
 * 예) API_BASE: "https://bitanalyzer-api.onrender.com"
 */
window.BITANALYZER_CONFIG = Object.freeze({
  API_BASE: "http://localhost:8081",

  // 서버가 켜져 있는지 확인할 때 기다리는 시간. 넘으면 예시 모드로 보여 줘요
  HEALTH_TIMEOUT_MS: 3000,
  // 이 시간이 지나면 "오래 걸리고 있어요" 안내를 보여 줘요 (에이전트 전체 제한 시간과 같음)
  ASK_NOTICE_MS: 90000,
  // 이 시간이 지나면 기다리기를 그만둬요 (Spring의 FastAPI 읽기 제한 100초 + 여유)
  ASK_ABORT_MS: 120000,

  EXAMPLES_URL: "data/agent_examples.json",
  // 통계 화면 데이터 (서버를 부르지 않고 이 파일만 읽어요)
  DASHBOARD_URL: "data/dashboard.json",
});
