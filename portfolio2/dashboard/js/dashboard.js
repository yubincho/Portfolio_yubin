/*
 * 통계 화면 (data/dashboard.json만 읽어요. 서버는 부르지 않아서 서버가 꺼져 있어도 항상 보여요)
 *
 * - 기간 선택: data.json의 periods (최근 1년, 전체)
 * - 손익: 이익은 초록, 손실은 빨강, 숫자에는 항상 +/− 부호
 * - 표본이 적은 칸(3회 미만): 흐리게 + "표본 적음"
 * - data.json에 없는 값(지금 가격, 평가 손익 등)은 만들어 내지 않아요
 * - 값은 모두 textContent로 넣어요 (innerHTML 금지)
 */
(function () {
  "use strict";

  const F = window.BA_FORMAT;
  const CONFIG = window.BITANALYZER_CONFIG;
  const SMALL_LABEL = "표본 적음";
  const ALL_SMALL_LABEL = "모두 표본 적음 (3회 미만)";
  const NO_REVIEW_TEXT = "이 기간의 AI 리뷰를 아직 만들지 못했어요.";
  const NO_TRADES_REVIEW_TEXT = "이 기간에는 매도가 없어서 리뷰가 없어요.";
  const STALE_KEPT_AFTER_FAILURE = "KEPT_AFTER_FAILURE";   // export가 새 리뷰를 못 만들어 예전 리뷰를 남긴 경우
  const theme = getComputedStyle(document.documentElement);
  const token = (name) => theme.getPropertyValue("--" + name).trim();
  const COLORS = {
    profit: token("profit-bar"),
    loss: token("loss-bar"),
    flat: token("chart-label"),
    grid: token("chart-grid"),
    text: token("chart-label"),
    insideOnFaded: token("text-body"),
  };
  const SMALL_ALPHA = "55";   // 표본 적은 막대의 불투명도 (16진수 2자리, 약 33%)
  const MOBILE_QUERY = window.matchMedia("(max-width: 640px)");   // 휴대폰: 시간대 차트를 가로 막대로
  const VALUE_AXIS_GRACE = "18%";
  const ALWAYS_SHOW_LABELS = 7;         // 요일 7칸처럼 이 수 이하면 이름을 모두 보여 줘요
  const LABEL_GAP = 4;       // 막대 끝과 숫자 사이 간격(px)
  const VALUE_LABEL_SIZE = 13;
  const MIN_ROTATED_LABEL_SIZE = 9;     // 칸이 아주 좁을 때(PC 시간대 24칸) 세워 쓴 숫자의 가장 작은 글자 크기
  const labelFont = (size) => `700 ${size}px ${token("report-font")}`;
  const VALUE_LABEL_FONT = labelFont(VALUE_LABEL_SIZE);
  // 세워 쓴 숫자는 글자 높이가 칸 폭보다 크면 옆 칸 숫자와 겹쳐서, 칸 폭에 맞춰 줄여요
  const rotatedLabelFont = (slotWidth) =>
    labelFont(Math.max(MIN_ROTATED_LABEL_SIZE, Math.min(VALUE_LABEL_SIZE, Math.floor(slotWidth) - 1)));
  const ROTATED_ROOM_FACTOR = 1.6;
  const OUTSIDE_ROOM_FACTOR = 1.3;      // 가로 막대 바깥 숫자 자리를 위해 값 축을 넓힐 때의 여유
  const TWO_LINE_ROW_PX = 44;           // 이름이 두 줄("월" + "표본 적음")인 가로 막대 한 줄 높이 (옆 줄과 안 붙게)
  const AXIS_ROOM_PX = 48;              // 가로 막대 차트 아래 값 축 이름 자리      // 세워 쓴 숫자 자리를 위해 값 축을 넓힐 때의 여유
  // 거래 비중 도넛 색: 코인 이름 → 색 고정 (이익·손실 색인 초록·빨강과 헷갈리지 않는 색만)
  const COIN_COLORS = { XRP: token("chart-xrp-start"), USDT: token("chart-usdt"), BTC: token("chart-btc"),
                        DOGE: token("chart-doge"), ONDO: token("chart-ondo") };
  // 표에 없는 새 코인은 이 색들 중 이 차트에서 아직 안 쓴 색을 받아요 (같은 차트 안에서 겹치지 않게)
  const EXTRA_COIN_COLORS = ["chart-extra-1", "chart-extra-2", "chart-extra-3", "chart-extra-4", "chart-extra-5"].map(token);
  const SHARE_OTHERS_COLOR = token("text-secondary");
  // Chart.js가 고리 두께의 절반까지만 둥글게 해서, 큰 값을 주면 끝이 반원이 돼요
  const ROUND_END = 999;
  // 총 실현 손익 카드의 작은 선 그림 크기 (SVG viewBox 0 0 200 60)
  const SPARK_W = 200;
  const SPARK_H = 60;
  const SPARK_PAD = 4;

  const $ = (id) => document.getElementById(id);
  let data = null;
  let currentKey = null;
  const charts = {};

  // ---------- 시작 ----------

  async function start() {
    try {
      const res = await fetch(CONFIG.DASHBOARD_URL, { cache: "no-cache" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      data = await res.json();
    } catch (e) {
      const box = $("load-error");
      box.textContent = "통계 데이터(data/dashboard.json)를 불러오지 못했어요. 대시보드 폴더에서 " +
        "python -m http.server 5500 으로 열었는지 확인해 주세요.";
      box.hidden = false;
      return;
    }
    renderStatic();
    renderPeriodTabs();
    selectPeriod(data.periods[0].key);
  }

  function renderStatic() {
    const notices = $("notices");
    for (const text of data.meta.notices || []) notices.appendChild(make("li", null, text));
    $("generated-at").textContent =
      `데이터 기준: ${F.kstDateTime(data.meta.generatedAt)} (한국 시간) · 손익 계산: ${data.meta.pnlMethod}`;
    renderPositions(data.positions || []);
  }

  function renderPeriodTabs() {
    const tabs = $("period-tabs");
    for (const period of data.periods) {
      const tab = make("button", "period-tab", period.label);
      tab.type = "button";
      tab.setAttribute("role", "tab");
      tab.dataset.key = period.key;
      tab.addEventListener("click", () => selectPeriod(period.key));
      tabs.appendChild(tab);
    }
  }

  function selectPeriod(key) {
    const period = data.periods.find((p) => p.key === key);
    currentKey = key;
    for (const tab of $("period-tabs").children) {
      tab.setAttribute("aria-selected", String(tab.dataset.key === key));
    }
    $("period-range").textContent = `${period.from} ~ ${period.to} (한국 시간)`;
    const stats = period.stats;
    renderSummary(stats.summary, period, stats);
    renderReview(period.review, period);
    renderCharts(stats, period);
    renderMarketTable(stats.byMarket);
    renderTrades(stats.recentTrades || []);
  }

  // ---------- 요약 카드 ----------

  function renderSummary(s, period, stats) {
    // 총 실현 손익 카드: 손실이면 연분홍, 이익이면 연두 (0원이면 기본 흰 카드)
    const pnlTone = F.tone(s.realizedPnl);
    $("pnl-card").classList.toggle("loss-card", pnlTone === "loss");
    $("pnl-card").classList.toggle("profit-card", pnlTone === "profit");
    setValue("stat-pnl", F.signedWon(s.realizedPnl), pnlTone);
    $("stat-pnl-sub").replaceChildren(make("span", `rate-pill ${F.tone(s.returnRatePct)}`, `수익률 ${F.signedPct(s.returnRatePct)}`));
    pnlSparkline(stats);

    setValue("stat-win", s.sellCount ? F.pct(s.winRatePct) : "없음");
    $("stat-win-sub").textContent = `이익 ${s.winCount}회 / 전체 ${s.sellCount}회` +
      (F.isSmallSample(s.sellCount) ? ` · ${SMALL_LABEL}` : "");
    winLossDonut(s);

    // 한 달 평균 = 매도 횟수 ÷ 기간의 달 수 (기간 첫 달 ~ 끝 달)
    const months = F.monthSlots(period.from, period.to).length;
    setValue("stat-sells", `${s.sellCount.toLocaleString("ko-KR")}회`);
    $("stat-sells-sub").textContent = `평균 ${(s.sellCount / months).toLocaleString("ko-KR", { maximumFractionDigits: 1 })}회 / 월`;

    setValue("stat-hold", F.holdText(s.avgHoldHours));
    $("stat-hold-sub").textContent = `끝난 투자 ${s.closedCycleCount}회 기준`;

    // 거래 비중 카드 아래: 총 거래금액(판 금액 합) · 수수료
    const totalSold = stats.byMarket.reduce((sum, r) => sum + Number(r.sellAmount), 0);
    $("share-total").textContent = `총 거래금액 ${F.won(totalSold)} · 수수료 ${F.won(s.feeKrw)}`;
  }

  /** 총 실현 손익 카드 오른쪽 아래 작은 선: 매도마다 손익을 더해 간 값.
   *  기간의 매도가 data.json에 모두 들어 있을 때만 그려요 (최근 20건만 있으면 끝 값이 총손익과 달라져서) */
  function pnlSparkline(stats) {
    const svg = $("pnl-spark");
    svg.replaceChildren();
    const trades = [...(stats.recentTrades || [])].reverse();   // 오래된 것부터
    if (trades.length < 2 || trades.length !== stats.summary.sellCount) return;
    let sum = 0;
    const values = trades.map((t) => (sum += Number(t.realizedPnl)));
    const lo = Math.min(0, ...values);
    const hi = Math.max(0, ...values);
    const points = values.map((v, i) => `${(i * SPARK_W) / (values.length - 1)},${SPARK_PAD + ((hi - v) * (SPARK_H - SPARK_PAD * 2)) / (hi - lo || 1)}`);
    svg.append(svgNode("polygon", { class: "spark-fill", points: `0,${SPARK_H} ${points.join(" ")} ${SPARK_W},${SPARK_H}` }),
               svgNode("polyline", { class: "spark-line", points: points.join(" ") }));
  }

  function svgNode(tag, attrs) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    return node;
  }

  function setValue(id, text, tone) {
    const node = $(id);
    node.textContent = text;
    node.className = "stat-value" + (tone ? ` ${tone}` : "");
  }

  // ---------- AI 리뷰 ----------

  function renderReview(review, period) {
    const body = $("review-body");
    const headline = $("review-headline");
    body.replaceChildren();
    headline.hidden = true;
    const stale = Boolean(review && review.stale);
    $("review-stale").hidden = !stale;
    body.classList.toggle("review-stale-body", stale);
    $("review-desc").textContent = `${period.label} 거래를 분석한 AI 종합 리뷰예요.`;

    $("review-toggle").hidden = true;
    if (!review || review.status !== "OK" || !review.review) {
      // 정적 화면이라 "잠시 후 다시 시도"는 맞지 않아요. 서버가 준 실시간 안내 문구(message)는 쓰지 않아요
      const reason = review && review.status === "NO_TRADES" ? NO_TRADES_REVIEW_TEXT : NO_REVIEW_TEXT;
      body.appendChild(make("p", "review-empty", reason));
      $("review-meta").textContent = "";
      return;
    }

    const r = review.review;
    headline.textContent = r.headline;
    headline.hidden = false;
    const cols = make("div", "review-cols");
    cols.appendChild(reviewColumn("잘한 점", r.strengths));
    cols.appendChild(reviewColumn("아쉬운 점", r.weaknesses));
    cols.appendChild(reviewColumn("다음에 해 볼 것", r.suggestions));
    body.appendChild(cols);
    updateReviewToggle([r.strengths, r.weaknesses, r.suggestions]);

    const parts = [`리뷰 기간 ${review.from} ~ ${review.to}`, `매도 ${review.sellCount}회`,
                   `만든 시각 ${F.kstDateTime(review.generatedAt)}`, `모델 ${review.model}`,
                   `프롬프트 ${review.promptVersion}`];
    if (stale) parts.unshift(review.staleReason === STALE_KEPT_AFTER_FAILURE
      ? "새 리뷰를 만들지 못해서 예전에 만든 리뷰를 보여 줘요 (지금 숫자와 다를 수 있어요)"
      : `지금 기간(${period.from} ~ ${period.to})보다 예전 기간으로 만든 리뷰예요`);
    $("review-meta").textContent = parts.join(" · ") + " · AI가 쓴 글이라 틀릴 수 있어요. 투자 권유가 아니에요.";
  }

  /* 리뷰 접기/펼치기: 버튼 1개로 세 칸을 한꺼번에 (칸마다 따로 펼치면 복잡해서).
   * 접으면 칸마다 첫 항목만 보여요. 펼친 상태는 기간을 바꿔도 그대로예요 */
  const REVIEW_OPEN_CLASS = "review-open";
  function updateReviewToggle(columns) {
    const hiddenCount = columns.reduce((sum, items) => sum + Math.max((items || []).length - 1, 0), 0);
    const button = $("review-toggle");
    button.hidden = hiddenCount === 0;
    button.dataset.hiddenCount = String(hiddenCount);
    setReviewOpen($("review").classList.contains(REVIEW_OPEN_CLASS));
  }
  function setReviewOpen(open) {
    const button = $("review-toggle");
    const card = $("review");
    card.classList.toggle(REVIEW_OPEN_CLASS, open);
    card.closest(".top-grid").classList.toggle(REVIEW_OPEN_CLASS, open);   // 옆 거래 비중 카드도 펼친 높이에 맞춰요
    button.setAttribute("aria-expanded", String(open));
    button.textContent = open ? "리뷰 접기" : `전체 리뷰 펼쳐보기 (+${button.dataset.hiddenCount}개)`;
  }
  $("review-toggle").addEventListener("click", () => setReviewOpen(!$("review").classList.contains(REVIEW_OPEN_CLASS)));

  function reviewColumn(title, items) {
    const col = make("div", "review-col");
    col.appendChild(make("h3", null, title));
    const list = make("ul");
    for (const item of items || []) list.appendChild(make("li", null, item));
    col.appendChild(list);
    return col;
  }

  // ---------- 차트 ----------
  // 칸(slot): {label, row}. row가 null이면 그 칸은 매도가 없어서 막대 없이 비워 둬요 (0으로 채우지 않아요)

  function renderCharts(stats, period) {
    const group = (r) => ({ pnl: r.realizedPnl, count: r.sellCount, win: r.winRatePct, ret: r.returnRatePct,
                            unit: "매도" });
    const slots = (slotList, rows) => F.fillSlots(slotList, rows)
      .map((s) => ({ label: s.label, row: s.row && group(s.row) }));

    // 기간 안 첫 매도가 있던 달 ~ 기간 마지막 달 ("전체"는 2017년부터라 모든 달이면 110칸이 넘어서요)
    const firstMonth = stats.byMonth.map((r) => r.key).sort()[0];
    barChart("chart-month", firstMonth ? slots(F.monthSlots(`${firstMonth}-01`, period.to), stats.byMonth) : []);
    const total = $("month-total");
    total.replaceChildren("기간 합계", make("strong", F.tone(stats.summary.realizedPnl), F.signedWon(stats.summary.realizedPnl)));
    barChart("chart-weekday", slots(F.weekdaySlots(), stats.byWeekday), { horizontal: true });
    // 시간대: PC는 세로 막대 24칸, 휴대폰은 가로 막대 24줄 (카드 높이를 차트에 맞춰서 24시간이 모두 보여요)
    barChart("chart-hour", slots(F.hourSlots(), stats.byHour), { horizontal: MOBILE_QUERY.matches });
    // 보유 기간별: 기간 안 매도를 그 매도가 속한 투자의 보유 기간으로 묶음 (칸들의 손익 합 = 총손익)
    barChart("chart-hold", stats.byHoldPeriod.map((r) => ({
      label: r.label,
      row: { ...group(r), extra: `투자 ${r.cycleCount}개` },
    })), { horizontal: true });
    marketShareChart(stats.byMarket);
  }

  // ---------- 도넛 (비중만. 손익처럼 음수가 될 수 있는 값은 도넛으로 그리지 않아요) ----------

  /** 종목별 거래 비중: 판 금액(원) 기준. 5조각이 넘으면 위 4개 + 기타 */
  function marketShareChart(byMarket) {
    const canvas = $("chart-share");
    const box = canvas.parentElement;
    if (charts["chart-share"]) charts["chart-share"].destroy();
    box.querySelectorAll(".chart-empty").forEach((n) => n.remove());
    const legend = $("share-legend");
    legend.replaceChildren();

    const slices = F.shareSlices(byMarket.map((r) => ({ label: r.label, value: r.sellAmount })));
    box.querySelector(".share-center").hidden = !slices.length || typeof Chart === "undefined";
    canvas.hidden = slices.length === 0;
    if (!slices.length || typeof Chart === "undefined") {
      box.appendChild(make("div", "chart-empty", slices.length ? "차트 라이브러리를 불러오지 못했어요 (인터넷 연결 확인)"
        : "이 기간에는 매도 기록이 없어요"));
      return;
    }
    const colors = F.coinColors(slices.map((s) => s.label), COIN_COLORS, EXTRA_COIN_COLORS, SHARE_OTHERS_COLOR);

    charts["chart-share"] = new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: slices.map((s) => s.label),
        datasets: [{ data: slices.map((s) => s.value), backgroundColor: (context) => {
          const i = context.dataIndex;
          const area = context.chart.chartArea;
          if (!area || slices[i]?.label !== "XRP") return colors[i];
          const radius = Math.min(area.width, area.height) / 2;
          const x = (area.left + area.right) / 2;
          const y = (area.top + area.bottom) / 2;
          const fill = context.chart.ctx.createLinearGradient(x - radius, y + radius / 2, x + radius, y - radius / 2);
          fill.addColorStop(0, token("chart-xrp-start"));
          fill.addColorStop(0.5, token("chart-xrp-middle"));
          fill.addColorStop(1, token("chart-xrp-end"));
          return fill;
        }, borderColor: token("bg-card"), borderWidth: 2 }],
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        cutout: "63%",
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (item) => `${slices[item.dataIndex].label} ${shareText(slices[item.dataIndex].pct)} · 판 금액 ${F.won(slices[item.dataIndex].value)}`,
            },
          },
        },
      },
    });

    // 작은 조각은 도넛 위에 글자가 안 들어가서, 옆 목록에 모든 조각의 이름과 %를 써요
    slices.forEach((s, i) => {
      const item = make("li", "share-item");
      const swatch = make("i", "swatch");
      swatch.style.background = s.label === "XRP"
        ? "linear-gradient(65deg, var(--chart-xrp-start), var(--chart-xrp-middle), var(--chart-xrp-end))"
        : colors[i];
      item.append(swatch, make("span", null, s.label), make("span", "share-pct", shareText(s.pct)));
      legend.appendChild(item);
    });
  }

  function shareText(pct) {
    return `${pct.toFixed(1)}%`;
  }

  /** 승률 카드 안 고리: 이긴 매도(연두, 끝이 둥글게) / 나머지(연회색 바탕 고리) + 가운데 % */
  function winLossDonut(s) {
    const canvas = $("chart-winloss");
    if (charts["chart-winloss"]) charts["chart-winloss"].destroy();
    const losses = s.sellCount - s.winCount;
    canvas.hidden = s.sellCount === 0 || typeof Chart === "undefined";
    $("winloss-center").textContent = canvas.hidden ? "" : F.pct(s.winRatePct);
    if (canvas.hidden) return;
    canvas.setAttribute("aria-label", `매도 ${s.sellCount}번 중 이익 ${s.winCount}번, 손실 ${losses}번`);
    charts["chart-winloss"] = new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: ["이익", "손실"],
        // 연회색은 고리 전체를 플러그인이 먼저 그리고, 진 매도 조각은 투명하게 둬요.
        // 그래야 청록 조각만 양 끝이 둥글고, 두 조각이 만나는 곳에 틈이 생기지 않아요.
        datasets: [{ data: [s.winCount, losses], backgroundColor: [token("winrate-win"), "transparent"],
                     borderWidth: 0, borderRadius: (c) => (c.dataIndex === 0 ? ROUND_END : 0) }],
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        cutout: "78%",
        plugins: {
          legend: { display: false },
          tooltip: { callbacks: { label: (item) => `${item.label} ${item.raw}번` } },
        },
      },
      plugins: [ringTrack(token("winrate-rest"))],
    });
  }

  /** 도넛 조각 아래에 고리 전체를 한 색으로 깔아요 (승률 도넛의 연회색 바탕) */
  function ringTrack(color) {
    return {
      id: "ringTrack",
      beforeDatasetsDraw(chart) {
        const arc = chart.getDatasetMeta(0).data[0];
        if (!arc) return;
        const { x, y, innerRadius, outerRadius } = arc.getProps(["x", "y", "innerRadius", "outerRadius"], true);
        const ctx = chart.ctx;
        ctx.save();
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, outerRadius, 0, Math.PI * 2);
        ctx.arc(x, y, innerRadius, 0, Math.PI * 2, true);   // 반대 방향으로 그려 가운데를 뚫어요
        ctx.fill();
        ctx.restore();
      },
    };
  }

  /** 막대 하나 = 한 칸. 이익 초록·손실 빨강, 표본 적은 칸은 흐리게 + "표본 적음"
   *  (값 있는 칸이 모두 표본 적음이면 칸마다 쓰지 않고 차트 제목 옆에 한 번만) */
  function barChart(canvasId, slots, { horizontal = false } = {}) {
    const canvas = $(canvasId);
    if (charts[canvasId]) charts[canvasId].destroy();
    const box = canvas.parentElement;
    box.querySelectorAll(".chart-empty, .slot-tip").forEach((n) => n.remove());

    const filled = slots.filter((s) => s.row);
    const allSmall = F.allSmallSample(filled.map((s) => s.row.count));
    setAllSmallNote(canvas, allSmall);
    const twoLineLabels = horizontal && !allSmall && filled.some((s) => F.isSmallSample(s.row.count));
    fitRowsHeight(box, twoLineLabels ? slots.length : 0);

    canvas.hidden = filled.length === 0;
    if (!filled.length) {
      box.appendChild(make("div", "chart-empty", "이 기간에는 매도 기록이 없어요"));
      return;
    }
    if (typeof Chart === "undefined") {
      box.appendChild(make("div", "chart-empty", "차트 라이브러리를 불러오지 못했어요 (인터넷 연결 확인)"));
      return;
    }

    const small = (s) => s.row && F.isSmallSample(s.row.count);
    const color = (s) => (s.row ? COLORS[F.tone(s.row.pnl)] : "transparent");
    const axisTickStyle = { color: token("report-ink"), font: { family: token("report-font"), size: 13, weight: 700 } };
    const valueAxis = {
      grace: VALUE_AXIS_GRACE,   // 막대 끝 숫자(세워 쓴 숫자 포함)가 축 이름과 겹치지 않게 위아래 여유
      grid: { color: COLORS.grid },
      ticks: { ...axisTickStyle, callback: (v) => F.compactWon(v) },
    };
    // 이름이 서로 겹치면(전체 기간의 달, 24시간) 건너뛰며 보여 줘요. 막대는 칸마다 그대로예요
    const labelAxis = { grid: { display: false },
                        ticks: { ...axisTickStyle, autoSkip: slots.length > ALWAYS_SHOW_LABELS,
                                 autoSkipPadding: 8, maxRotation: 0 } };

    const monthly = canvasId === "chart-month";

    const singleYear = monthly && slots.every(s => s.label.split("년")[0] === slots[0].label.split("년")[0]);
    valueAxis.ticks.maxTicksLimit = 6;
    labelAxis.ticks.callback = (index) => {
      const name = singleYear ? slots[index].label.replace(/^.*년\s*/, "") : slots[index].label;
      // 모든 칸이 표본 적음이면 칸마다 쓰지 않고 제목 옆에 한 번만 (setAllSmallNote)
      return small(slots[index]) && !allSmall ? [name, SMALL_LABEL] : name;
    };
    labelAxis.ticks.autoSkipPadding = 3;

    charts[canvasId] = new Chart(canvas, {
      type: "bar",
      data: {
        labels: slots.map((s) => (small(s) && !allSmall ? [s.label, SMALL_LABEL] : s.label)),
        datasets: [{
          data: slots.map((s) => (s.row ? Math.round(s.row.pnl) : null)),
          // 이익 초록·손실 빨강 (가로·세로 막대 모두 같은 색), 표본 적은 칸은 흐리게 + 테두리
          backgroundColor: slots.map((s) => color(s) + (small(s) ? SMALL_ALPHA : "")),
          borderColor: slots.map(color),
          borderWidth: slots.map((s) => (small(s) ? 1 : 0)),
          borderRadius: 4,
          maxBarThickness: 24,
        }],
      },
      options: {
        indexAxis: horizontal ? "y" : "x",
        maintainAspectRatio: false,
        animation: false,
        layout: { padding: { top: 12, bottom: horizontal ? 0 : 10, right: horizontal ? 32 : 8 } },
        scales: horizontal ? { x: valueAxis, y: labelAxis } : { x: labelAxis, y: valueAxis },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title: (items) => slots[items[0].dataIndex].label,
              label: (item) => tooltipLines(slots[item.dataIndex].row),
            },
          },
        },
      },
      plugins: [valueLabels(slots, horizontal), emptySlotTip(slots, box, horizontal)],
    });
    if (horizontal) makeRoomForOutsideLabels(charts[canvasId], slots);
    else if (!(monthly && singleYear)) makeRoomForRotatedLabels(charts[canvasId], slots);
  }

  /** 가로 막대에서 이름이 두 줄("월" + "표본 적음")이면 줄마다 높이를 넉넉히 줘서,
   *  "표본 적음"이 어느 줄 것인지 헷갈리지 않게 해요. 두 줄이 없으면 CSS 높이 그대로 */
  function fitRowsHeight(box, twoLineRows) {
    box.style.height = "";
    if (!twoLineRows) return;
    const need = twoLineRows * TWO_LINE_ROW_PX + AXIS_ROOM_PX;
    if (need > box.clientHeight) box.style.height = `${need}px`;
  }

  /** 가로 막대: 막대 바깥에 쓴 숫자(특히 짧은 음수 막대 왼쪽)가 차트 밖으로 나가 이름과 겹치면,
   *  값 축을 그만큼 넓혀요. (긴 막대는 valueLabels가 막대 안쪽에 써요) 한 번만 다시 그려요 */
  function makeRoomForOutsideLabels(chart, slots) {
    const area = chart.chartArea;
    const scale = chart.scales.x;
    if (!area || !scale) return;
    const unitsPerPx = (scale.max - scale.min) / (area.right - area.left);
    const { ctx } = chart;
    ctx.save();
    ctx.font = VALUE_LABEL_FONT;
    let min = scale.min;
    let max = scale.max;
    chart.getDatasetMeta(0).data.forEach((bar, i) => {
      const r = slots[i].row;
      if (!r) return;
      const negative = r.pnl < 0;
      const room = negative ? bar.x - area.left : area.right - bar.x;
      const need = ctx.measureText(F.compactWon(r.pnl)).width + LABEL_GAP * 2;
      const inside = room < need && Math.abs(bar.x - bar.base) > need;
      if (inside || room >= need) return;
      const extra = (need - room) * unitsPerPx * OUTSIDE_ROOM_FACTOR;
      if (negative) min = Math.min(min, scale.min - extra);
      else max = Math.max(max, scale.max + extra);
    });
    ctx.restore();
    if (min === scale.min && max === scale.max) return;
    chart.options.scales.x.suggestedMin = min;
    chart.options.scales.x.suggestedMax = max;
    chart.update();
  }

  /** 세워 쓴 숫자가 짧은 막대 바깥으로 나가 축 이름과 겹치면, 값 축을 그만큼 넓혀요 (한 번만 다시 그려요) */
  function makeRoomForRotatedLabels(chart, slots) {
    const area = chart.chartArea;
    const scale = chart.scales.y;
    if (!area || !scale) return;
    const slotWidth = (area.right - area.left) / slots.length;
    const unitsPerPx = (scale.max - scale.min) / (area.bottom - area.top);
    const { ctx } = chart;
    ctx.save();
    ctx.font = VALUE_LABEL_FONT;
    let min = scale.min;
    let max = scale.max;
    chart.getDatasetMeta(0).data.forEach((bar, i) => {
      const r = slots[i].row;
      if (!r) return;
      ctx.font = VALUE_LABEL_FONT;
      const rotated = ctx.measureText(F.compactWon(r.pnl)).width + LABEL_GAP > slotWidth;
      if (!rotated) return;
      ctx.font = rotatedLabelFont(slotWidth);
      const width = ctx.measureText(F.compactWon(r.pnl)).width;
      const inside = Math.abs(bar.y - bar.base) > width + LABEL_GAP * 2;
      if (inside) return;
      // 축을 넓히면 1px이 나타내는 값도 커져서, 넉넉하게 더 잡아요
      const need = (width + LABEL_GAP * 2) * unitsPerPx * ROTATED_ROOM_FACTOR;
      if (r.pnl < 0) min = Math.min(min, r.pnl - need);
      else max = Math.max(max, r.pnl + need);
    });
    ctx.restore();
    if (min === scale.min && max === scale.max) return;
    chart.options.scales.y.suggestedMin = min;
    chart.options.scales.y.suggestedMax = max;
    chart.update();
  }

  /** 차트 제목 옆 "모두 표본 적음 (3회 미만)" */
  function setAllSmallNote(canvas, show) {
    const caption = canvas.closest("figure").querySelector("figcaption");
    let note = caption.querySelector(".all-small");
    if (!note) {
      note = make("span", "all-small", ALL_SMALL_LABEL);
      caption.appendChild(note);
    }
    note.hidden = !show;
  }

  function tooltipLines(r) {
    const lines = [`실현 손익 ${F.signedWon(r.pnl)}`, `수익률 ${F.signedPct(r.ret)}`,
                   `${r.unit} ${r.count}회 · 승률 ${F.pct(r.win)}`];
    if (r.extra) lines.push(r.extra);
    if (F.isSmallSample(r.count)) lines.push(`${SMALL_LABEL}: 3회 미만이라 참고만 해 주세요`);
    return lines;
  }

  /** 빈 칸(매도 없음)에 마우스를 올리면 "○○ · 매도 없음"을 보여 줘요. Chart.js 툴팁은 막대가 있는 칸에만 떠서 따로 만들어요 */
  function emptySlotTip(slots, box, horizontal) {
    const tip = make("div", "slot-tip");
    tip.hidden = true;
    box.appendChild(tip);
    return {
      id: "emptySlotTip",
      afterEvent(chart, args) {
        const e = args.event;
        const area = chart.chartArea;
        const inside = e.x >= area.left && e.x <= area.right && e.y >= area.top && e.y <= area.bottom;
        const scale = horizontal ? chart.scales.y : chart.scales.x;
        const index = inside && e.type !== "mouseout" ? Math.round(scale.getValueForPixel(horizontal ? e.y : e.x)) : -1;
        const slot = slots[index];
        if (!slot || slot.row) {
          tip.hidden = true;
          return;
        }
        tip.textContent = `${slot.label} · 매도 없음`;
        tip.style.left = `${Math.min(e.x + 10, box.clientWidth - 120)}px`;
        tip.style.top = `${Math.max(e.y - 30, 0)}px`;
        tip.hidden = false;
      },
    };
  }

  /** 막대 안쪽 숫자 색: 진한 막대(빨강·초록) 위에서는 같은 색 글자가 안 보여서 진한 글자,
   *  흐린(표본 적음) 막대는 배경이 밝아서 원래 이익·손실 글자색 그대로 */
  function insideLabelColor(r) {
    return F.isSmallSample(r.count) ? ({ profit: token("profit-color"), loss: token("loss-color") })[F.tone(r.pnl)] || COLORS.text
      : token("report-ink");
  }

  /** 막대 끝에 부호가 붙은 손익(+1.2만, −3.4만)을 써 줘요 (색만으로 구분하지 않게).
   *  칸이 좁아 가로로 안 들어가면 세로로 세워 써요 */
  function valueLabels(slots, horizontal) {
    return {
      id: "valueLabels",
      afterDatasetsDraw(chart) {
        const { ctx } = chart;
        const bars = chart.getDatasetMeta(0).data;
        const slotWidth = horizontal ? 0 : (chart.chartArea.right - chart.chartArea.left) / slots.length;
        ctx.save();
        ctx.font = VALUE_LABEL_FONT;
        bars.forEach((bar, i) => {
          const r = slots[i].row;
          if (!r) return;
          const negative = r.pnl < 0;
          ctx.fillStyle = ({ profit: token("profit-color"), loss: token("loss-color"), flat: COLORS.text })[F.tone(r.pnl)];
          const text = F.compactWon(r.pnl);
          const width = ctx.measureText(text).width;
          if (horizontal) {
            ctx.textBaseline = "middle";
            // 막대 바깥에 쓸 자리가 없으면(막대가 차트 끝까지 길면) 막대 안쪽에 써요
            const room = negative ? bar.x - chart.chartArea.left : chart.chartArea.right - bar.x;
            const need = width + LABEL_GAP * 2;
            const inside = room < need && Math.abs(bar.x - bar.base) > need;   // 짧은 막대는 바깥(여백)에
            if (inside) ctx.fillStyle = insideLabelColor(r);
            ctx.textAlign = negative === inside ? "left" : "right";
            ctx.fillText(text, bar.x + (negative === inside ? LABEL_GAP : -LABEL_GAP), bar.y);
          } else if (width + LABEL_GAP <= slotWidth || (!slots[i - 1]?.row && !slots[i + 1]?.row)) {
            ctx.textAlign = "center";
            ctx.textBaseline = negative ? "top" : "bottom";
            const x = Math.max(chart.chartArea.left + width / 2, Math.min(chart.width - width / 2, bar.x));
            ctx.fillText(text, x, bar.y + (negative ? 3 : -3));
          } else {
            // 세로로 세워 쓰기: 막대가 숫자보다 길면 막대 안쪽 끝에, 짧으면 막대 바깥(이익 위, 손실 아래)에
            ctx.font = rotatedLabelFont(slotWidth);
            const rotatedWidth = ctx.measureText(text).width;
            const inside = Math.abs(bar.y - bar.base) > rotatedWidth + LABEL_GAP * 2;
            if (inside) ctx.fillStyle = insideLabelColor(r);
            const towardBase = negative ? -LABEL_GAP : LABEL_GAP;
            ctx.save();
            ctx.translate(bar.x, bar.y + (inside ? towardBase : -towardBase));
            ctx.rotate(-Math.PI / 2);
            ctx.textAlign = negative === inside ? "left" : "right";
            ctx.textBaseline = "middle";
            ctx.fillText(text, 0, 0);
            ctx.restore();
            ctx.font = VALUE_LABEL_FONT;
          }
        });
        ctx.restore();
      },
    };
  }

  // ---------- 표 ----------

  /** 최근 매도: 접혀 있을 때는 날짜만, "전체 거래 내역 보기"를 누르면 시각·평균 매수가·판 가격도 (CSS) */
  function renderTrades(trades) {
    $("trades-count").textContent = `(기간 안 최근 ${trades.length}건)`;
    const rows = trades.map((t) => {
      const [date, time] = F.kstDateTime(t.soldAt).split(" ");
      const when = make("td", null, date.replaceAll("-", "."));
      when.appendChild(make("span", "trade-time", time));
      return [
        when, coinCell(F.coin(t.market)), num(F.quantity(t.quantity)), num(F.won(t.avgBuyPrice)), num(F.won(t.sellPrice)),
        num(F.won(Number(t.quantity) * Number(t.sellPrice))), num(F.signedWon(t.realizedPnl), F.tone(t.realizedPnl)),
        num(F.signedPct(t.returnRatePct), t.returnRatePct === null ? null : F.tone(t.returnRatePct)),
      ];
    });
    fillTable("trades-body", rows, 8, "이 기간에는 매도 기록이 없어요");
  }

  /** 종목별 실현 손익 표 (판 금액이 큰 순서). 행 손익을 다 더하면 총 실현 손익과 같아요 */
  function renderMarketTable(byMarket) {
    const rows = [...byMarket].sort((a, b) => b.sellAmount - a.sellAmount).map((r) => {
      const name = coinCell(r.label);
      if (F.isSmallSample(r.sellCount)) name.appendChild(make("span", "small-tag", `매도 ${r.sellCount}회 · ${SMALL_LABEL}`));
      return [name, num(F.signedWon(r.realizedPnl), F.tone(r.realizedPnl)),
              num(F.signedPct(r.returnRatePct), r.returnRatePct === null ? null : F.tone(r.returnRatePct))];
    });
    fillTable("market-body", rows, 3, "이 기간에는 매도 기록이 없어요");
  }

  function renderPositions(positions) {
    const rows = positions.map((p) => [
      coinCell(F.coin(p.market)), num(F.quantity(p.quantity)), num(F.won(p.avgBuyPrice)),
      F.kstDateTime(p.startedAt), num(`${p.buyCount}회`),
    ]);
    fillTable("positions-body", rows, 5, "지금 보유 중인 코인이 없어요");
  }

  /** 코인 칸: 첫 글자 동그라미(코인마다 색, CSS data-coin) + 이름 */
  function coinCell(name) {
    const td = make("td");
    const label = make("span", "coin");
    const icon = make("span", "coin-icon", name.charAt(0));
    icon.dataset.coin = name;
    icon.setAttribute("aria-hidden", "true");
    label.append(icon, name);
    td.appendChild(label);
    return td;
  }

  /** 오른쪽 정렬 숫자 칸 (색 이름은 선택) */
  function num(text, tone) {
    return { text, cls: "num" + (tone ? ` ${tone}` : "") };
  }

  function fillTable(bodyId, rows, columns, emptyText) {
    const body = $(bodyId);
    body.replaceChildren();
    if (!rows.length) {
      const tr = make("tr", "empty-row");
      const td = make("td", null, emptyText);
      td.colSpan = columns;
      tr.appendChild(td);
      body.appendChild(tr);
      return;
    }
    for (const cells of rows) {
      const tr = make("tr");
      for (const cell of cells) {
        if (cell instanceof Node) tr.appendChild(cell);   // 아이콘처럼 안에 요소가 있는 칸
        else tr.appendChild(typeof cell === "string" ? make("td", null, cell) : make("td", cell.cls, cell.text));
      }
      body.appendChild(tr);
    }
  }

  // ---------- 도우미 ----------

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  // ---------- 채팅창 열고 닫기 ----------

  function setupChatToggle() {
    const toggle = $("chat-toggle");
    const panel = $("chat-panel");
    const open = (value) => {
      panel.hidden = !value;
      toggle.setAttribute("aria-expanded", String(value));
      if (value) {
        const input = $("chat-input");
        (input.disabled ? $("chat-close") : input).focus();
      } else {
        toggle.focus();
      }
    };
    toggle.addEventListener("click", () => open(true));
    $("chat-close").addEventListener("click", () => open(false));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !panel.hidden) open(false);
    });
  }

  setupChatToggle();
  // 화면 폭이 휴대폰 ↔ PC로 바뀌면 시간대 차트 방향이 달라서 다시 그려요
  MOBILE_QUERY.addEventListener("change", () => { if (currentKey) selectPeriod(currentKey); });
  start();
})();
