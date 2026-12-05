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
