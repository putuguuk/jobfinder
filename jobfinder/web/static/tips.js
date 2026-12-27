// Friendly tooltips: any element with data-tip="..." shows a hint on hover or
// keyboard focus. Positioned to stay on screen. Works for content that the live
// refresh swaps in, because it listens at the document level.
(function () {
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.setAttribute("role", "tooltip");
  document.body.appendChild(tip);
  let current = null;

  function show(el) {
    current = el;
    tip.textContent = el.dataset.tip;
    tip.style.display = "block";
    const r = el.getBoundingClientRect();
    const t = tip.getBoundingClientRect();
    let left = r.left + r.width / 2 - t.width / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - t.width - 8));
    let top = r.top - t.height - 8;
    if (top < 8) top = r.bottom + 8;           // no room above: show below
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }
  function hide() { current = null; tip.style.display = "none"; }

  document.addEventListener("mouseover", e => {
    const el = e.target.closest("[data-tip]");
    if (el && el !== current) show(el); else if (!el && current) hide();
  });
  document.addEventListener("focusin", e => {
    const el = e.target.closest("[data-tip]");
    if (el) show(el);
  });
  document.addEventListener("focusout", hide);
  window.addEventListener("scroll", hide, true);
})();
