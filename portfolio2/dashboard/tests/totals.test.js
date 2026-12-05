// data/dashboard.json의 모든 기간에서 "모든 차트의 손익 합 = 총 실현 손익"인지 확인해요.
// 실행: dashboard 폴더에서 node --test tests/totals.test.js   (data.json을 다시 만든 뒤에 돌려요)
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const F = require("../js/format.js");

const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "dashboard.json"), "utf8"));
const TOLERANCE_WON = 1;   // 칸마다 소수 반올림이 쌓일 수 있어서 1원까지는 같다고 봐요
const CHARTS = ["byMarket", "byMonth", "byWeekday", "byHour", "byHoldPeriod"];

for (const period of data.periods) {
  test(`${period.label}: 모든 차트의 손익 합 = 총손익, 매도 수 합 = 매도 수`, () => {
    const s = period.stats.summary;
    for (const chart of CHARTS) {
      const rows = period.stats[chart];
      const diff = Math.abs(F.sumPnl(rows) - Number(s.realizedPnl));
      assert.ok(diff <= TOLERANCE_WON, `${chart} 손익 합이 총손익과 ${diff}원 달라요`);
      assert.equal(rows.reduce((n, r) => n + r.sellCount, 0), s.sellCount, `${chart} 매도 수 합`);
    }
  });

  test(`${period.label}: 거래 비중 도넛에 쓸 판 금액이 코인마다 있어요`, () => {
    for (const r of period.stats.byMarket) assert.ok(r.sellAmount !== undefined, `${r.label}에 sellAmount 없음`);
  });
}
