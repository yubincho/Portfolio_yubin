/*
 * 맨 위 머리 영역의 노드(점과 선) 배경 — 장식용, 움직이지 않는 그림
 *
 * - 이미지 파일 대신 캔버스에 직접 그려요 (가볍고, 화면 크기가 바뀌어도 선명하고, 색은 variables.css 변수)
 * - 점은 흐르는 물결 모양을 따라 놓이고, 가까운 점끼리 선으로 이어요
 * - 제목이 있는 왼쪽은 점을 적게, 오른쪽은 많게 → 글자가 잘 읽혀요
 * - 같은 "씨앗(seed)"으로 만들어서 새로 고쳐도 늘 같은 모양이에요
 */
(function () {
  "use strict";

  const canvas = document.querySelector(".header-nodes");
  if (!canvas || !canvas.getContext) return;

  const SEED = 20261206;
  const POINTS_PER_100PX = 7;       // 폭 100px마다 점 개수 (점이 놓이는 오른쪽 부분 기준)
  const LINK_DISTANCE = 115;        // 이 거리(px) 안의 점끼리 선으로 이어요
  const MAX_LINKS_PER_POINT = 4;    // 선이 너무 빽빽하지 않게
  const GLOW_EVERY = 7;             // 이 개수마다 하나는 크게 빛나는 점
  const CLEAR_LEFT = 0.3;           // 왼쪽 30%(제목·부제목 자리)는 비워 둬요
  const FADE_IN = 0.2;              // 그 뒤 20% 동안 점이 점점 많아져요
  const BANDS = [0.2, 0.38];        // 점이 모이는 물결 높이 (띠 높이 대비) — 요약 카드보다 위쪽
  const WAVES = 3;                  // 흐르는 곡선 개수
  const WAVE_ALPHA = 0.55;

  const theme = getComputedStyle(document.documentElement);
  const token = (name) => theme.getPropertyValue("--" + name).trim();
  const COLORS = {
    line: token("node-line"),
    dot: token("node-dot"),
    glow: token("node-glow"),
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

  /** 물결 두 줄을 따라 점을 놓아요 (오른쪽으로 갈수록 많이) */
  function makePoints(width, height) {
    const rand = random(SEED);
    const count = Math.round((width * (1 - CLEAR_LEFT) / 100) * POINTS_PER_100PX);
    const points = [];
    while (points.length < count) {
      const x = rand() * width;
      const density = Math.min(1, Math.max(0, (x / width - CLEAR_LEFT) / FADE_IN));
      if (rand() > density) continue;
      const band = BANDS[rand() < 0.5 ? 0 : 1];
      const y = waveY(x, width, height, band) + (rand() - 0.5) * height * 0.16;
      points.push({ x, y, size: 1 + rand() * 1.6, glow: points.length % GLOW_EVERY === 0,
                    accent: rand() < 0.12 });
    }
    return points;
  }

  /** 물결 곡선의 높이: 띠 높이(band)를 중심으로 천천히 오르내려요 */
  function waveY(x, width, height, band) {
    return height * band + Math.sin((x / width) * Math.PI * 2.4 + band * 9) * height * 0.08;
  }

  /** 오른쪽으로 흐르는 얇은 곡선 (이미지의 빛 물결 느낌) */
  function drawWaves(ctx, width, height) {
    ctx.strokeStyle = COLORS.line;
    ctx.lineWidth = 1.2;
    for (let i = 0; i < WAVES; i++) {
      const band = BANDS[0] + (BANDS[1] - BANDS[0]) * (i / (WAVES - 1));
      const start = width * CLEAR_LEFT;
      const fade = ctx.createLinearGradient(start, 0, width, 0);
      ctx.globalAlpha = WAVE_ALPHA;
      ctx.beginPath();
      for (let x = start; x <= width; x += 8) {
        const y = waveY(x, width, height, band) + Math.sin(x / 70 + i) * 6;
        if (x === start) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      fade.addColorStop(0, "transparent");
      fade.addColorStop(0.25, COLORS.line);
      fade.addColorStop(1, COLORS.line);
      ctx.strokeStyle = fade;
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  function draw() {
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

    drawWaves(ctx, width, height);
    const points = makePoints(width, height);

    // 선: 가까울수록 진하게
    ctx.strokeStyle = COLORS.line;
    ctx.lineWidth = 1;
    points.forEach((p, i) => {
      const near = points
        .map((q, j) => ({ q, j, d: Math.hypot(p.x - q.x, p.y - q.y) }))
        .filter((n) => n.j > i && n.d < LINK_DISTANCE)
        .sort((a, b) => a.d - b.d)
        .slice(0, MAX_LINKS_PER_POINT);
      for (const n of near) {
        ctx.globalAlpha = 1 - n.d / LINK_DISTANCE;
        ctx.beginPath();
        ctx.moveTo(p.x, p.y);
        ctx.lineTo(n.q.x, n.q.y);
        ctx.stroke();
      }
    });

    // 점: 일부는 은은하게 빛나요
    for (const p of points) {
      if (p.glow) {
        const radius = p.size * 7;
        const halo = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, radius);
        halo.addColorStop(0, p.accent ? COLORS.accent : COLORS.glow);
        halo.addColorStop(1, "transparent");
        ctx.globalAlpha = 1;
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
      ctx.fillStyle = p.accent ? COLORS.accent : COLORS.dot;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // 화면 폭이 바뀌면 다시 그려요 (한 프레임에 한 번만)
  let frame = 0;
  new ResizeObserver(() => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(draw);
  }).observe(canvas);
})();
