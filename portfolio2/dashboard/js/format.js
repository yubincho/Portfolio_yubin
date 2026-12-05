/*
 * 숫자·날짜 표시 규칙 (화면 어디서나 같은 모양으로 보이게 한 곳에 모아요)
 *
 * - 손익·수익률에는 항상 부호를 붙여요: +12,345원 / −12,345원 / 0원
 *   (색만으로 이익·손실을 구분하면 색을 구분하기 어려운 사람은 알 수 없어서요)
 * - 표본이 적은 칸: 횟수가 MIN_SAMPLE보다 적으면 "표본 적음" (리뷰 프롬프트의 기준 3회와 같아요)
 *
 * 브라우저에서는 window.BA_FORMAT, node 테스트에서는 require로 써요.
 */
(function (root) {
  "use strict";

  const MIN_SAMPLE = 3;
  const MINUS = "−";   // 하이픈(-)보다 잘 보이는 빼기 기호 (−)
  const HOURS_PER_DAY = 24;
  const QUANTITY_DIGITS = 4;   // 코인 수량은 화면에 소수 4자리까지

  function sign(value) {
    if (value > 0) return "+";
    if (value < 0) return MINUS;
    return "";
  }

  /** 원 단위 손익: 소수는 반올림  예) +12,345원, −1,234원 */
  function signedWon(value) {
    const won = Math.round(Number(value));
    return sign(won) + Math.abs(won).toLocaleString("ko-KR") + "원";
  }

  /** 차트 눈금·막대 위 숫자처럼 좁은 곳: +1.2만, −3.4억, +950 (원 단위) */
  function compactWon(value) {
    const won = Math.round(Number(value));
    const abs = Math.abs(won);
    const fmt = (n) => n.toLocaleString("ko-KR", { maximumFractionDigits: 1 });
    let text = abs.toLocaleString("ko-KR");
    if (abs >= 1e8) text = fmt(abs / 1e8) + "억";
    else if (abs >= 1e4) text = fmt(abs / 1e4) + "만";
    return sign(won) + text;
  }

  /** 부호 없는 금액 (수수료, 가격)  예) 1,234.5원 */
  function won(value, digits = 0) {
    return Number(value).toLocaleString("ko-KR", { maximumFractionDigits: digits }) + "원";
  }

  /** 수익률: 소수 둘째 자리  예) +3.25%, −0.5% */
  function signedPct(value) {
    if (value === null || value === undefined) return "없음";
    const rounded = Math.round(Number(value) * 100) / 100;
    return sign(rounded) + Math.abs(rounded).toLocaleString("ko-KR", { maximumFractionDigits: 2 }) + "%";
  }

  /** 승률 (부호 없음)  예) 45.5% */
  function pct(value) {
    return Number(value).toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + "%";
  }

  /** 손익 색 이름: 이익 profit, 손실 loss, 0 flat */
  function tone(value) {
    const won = Math.round(Number(value));
    return won > 0 ? "profit" : won < 0 ? "loss" : "flat";
  }

  function isSmallSample(count) {
    return Number(count) < MIN_SAMPLE;
  }

  /** 평균 보유 시간(시간) → 하루 미만이면 "5.5시간", 넘으면 "3.2일" */
  function holdText(hours) {
    if (hours === null || hours === undefined) return "없음";
    const h = Number(hours);
    if (h < HOURS_PER_DAY) return h.toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + "시간";
    return (h / HOURS_PER_DAY).toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + "일";
  }

  /** ISO 시각 → 한국 시간 "2026-01-30 14:05" */
  function kstDateTime(iso) {
    if (!iso) return "없음";
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(new Date(iso));
    const get = (type) => parts.find((p) => p.type === type).value;
    return `${get("year")}-${get("month")}-${get("day")} ${get("hour")}:${get("minute")}`;
  }

  /** KRW-BTC → BTC */
  function coin(market) {
    return String(market).replace(/^KRW-/, "");
  }

  /** 수량: 화면에는 소수 4자리까지 (계산 값은 그대로)  예) 6, 0.0072 */
  function quantity(value) {
    return Number(value).toLocaleString("ko-KR", { maximumFractionDigits: QUANTITY_DIGITS });
  }

  // ---------- 차트 칸 (매도가 없는 칸도 x축에 보여 주되, 값은 비워 둬요) ----------

  const WEEKDAY_LABELS = ["월", "화", "수", "목", "금", "토", "일"];   // key 1~7 (Spring: ISO 요일)
  const HOURS_PER_DAY_SLOTS = 24;

  /** 기간(YYYY-MM-DD ~ YYYY-MM-DD)의 모든 달: [{key: "2025-06", label: "2025년 6월"}, ...] */
  function monthSlots(from, to) {
    let [y, m] = from.split("-").map(Number);
    const [endY, endM] = to.split("-").map(Number);
    const slots = [];
    while (y < endY || (y === endY && m <= endM)) {
      slots.push({ key: `${y}-${String(m).padStart(2, "0")}`, label: `${y}년 ${m}월` });
      m += 1;
      if (m > 12) { m = 1; y += 1; }
    }
    return slots;
  }

  function weekdaySlots() {
    return WEEKDAY_LABELS.map((label, i) => ({ key: String(i + 1), label }));
  }

  function hourSlots() {
    return Array.from({ length: HOURS_PER_DAY_SLOTS }, (_, h) => ({ key: String(h), label: `${h}시` }));
  }

  /** 칸마다 같은 key의 줄을 붙여요. 없으면 row: null (0으로 채우지 않아요) */
  function fillSlots(slots, rows) {
    const byKey = new Map(rows.map((r) => [String(r.key), r]));
    return slots.map((s) => ({ ...s, row: byKey.get(s.key) || null }));
  }

  /** 값이 있는 칸이 모두 표본 적음인지 (값 있는 칸이 하나도 없으면 false) */
  function allSmallSample(counts) {
    return counts.length > 0 && counts.every(isSmallSample);
  }

  const MAX_PIE_SLICES = 5;      // 조각이 이보다 많으면 위 4개 + "기타"로 묶어요
  const OTHERS_LABEL = "기타";

  /** 비중 도넛 조각: [{label, value}] → [{label, value, pct}] (큰 순서).
   *  0 이하 값은 비중이 될 수 없어서 빼요 (손익처럼 음수가 될 수 있는 값은 도넛에 쓰지 않아요) */
  function shareSlices(items, maxSlices = MAX_PIE_SLICES) {
    const positive = items.filter((i) => Number(i.value) > 0)
      .map((i) => ({ label: i.label, value: Number(i.value) }))
      .sort((a, b) => b.value - a.value);
    const total = positive.reduce((sum, i) => sum + i.value, 0);
    let slices = positive;
    if (positive.length > maxSlices) {
      const top = positive.slice(0, maxSlices - 1);
      const rest = positive.slice(maxSlices - 1).reduce((sum, i) => sum + i.value, 0);
      slices = [...top, { label: OTHERS_LABEL, value: rest }];
    }
    return slices.map((s) => ({ ...s, pct: total ? (s.value / total) * 100 : 0 }));
  }

  /** 도넛 조각 색: 코인 이름 → 고정 색. 표에 없는 새 코인은 extra 색 중 이 차트에서 안 쓴 첫 색.
   *  "기타"는 others 색. 같은 차트 안에서는 색이 겹치지 않아요 (extra가 모자라면 그때만 다시 써요) */
  function coinColors(labels, fixed, extra, others) {
    const used = new Set(labels.filter((l) => fixed[l]).map((l) => fixed[l]));
    const free = extra.filter((c) => !used.has(c));
    let next = 0;
    return labels.map((label) => {
      if (label === OTHERS_LABEL) return others;
      if (fixed[label]) return fixed[label];
      const color = free[next % Math.max(free.length, 1)] || extra[0];
      next += 1;
      return color;
    });
  }

  /** 여러 줄의 손익 합 (차트 합 = 총손익 확인용) */
  function sumPnl(rows) {
    return rows.reduce((sum, r) => sum + Number(r.realizedPnl), 0);
  }

  const api = { MIN_SAMPLE, MINUS, signedWon, compactWon, won, signedPct, pct, tone, isSmallSample, holdText,
                kstDateTime, coin, quantity, WEEKDAY_LABELS, monthSlots, weekdaySlots, hourSlots, fillSlots,
                allSmallSample, MAX_PIE_SLICES, OTHERS_LABEL, shareSlices, coinColors, sumPnl };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.BA_FORMAT = api;
})(typeof window !== "undefined" ? window : globalThis);
