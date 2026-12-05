/*
 * 노드(점과 선) 배경 — 장식용, 움직이지 않는 그림
 *
 * - <canvas class="node-bg" data-layout="header|card">마다 그려요
 *   - header: 맨 위 머리 띠. 왼쪽(제목 자리)은 비우고, 오른쪽에 물결 따라 점을 모아요
 *   - card: 카드 전체에 고르게 흩어요 (가운데 도넛 자리는 CSS가 흐리게 가려요)
 * - 이미지 파일 대신 캔버스에 직접 그려요 (가볍고, 화면 크기가 바뀌어도 선명하고, 색은 variables.css 변수)
 * - 점과 선만 그려요 (점 뒤 빛 번짐 없음)
 * - 같은 "씨앗(seed)"으로 만들어서 새로 고쳐도 늘 같은 모양이에요
 */
(function () {
  "use strict";

  const MAX_LINKS_PER_POINT = 4;    // 선이 너무 빽빽하지 않게
  const ACCENT_RATE = 0.12;         // 보라 점의 비율
  const WAVE_ALPHA = 0.55;

  const LAYOUTS = {
    header: {
      seed: 20261206,
      count: (w) => Math.round((w * (1 - 0.3) / 100) * 7),   // 점이 놓이는 오른쪽 70% 폭 100px마다 7개
      clearLeft: 0.3,               // 왼쪽 30%(제목·부제목 자리)는 비워 둬요
      fadeIn: 0.2,                  // 그 뒤 20% 동안 점이 점점 많아져요
      bands: [0.2, 0.38],           // 점이 모이는 물결 높이 (띠 높이 대비) — 요약 카드보다 위쪽
      spread: 0.16,                 // 물결에서 위아래로 흩어지는 정도
      waves: 3,                     // 흐르는 곡선 개수
      linkDistance: 115,            // 이 거리(px) 안의 점끼리 선으로 이어요
    },
    card: {
      seed: 20261207,
      count: (w, h) => Math.round((w * h) / 10000 * 2.4),   // 100×100px마다 약 2.4개
      clearLeft: 0,
      fadeIn: 0,
      bands: null,                  // 물결 없이 고르게
      spread: 0,
      waves: 0,
      linkDistance: 95,
    },
  };

  const theme = getComputedStyle(document.documentElement);
  const token = (name) => theme.getPropertyValue("--" + name).trim();
  const COLORS = {
    line: token("node-line"),
    dot: token("node-dot"),
    accent: token("node-accent"),
  };

  /** 늘 같은 순서의 난수 (mulberry32) */
  function random(seed) {
    let a = seed;
    return () => {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /** 물결 곡선의 높이: 띠 높이(band)를 중심으로 천천히 오르내려요 */
  function waveY(x, width, height, band) {
    return height * band + Math.sin((x / width) * Math.PI * 2.4 + band * 9) * height * 0.08;
  }

  function makePoints(layout, width, height) {
    const rand = random(layout.seed);
    const count = layout.count(width, height);
    const points = [];
    while (points.length < count) {
      const x = rand() * width;
      const density = layout.fadeIn
        ? Math.min(1, Math.max(0, (x / width - layout.clearLeft) / layout.fadeIn))
        : 1;
      if (rand() > density) continue;
      let y;
      if (layout.bands) {
        const band = layout.bands[rand() < 0.5 ? 0 : 1];
        y = waveY(x, width, height, band) + (rand() - 0.5) * height * layout.spread;
      } else {
        y = rand() * height;
      }
      points.push({ x, y, size: 1 + rand() * 1.6, accent: rand() < ACCENT_RATE });
    }
    return points;
  }

  /** 오른쪽으로 흐르는 얇은 곡선 (머리 띠에만) */
  function drawWaves(ctx, layout, width, height) {
    ctx.lineWidth = 1.2;
    const [top, bottom] = layout.bands;
    const start = width * layout.clearLeft;
    for (let i = 0; i < layout.waves; i++) {
      const band = top + (bottom - top) * (i / (layout.waves - 1));
      const fade = ctx.createLinearGradient(start, 0, width, 0);
      fade.addColorStop(0, "transparent");
      fade.addColorStop(0.25, COLORS.line);
      fade.addColorStop(1, COLORS.line);
      ctx.strokeStyle = fade;
      ctx.globalAlpha = WAVE_ALPHA;
      ctx.beginPath();
      for (let x = start; x <= width; x += 8) {
        const y = waveY(x, width, height, band) + Math.sin(x / 70 + i) * 6;
        if (x === start) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  /** 가까운 점끼리 선 (가까울수록 진하게) */
  function drawLinks(ctx, points, linkDistance) {
    ctx.strokeStyle = COLORS.line;
    ctx.lineWidth = 1;
    points.forEach((p, i) => {
      const near = points
        .map((q, j) => ({ q, j, d: Math.hypot(p.x - q.x, p.y - q.y) }))
        .filter((n) => n.j > i && n.d < linkDistance)
        .sort((a, b) => a.d - b.d)
        .slice(0, MAX_LINKS_PER_POINT);
      for (const n of near) {
        ctx.globalAlpha = 1 - n.d / linkDistance;
        ctx.beginPath();
        ctx.moveTo(p.x, p.y);
        ctx.lineTo(n.q.x, n.q.y);
        ctx.stroke();
      }
    });
    ctx.globalAlpha = 1;
  }

  function drawDots(ctx, points) {
    for (const p of points) {
      ctx.fillStyle = p.accent ? COLORS.accent : COLORS.dot;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function draw(canvas) {
    const layout = LAYOUTS[canvas.dataset.layout] || LAYOUTS.card;
    const rect = canvas.getBoundingClientRect();
    const width = Math.round(rect.width);
    const height = Math.round(rect.height);
    if (!width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);

    if (layout.waves) drawWaves(ctx, layout, width, height);
    const points = makePoints(layout, width, height);
    drawLinks(ctx, points, layout.linkDistance);
    drawDots(ctx, points);
  }

  // 캔버스 크기가 바뀌면 그 캔버스만 다시 그려요 (한 프레임에 한 번만)
  const pending = new Set();
  let frame = 0;
  const observer = new ResizeObserver((entries) => {
    for (const entry of entries) pending.add(entry.target);
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      pending.forEach(draw);
      pending.clear();
    });
  });
  document.querySelectorAll("canvas.node-bg").forEach((canvas) => {
    if (canvas.getContext) observer.observe(canvas);
  });
})();
