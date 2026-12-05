const sectionLinks = document.querySelectorAll(".brand-inner nav a");
function syncNavigation() {
  const current = location.hash || "#overview";
  for (const link of sectionLinks) {
    if (link.hash === current) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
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
