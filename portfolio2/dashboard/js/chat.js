/*
 * AI 에이전트 채팅창
 *
 * - 라이브 모드: 서버(API_BASE)에 연결되면 POST /api/agent/ask 로 질문해요.
 * - 예시 모드: 서버에 연결이 안 되면 data/agent_examples.json 의 저장된 질문과 답을 보여 줘요.
 *
 * 보안
 * - 요청에는 question만 보내요. user_id는 서버가 정해요.
 * - 서버 답은 textContent로만 넣어요 (innerHTML 금지 → 답에 HTML이 섞여 와도 실행되지 않음).
 *
 * 화면에 보여 주는 값은 에이전트 응답에 있는 값(usedTools, verified, refused, refuseReason,
 * answerSource, verifyProblems, elapsedMs)만 써요.
 */
(function () {
  "use strict";

  const CONFIG = window.BITANALYZER_CONFIG;

  const MSG = {
    connecting: "서버에 연결하는 중이에요…",
    waking: "서버를 깨우는 중이에요 (최대 1~2분)",
    live: "AI가 실제 매매 기록을 조회해서 답해요.",
    example: "예시 답변이에요 (서버가 꺼져 있어요)",
    thinking: "분석 중이에요…",
    slow: "90초가 넘었어요. 서버가 바빠서 오래 걸리고 있어요. 조금만 더 기다려 주세요.",
    timeout: "답을 기다리다 시간이 넘었어요. 잠시 후 다시 시도해 주세요.",
    unavailable: "지금은 AI가 답할 수 없어요",
    rateLimited: "요청이 너무 많아요. 잠시 후 다시 시도해 주세요.",
    unknownError: "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.",
    lostConnection: "서버에 연결할 수 없어서 예시 모드로 바꿨어요.",
    noExamples: "예시 답변을 불러오지 못했어요.",
  };

  // 도구 이름 → 화면 이름 (응답의 tool 값을 읽기 쉽게 바꾸기만 해요)
  const TOOL_LABELS = {
    get_summary: "기간 요약",
    get_by_market: "코인별 통계",
    get_positions: "보유 현황",
    get_dashboard: "전체 통계",
  };

  // 거절 이유 → 화면 문구
  const REFUSE_LABELS = {
    INVESTMENT_ADVICE: "투자 판단 질문이라 답하지 않았어요",
    OUT_OF_SCOPE: "매매 기록과 관계없는 질문이라 답하지 않았어요",
  };

  // answerSource가 RULE(코드가 정해진 문구로 만든 답)일 때 "검증" 대신 보여 줄 문구
  const RULE_ANSWER_LABEL = "정해진 답 (AI 미사용)";

  const el = {
    status: document.getElementById("chat-status"),
    statusDot: document.getElementById("chat-status-dot"),
    retry: document.getElementById("chat-retry"),
    log: document.getElementById("chat-log"),
    form: document.getElementById("chat-form"),
    input: document.getElementById("chat-input"),
    send: document.getElementById("chat-send"),
    examples: document.getElementById("chat-examples"),
  };

  let mode = "connecting";   // connecting | live | example
  let busy = false;
  let examples = null;

  // ---------- 모드 ----------

  async function connect() {
    setMode("connecting");
    const ok = (await isServerUp(CONFIG.HEALTH_TIMEOUT_MS)) || (await wakeServer());
    if (ok) {
      setMode("live");
    } else {
      await enterExampleMode();
    }
  }

  // 잠든 배포 서버를 깨워요: 정해진 시간(WAKE_TOTAL_MS) 안에서만 다시 물어봐요.
  // 깨면 Spring이 잠든 FastAPI도 같이 깨워요 (AnalysisWakeUp). 로컬 주소는 꺼진 것이라 기다리지 않아요.
  async function wakeServer() {
    if (isLocalApi()) return false;
    setMode("waking");
    const deadline = Date.now() + CONFIG.WAKE_TOTAL_MS;
    while (Date.now() < deadline) {
      const left = deadline - Date.now();
      if (await isServerUp(Math.min(CONFIG.WAKE_ATTEMPT_TIMEOUT_MS, left))) return true;
      const pause = Math.min(CONFIG.WAKE_RETRY_DELAY_MS, deadline - Date.now());
      if (pause > 0) await sleep(pause);
    }
    return false;
  }

  function isLocalApi() {
    try {
      const host = new URL(CONFIG.API_BASE).hostname;
      return host === "localhost" || host === "127.0.0.1";
    } catch (e) {
      return false;
    }
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function isServerUp(timeoutMs) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${CONFIG.API_BASE}/actuator/health`, { signal: controller.signal });
      return res.ok;
    } catch (e) {
      return false;
    } finally {
      clearTimeout(timer);
    }
  }

  async function enterExampleMode() {
    setMode("example");
    if (!examples) {
      examples = await loadExamples();
    }
    renderExampleChips();
  }

  async function loadExamples() {
    try {
      const res = await fetch(CONFIG.EXAMPLES_URL, { cache: "no-cache" });
      if (!res.ok) throw new Error(String(res.status));
      return (await res.json()).examples || [];
    } catch (e) {
      addSystem(MSG.noExamples);
      return [];
    }
  }

  function setMode(next) {
    mode = next;
    const text = { connecting: MSG.connecting, waking: MSG.waking, live: MSG.live, example: MSG.example }[next];
    el.status.textContent = text;
    el.statusDot.dataset.mode = next === "waking" ? "connecting" : next;
    el.retry.hidden = next !== "example";

    const canType = next === "live";
    el.input.disabled = !canType || busy;
    el.send.disabled = !canType || busy;
    el.input.placeholder = canType
      ? "예) 최근 3개월 코인별 손익은?"
      : next === "example" ? "서버가 꺼져 있어서 아래 예시 질문만 볼 수 있어요" : "";
    el.examples.hidden = next !== "example";
  }

  // ---------- 라이브 질문 ----------

  async function askLive(question) {
    setBusy(true);
    addUser(question);
    const pending = addPending();

    const controller = new AbortController();
    const slowTimer = setTimeout(() => pending.setText(MSG.slow), CONFIG.ASK_NOTICE_MS);
    const abortTimer = setTimeout(() => controller.abort(), CONFIG.ASK_ABORT_MS);

    try {
      const res = await fetch(`${CONFIG.API_BASE}/api/agent/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),   // user_id는 보내지 않아요
        signal: controller.signal,
      });
      pending.remove();
      await showResponse(res);
    } catch (e) {
      pending.remove();
      if (e.name === "AbortError") {
        addSystem(MSG.timeout, "warn");
      } else {
        // 질문 도중에 서버가 꺼진 경우
        addSystem(MSG.lostConnection, "warn");
        await enterExampleMode();
      }
    } finally {
      clearTimeout(slowTimer);
      clearTimeout(abortTimer);
      setBusy(false);
    }
  }

  async function showResponse(res) {
    const body = await readJson(res);
    if (res.status === 429) {
      // 사용량 제한: detail에 어느 한도인지(1분 3번, 하루 20번, 서버 전체) 적혀 와요
      addSystem((body && body.message) || MSG.rateLimited, "warn", body && body.detail);
      return;
    }
    if (!res.ok) {
      // 4xx/5xx는 ErrorResponse {status, code, message, detail}
      addSystem((body && body.message) || MSG.unknownError, "error", body && body.detail);
      return;
    }
    if (!body || body.status !== "OK") {
      // AI 실패는 200 + status=UNAVAILABLE
      addSystem(MSG.unavailable, "warn", body && body.message);
      return;
    }
    addAnswer(body);
  }

  async function readJson(res) {
    try {
      return await res.json();
    } catch (e) {
      return null;
    }
  }

  function setBusy(value) {
    busy = value;
    setMode(mode);   // 입력칸·버튼 막기/풀기
    el.send.textContent = value ? "분석 중…" : "보내기";
  }

  // ---------- 예시 모드 ----------

  function renderExampleChips() {
    el.examples.replaceChildren();
    for (const ex of examples || []) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip";
      chip.textContent = ex.question;
      chip.title = ex.kind;
      chip.addEventListener("click", () => {
        addUser(ex.question);
        addAnswer(ex.response, true);
      });
      el.examples.appendChild(chip);
    }
  }

  // ---------- 말풍선 ----------

  function addUser(text) {
    const row = bubbleRow("user");
    row.bubble.textContent = text;
    scrollDown();
  }

  function addPending() {
    const row = bubbleRow("bot");
    row.bubble.classList.add("pending");
    const text = document.createElement("span");
    text.textContent = MSG.thinking;
    row.bubble.append(spinner(), text);
    scrollDown();
    return {
      setText: (t) => { text.textContent = t; },
      remove: () => row.wrap.remove(),
    };
  }

  function addAnswer(response, isExample = false) {
    const row = bubbleRow("bot");
    if (isExample) {
      const tag = document.createElement("div");
      tag.className = "tag tag-example";
      tag.textContent = MSG.example;
      row.bubble.appendChild(tag);
    }
    const answer = document.createElement("p");
    answer.className = "answer";
    answer.textContent = response.answer || "";
    row.bubble.appendChild(answer);
    row.bubble.appendChild(meta(response));
    scrollDown();
  }

  /** 답 아래 작은 정보: 쓴 도구(조회 기간), 검증 결과. 응답에 있는 값만 써요 */
  function meta(response) {
    const box = document.createElement("div");
    box.className = "meta";

    const tools = response.usedTools || [];
    const toolText = tools.length
      ? tools.map((t) => `${TOOL_LABELS[t.tool] || t.tool} (${period(t)})`).join(", ")
      : "없음";
    box.appendChild(metaItem("도구", toolText));

    if (response.answerSource === "RULE") {
      // 코드가 만든 답(거절, 매도 0건 등)은 AI가 쓴 답이 아니라서 숫자 검증 대상이 아니에요
      box.appendChild(metaItem("", RULE_ANSWER_LABEL, "ok"));
    } else if (!response.refused) {
      box.appendChild(verifyItem(response));
    }
    if (response.refused) {
      box.appendChild(metaItem("거절", REFUSE_LABELS[response.refuseReason] || "답하지 않는 질문이에요"));
    }

    // 서버(Spring)가 잰 시간. 응답에 없으면 보여 주지 않아요
    if (typeof response.elapsedMs === "number") {
      box.appendChild(metaItem("시간", `${(response.elapsedMs / 1000).toFixed(1)}초`));
    }
    return box;
  }

  /** AI가 쓴 답의 숫자 검증 결과 (answerSource가 없던 예전 응답도 여기로 와요) */
  function verifyItem(response) {
    if (response.verified) return metaItem("검증", "숫자 검증 통과", "ok");
    const problems = response.verifyProblems || [];
    return metaItem("검증", "숫자 확인 필요" + (problems.length ? ` (${problems.join(", ")})` : ""), "warn");
  }

  function period(tool) {
    if (!tool.fromDate && !tool.toDate) return "기간 없음";
    return `${tool.fromDate || "처음"} ~ ${tool.toDate || "오늘"}`;
  }

  function metaItem(label, value, tone) {
    const item = document.createElement("span");
    item.className = "meta-item" + (tone ? ` meta-${tone}` : "");
    if (label) {
      const strong = document.createElement("strong");
      strong.textContent = `${label} `;
      item.append(strong);
    }
    item.append(document.createTextNode(value));
    return item;
  }

  function addSystem(text, tone = "info", detail) {
    const row = bubbleRow("bot");
    row.bubble.classList.add(`notice-${tone}`);
    const main = document.createElement("p");
    main.textContent = text;
    row.bubble.appendChild(main);
    if (detail) {
      const small = document.createElement("p");
      small.className = "notice-detail";
      small.textContent = detail;
      row.bubble.appendChild(small);
    }
    scrollDown();
  }

  function bubbleRow(who) {
    const wrap = document.createElement("div");
    wrap.className = `row row-${who}`;
    const bubble = document.createElement("div");
    bubble.className = `bubble bubble-${who}`;
    wrap.appendChild(bubble);
    el.log.appendChild(wrap);
    return { wrap, bubble };
  }

  function spinner() {
    const s = document.createElement("span");
    s.className = "spinner";
    s.setAttribute("aria-hidden", "true");
    return s;
  }

  function scrollDown() {
    el.log.scrollTop = el.log.scrollHeight;
  }

  // ---------- 이벤트 ----------

  el.form.addEventListener("submit", (event) => {
    event.preventDefault();
    const question = el.input.value.trim();
    if (!question || busy || mode !== "live") return;   // 두 번 보내기 막기
    el.input.value = "";
    askLive(question);
  });

  el.retry.addEventListener("click", connect);

  connect();
})();
