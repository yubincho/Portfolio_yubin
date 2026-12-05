/* 메뉴: 누르면 그 섹션으로 부드럽게 스크롤(CSS scroll-behavior), 스크롤하면 지금 보는 섹션 메뉴에 표시 */
const sectionLinks = [...document.querySelectorAll(".brand-inner nav a")];
const sections = sectionLinks.map((link) => document.querySelector(link.hash));
const ACTIVE_LINE_PX = 140;     // 섹션 제목이 화면 위에서 이만큼 안으로 들어오면 "지금 보는 섹션"
const PAGE_END_TOLERANCE = 4;   // 맨 아래까지 내리면 마지막 메뉴(짧은 섹션도 표시되게)

function setCurrent(index) {
  sectionLinks.forEach((link, i) => {
    if (i === index) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  });
}
/* 메뉴 순서와 화면 속 섹션 순서가 달라서(시안대로 메뉴를 놓았어요), 메뉴 순서가 아니라 화면 위치로 골라요:
 * 위쪽 선을 지난 섹션 중 가장 아래에 있는 섹션 = 지금 보는 섹션 */
function syncNavigation() {
  const tops = sections.map((section) => (section ? section.getBoundingClientRect().top : Infinity));
  const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - PAGE_END_TOLERANCE;
  const lowest = (indexes) => indexes.reduce((best, i) => (tops[i] > tops[best] ? i : best));
  const all = tops.map((_, i) => i);
  const passed = all.filter((i) => tops[i] <= ACTIVE_LINE_PX);
  if (atBottom) return setCurrent(lowest(all));                  // 맨 아래: 화면에서 가장 아래 섹션
  if (!passed.length) return setCurrent(tops.indexOf(Math.min(...tops)));   // 아직 아무것도 안 지남: 맨 위 섹션
  setCurrent(lowest(passed));
}
let navFrame = 0;
window.addEventListener("scroll", () => {
  cancelAnimationFrame(navFrame);
  navFrame = requestAnimationFrame(syncNavigation);   // 스크롤 한 번에 여러 번 계산하지 않게
}, { passive: true });
window.addEventListener("hashchange", syncNavigation);
syncNavigation();

const expandTrades = document.querySelector(".expand-trades");
expandTrades.addEventListener("click", () => {
  const expanded = expandTrades.closest("section").classList.toggle("expanded");
  expandTrades.setAttribute("aria-expanded", String(expanded));
  expandTrades.textContent = expanded ? "접기 ‹" : "전체보기 ›";
});

/* 옆·아래로 밀어서 볼 내용이 남아 있으면 그쪽 끝을 흐리게 해요 (메뉴, 표).
 * 끝까지 밀면 흐림이 사라져서, 잘린 게 아니라 "더 있다"는 걸 알 수 있어요. */
const SCROLL_END_TOLERANCE = 2;   // 소수점 픽셀 차이는 끝으로 봐요
function updateScrollHint(el) {
  el.classList.toggle("more-right", el.scrollLeft + el.clientWidth < el.scrollWidth - SCROLL_END_TOLERANCE);
  el.classList.toggle("more-bottom", el.scrollTop + el.clientHeight < el.scrollHeight - SCROLL_END_TOLERANCE);
}
const hintTargets = document.querySelectorAll(".brand-inner nav, .table-wrap");
const hintObserver = new ResizeObserver((entries) => {
  for (const entry of entries) updateScrollHint(entry.target.closest(".scroll-hint") || entry.target);
});
for (const el of hintTargets) {
  el.classList.add("scroll-hint");
  el.addEventListener("scroll", () => updateScrollHint(el), { passive: true });
  hintObserver.observe(el);
  // 표는 데이터가 나중에 채워져서, 안쪽 표 크기가 바뀔 때도 다시 확인해요
  for (const child of el.children) hintObserver.observe(child);
  updateScrollHint(el);
}
// "전체보기"를 누르면 표 높이 제한이 풀려서 흐림도 다시 계산해요
expandTrades.addEventListener("click", () => hintTargets.forEach(updateScrollHint));
