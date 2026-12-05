// 숫자·날짜 표시 규칙 테스트 (가짜 숫자). 실행: dashboard 폴더에서 node --test tests/format.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const F = require("../js/format.js");

const M = F.MINUS;

test("손익에는 항상 부호가 붙는다", () => {
  assert.equal(F.signedWon(12345.4), "+12,345원");
  assert.equal(F.signedWon(-12345.6), `${M}12,346원`);
  assert.equal(F.signedWon(0), "0원");
  assert.equal(F.signedWon(-0.4), "0원");          // 반올림해서 0이면 부호 없음
});

test("수익률 부호와 소수 둘째 자리", () => {
  assert.equal(F.signedPct(3.256), "+3.26%");
  assert.equal(F.signedPct(-0.5), `${M}0.5%`);
  assert.equal(F.signedPct(null), "없음");
});

test("차트용 짧은 숫자도 부호가 붙는다", () => {
  assert.equal(F.compactWon(950), "+950");
  assert.equal(F.compactWon(-12345), `${M}1.2만`);
  assert.equal(F.compactWon(234567890), "+2.3억");
});

test("색 이름: 이익 초록, 손실 빨강, 0", () => {
  assert.equal(F.tone(10), "profit");
  assert.equal(F.tone(-10), "loss");
  assert.equal(F.tone(0.2), "flat");
});

test("표본 적음은 3회 미만 (리뷰 프롬프트 기준과 같음)", () => {
  assert.equal(F.MIN_SAMPLE, 3);
  assert.equal(F.isSmallSample(2), true);
  assert.equal(F.isSmallSample(3), false);
});

test("보유 기간: 하루 미만은 시간, 넘으면 일", () => {
  assert.equal(F.holdText(5.5), "5.5시간");
  assert.equal(F.holdText(48), "2일");
  assert.equal(F.holdText(null), "없음");
});

test("시각은 한국 시간으로", () => {
  assert.equal(F.kstDateTime("2026-01-30T05:05:00Z"), "2026-01-30 14:05");
  assert.equal(F.kstDateTime(null), "없음");
});

test("코인 이름과 수량", () => {
  assert.equal(F.coin("KRW-XRP"), "XRP");
  assert.equal(F.quantity(6.0), "6");
  assert.equal(F.quantity(0.123456789), "0.1235");   // 화면에는 소수 4자리까지
  assert.equal(F.quantity(366.71847774), "366.7185");
});

test("원화는 소수점 없이", () => {
  assert.equal(F.won(138630712.13), "138,630,712원");
});

test("기간의 모든 달 (해를 넘어가도)", () => {
  const slots = F.monthSlots("2025-11-15", "2026-02-03");
  assert.deepEqual(slots.map((s) => s.key), ["2025-11", "2025-12", "2026-01", "2026-02"]);
  assert.equal(slots[0].label, "2025년 11월");
});

test("요일 7칸, 시간 24칸", () => {
  assert.deepEqual(F.weekdaySlots().map((s) => s.label), ["월", "화", "수", "목", "금", "토", "일"]);
  const hours = F.hourSlots();
  assert.equal(hours.length, 24);
  assert.deepEqual([hours[0].key, hours[23].label], ["0", "23시"]);
});

test("매도가 없는 칸은 0이 아니라 비워 둔다", () => {
  const filled = F.fillSlots(F.weekdaySlots(), [{ key: "3", realizedPnl: -5 }, { key: 7, realizedPnl: 2 }]);
  assert.equal(filled.length, 7);
  assert.equal(filled[0].row, null);
  assert.equal(filled[2].row.realizedPnl, -5);
  assert.equal(filled[6].row.realizedPnl, 2);   // key가 숫자여도 맞춰요
});

test("모두 표본 적음인지", () => {
  assert.equal(F.allSmallSample([1, 2, 1]), true);
  assert.equal(F.allSmallSample([1, 5]), false);
  assert.equal(F.allSmallSample([]), false);
});

test("거래 비중: 5조각 이하면 그대로, 큰 순서, % 합 100", () => {
  const s = F.shareSlices([{ label: "A", value: 100 }, { label: "B", value: 300 }, { label: "C", value: 0 }]);
  assert.deepEqual(s.map((x) => x.label), ["B", "A"]);          // 0원은 비중이 아니라서 빼요
  assert.equal(s[0].pct, 75);
  assert.equal(s.reduce((sum, x) => sum + x.pct, 0), 100);
});

test("거래 비중: 5조각이 넘으면 위 4개 + 기타", () => {
  const items = [6, 5, 4, 3, 2, 1].map((v, i) => ({ label: `C${i}`, value: String(v) }));   // JSON 숫자가 글자여도
  const s = F.shareSlices(items);
  assert.deepEqual(s.map((x) => x.label), ["C0", "C1", "C2", "C3", F.OTHERS_LABEL]);
  assert.equal(s[4].value, 3);                                   // 2 + 1
  assert.ok(Math.abs(s.reduce((sum, x) => sum + x.pct, 0) - 100) < 1e-9);
});

test("도넛 색: 코인 이름마다 고정, 새 코인은 안 쓴 색, 기타는 회색", () => {
  const fixed = { XRP: "x", BTC: "b" };
  const extra = ["e1", "e2", "x"];   // 고정 색과 같은 extra("x")는 건너뛰어요
  assert.deepEqual(F.coinColors(["BTC", "XRP", F.OTHERS_LABEL], fixed, extra, "o"), ["b", "x", "o"]);
  assert.deepEqual(F.coinColors(["XRP", "NEW1", "NEW2"], fixed, extra, "o"), ["x", "e1", "e2"]);
  // 순서가 바뀌어도 아는 코인의 색은 그대로
  assert.deepEqual(F.coinColors(["NEW1", "BTC"], fixed, extra, "o"), ["e1", "b"]);
});
