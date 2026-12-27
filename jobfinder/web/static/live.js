// Keeps any element with data-live="<url>" refreshed every few seconds so agent
// progress appears without reloading. Pauses while the user is typing in a form.
(function () {
  const INTERVAL = 5000;
  function busy() {
    const a = document.activeElement;
    return a && ["INPUT", "TEXTAREA", "SELECT"].includes(a.tagName);
  }
  async function refresh(el) {
    if (busy() || document.hidden) return;
    try {
      const r = await fetch(el.dataset.live, { cache: "no-store" });
      if (!r.ok) return;
      const html = await r.text();
      if (html !== el.dataset.last) { el.innerHTML = html; el.dataset.last = html; }
      const dot = document.getElementById("live-dot");
      if (dot) dot.textContent = "● live · updated " + new Date().toLocaleTimeString();
    } catch (e) { /* server restarting; try again next tick */ }
  }
  document.querySelectorAll("[data-live]").forEach(el => {
    setInterval(() => refresh(el), INTERVAL);
  });
})();
