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
  const COLORS = {
    profit: "#3ecf8e",
    loss: "#ff6b6b",
    flat: "#9aa3b2",
    grid: "rgba(42, 47, 58, 0.8)",
    text: "#9aa3b2",
    insideOnFaded: "#e6e8ee",
  };
  const SMALL_ALPHA = "55";   // 표본 적은 막대의 불투명도 (16진수 2자리, 약 33%)
  const NARROW_CHART_PX = 520;          // 차트 칸이 이보다 좁으면 "좁은 화면"
  const MAX_COLUMNS_WHEN_NARROW = 6;    // 좁은 화면에서 세로 막대로 그릴 수 있는 칸 수
  const ROW_PX = 34;                    // 가로 막대 한 줄 높이
  const LABEL_GAP = 4;       // 막대 끝과 숫자 사이 간격(px)
  const INSIDE_LABEL_COLOR = "#1a1206";   // 막대 안쪽에 쓰는 숫자 색 (밝은 막대 위에서 잘 보이게)

  const $ = (id) => document.getElementById(id);
  let data = null;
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
    for (const tab of $("period-tabs").children) {
      tab.setAttribute("aria-selected", String(tab.dataset.key === key));
    }
    $("period-range").textContent = `${period.from} ~ ${period.to} (한국 시간)`;
    const stats = period.stats;
    renderSummary(stats.summary);
    renderReview(period.review, period);
    renderCharts(stats);
    renderTrades(stats.recentTrades || []);
  }

  // ---------- 요약 카드 ----------

  function renderSummary(s) {
    setValue("stat-pnl", F.signedWon(s.realizedPnl), F.tone(s.realizedPnl));
    $("stat-pnl-sub").textContent = `수익률 ${F.signedPct(s.returnRatePct)} · 수수료 ${F.won(s.feeKrw)}`;

    setValue("stat-win", s.sellCount ? F.pct(s.winRatePct) : "없음");
    $("stat-win-sub").textContent = `${s.sellCount}번 중 ${s.winCount}번 이익` +
      (F.isSmallSample(s.sellCount) ? ` · ${SMALL_LABEL}` : "");

    setValue("stat-sells", `${s.sellCount.toLocaleString("ko-KR")}회`);
    $("stat-sells-sub").textContent = `끝난 투자 ${s.closedCycleCount}회 (처음 사서 다 팔 때까지)`;

    setValue("stat-hold", F.holdText(s.avgHoldHours));
    $("stat-hold-sub").textContent = "끝난 투자 기준";
  }

  function setValue(id, text, tone) {
    const node = $(id);
    node.textContent = text;
    node.className = "stat-value" + (tone ? ` ${tone}` : "");
  }

  // ---------- AI 리뷰 ----------

  function renderReview(review, period) {
    const body = $("review-body");
    body.replaceChildren();
    const stale = Boolean(review && review.stale);
    $("review-stale").hidden = !stale;
    body.classList.toggle("review-stale-body", stale);

    if (!review || review.status !== "OK" || !review.review) {
      const reason = review && review.message ? review.message
        : review && review.status === "NO_TRADES" ? "이 기간에는 매도가 없어서 리뷰가 없어요."
        : "이 기간의 AI 리뷰가 아직 없어요.";
      body.appendChild(make("p", "text-sm text-[#9aa3b2]", reason));
      $("review-meta").textContent = "";
      return;
    }

    const r = review.review;
    body.appendChild(make("p", "review-headline", r.headline));
    const cols = make("div", "review-cols");
    cols.appendChild(reviewColumn("잘한 점", r.strengths));
    cols.appendChild(reviewColumn("아쉬운 점", r.weaknesses));
    cols.appendChild(reviewColumn("다음에 해 볼 것", r.suggestions));
    body.appendChild(cols);

    const parts = [`리뷰 기간 ${review.from} ~ ${review.to}`, `매도 ${review.sellCount}회`,
                   `만든 시각 ${F.kstDateTime(review.generatedAt)}`, `모델 ${review.model}`,
                   `프롬프트 ${review.promptVersion}`];
    if (stale) parts.unshift(`지금 기간(${period.from} ~ ${period.to})보다 예전 기간으로 만든 리뷰예요`);
    $("review-meta").textContent = parts.join(" · ") + " · AI가 쓴 글이라 틀릴 수 있어요. 투자 권유가 아니에요.";
  }

  function reviewColumn(title, items) {
    const col = make("div", "review-col");
    col.appendChild(make("h3", null, title));
    const list = make("ul");
    for (const item of items || []) list.appendChild(make("li", null, item));
    col.appendChild(list);
    return col;
  }

  // ---------- 차트 ----------

  function renderCharts(stats) {
    const group = (rows) => rows.map((r) => ({ label: r.label, pnl: r.realizedPnl, count: r.sellCount,
                                               win: r.winRatePct, ret: r.returnRatePct, unit: "매도" }));
    barChart("chart-month", group(stats.byMonth));
    barChart("chart-market", group(stats.byMarket).sort((a, b) => b.pnl - a.pnl), { horizontal: true });
    barChart("chart-weekday", group(stats.byWeekday));
    barChart("chart-hour", group(stats.byHour));
    barChart("chart-hold", stats.byHoldPeriod.map((r) => ({ label: r.label, pnl: r.realizedPnl, count: r.cycleCount,
                                                            win: r.winRatePct, ret: r.avgReturnRatePct,
                                                            unit: "투자", retLabel: "평균 수익률" })));
  }

  /** 막대 하나 = 한 칸. 이익 초록·손실 빨강, 표본 적은 칸은 흐리게 + 이름 아래 "표본 적음" */
  function barChart(canvasId, rows, { horizontal = false } = {}) {
    const canvas = $(canvasId);
    if (charts[canvasId]) charts[canvasId].destroy();
    const box = canvas.parentElement;
    box.querySelector(".chart-empty")?.remove();
    canvas.hidden = rows.length === 0;
    if (!rows.length) {
      box.appendChild(make("div", "chart-empty", "이 기간에는 매도 기록이 없어요"));
      return;
    }
    if (typeof Chart === "undefined") {
      box.appendChild(make("div", "chart-empty", "차트 라이브러리를 불러오지 못했어요 (인터넷 연결 확인)"));
      return;
    }

    // 좁은 화면(휴대폰)에서 칸이 많으면 세로 막대 이름·숫자가 겹쳐서 가로 막대로 바꾸고 칸 수만큼 높여요
    if (!horizontal && box.clientWidth < NARROW_CHART_PX && rows.length > MAX_COLUMNS_WHEN_NARROW) horizontal = true;
    box.style.height = horizontal && rows.length > MAX_COLUMNS_WHEN_NARROW ? `${rows.length * ROW_PX + 40}px` : "";

    const colors = rows.map((r) => COLORS[F.tone(r.pnl)] + (F.isSmallSample(r.count) ? SMALL_ALPHA : ""));
    const valueAxis = {
      grid: { color: COLORS.grid },
      ticks: { color: COLORS.text, callback: (v) => F.compactWon(v) },
    };
    const labelAxis = { grid: { display: false }, ticks: { color: COLORS.text, autoSkip: false } };

    charts[canvasId] = new Chart(canvas, {
      type: "bar",
      data: {
        labels: rows.map((r) => (F.isSmallSample(r.count) ? [r.label, SMALL_LABEL] : r.label)),
        datasets: [{
          data: rows.map((r) => Math.round(r.pnl)),
          backgroundColor: colors,
          borderColor: rows.map((r) => COLORS[F.tone(r.pnl)]),
          borderWidth: rows.map((r) => (F.isSmallSample(r.count) ? 1 : 0)),
          borderRadius: 4,
          maxBarThickness: 44,
        }],
      },
      options: {
        indexAxis: horizontal ? "y" : "x",
        maintainAspectRatio: false,
        animation: false,
        layout: { padding: { top: 18, right: horizontal ? 56 : 8 } },
        scales: horizontal ? { x: valueAxis, y: labelAxis } : { x: labelAxis, y: valueAxis },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title: (items) => rows[items[0].dataIndex].label,
              label: (item) => tooltipLines(rows[item.dataIndex]),
            },
          },
        },
      },
      plugins: [valueLabels(rows, horizontal)],
    });
  }

  function tooltipLines(r) {
    const lines = [`실현 손익 ${F.signedWon(r.pnl)}`, `${r.retLabel || "수익률"} ${F.signedPct(r.ret)}`,
                   `${r.unit} ${r.count}회 · 승률 ${F.pct(r.win)}`];
    if (F.isSmallSample(r.count)) lines.push(`${SMALL_LABEL}: 3회 미만이라 참고만 해 주세요`);
    return lines;
  }

  /** 막대 끝에 부호가 붙은 손익(+1.2만, −3.4만)을 써 줘요 (색만으로 구분하지 않게) */
  function valueLabels(rows, horizontal) {
    return {
      id: "valueLabels",
      afterDatasetsDraw(chart) {
        const { ctx } = chart;
        const bars = chart.getDatasetMeta(0).data;
        ctx.save();
        ctx.font = "600 11px -apple-system, 'Malgun Gothic', sans-serif";
        bars.forEach((bar, i) => {
          const r = rows[i];
          const negative = r.pnl < 0;
          ctx.fillStyle = COLORS[F.tone(r.pnl)];
          const text = F.compactWon(r.pnl);
          if (horizontal) {
            ctx.textBaseline = "middle";
            // 막대 바깥에 쓸 자리가 없으면(막대가 차트 끝까지 길면) 막대 안쪽에 어두운 글자로 써요
            const room = negative ? bar.x - chart.chartArea.left : chart.chartArea.right - bar.x;
            const need = ctx.measureText(text).width + LABEL_GAP * 2;
            const inside = room < need && Math.abs(bar.x - bar.base) > need;   // 짧은 막대는 바깥(여백)에
            // 흐린(표본 적음) 막대는 배경이 어두워서 밝은 글자, 진한 막대는 어두운 글자
            if (inside) ctx.fillStyle = F.isSmallSample(r.count) ? COLORS.insideOnFaded : INSIDE_LABEL_COLOR;
            ctx.textAlign = negative === inside ? "left" : "right";
            ctx.fillText(text, bar.x + (negative === inside ? LABEL_GAP : -LABEL_GAP), bar.y);
          } else {
            ctx.textAlign = "center";
            ctx.textBaseline = negative ? "top" : "bottom";
            ctx.fillText(text, bar.x, bar.y + (negative ? 3 : -3));
          }
        });
        ctx.restore();
      },
    };
  }

  // ---------- 표 ----------

  function renderTrades(trades) {
    $("trades-count").textContent = `(기간 안 최근 ${trades.length}건)`;
    const rows = trades.map((t) => [
      F.kstDateTime(t.soldAt), F.coin(t.market), num(F.quantity(t.quantity)), num(F.won(t.avgBuyPrice, 2)),
      num(F.won(t.sellPrice, 2)), num(F.signedWon(t.realizedPnl), F.tone(t.realizedPnl)),
      num(F.signedPct(t.returnRatePct), t.returnRatePct === null ? null : F.tone(t.returnRatePct)),
    ]);
    fillTable("trades-body", rows, 7, "이 기간에는 매도 기록이 없어요");
  }

  function renderPositions(positions) {
    const rows = positions.map((p) => [
      F.coin(p.market), num(F.quantity(p.quantity)), num(F.won(p.avgBuyPrice, 2)),
      F.kstDateTime(p.startedAt), num(`${p.buyCount}회`),
    ]);
    fillTable("positions-body", rows, 5, "지금 보유 중인 코인이 없어요");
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
        tr.appendChild(typeof cell === "string" ? make("td", null, cell) : make("td", cell.cls, cell.text));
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
  start();
})();
