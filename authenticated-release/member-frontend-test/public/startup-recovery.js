// Runs before the app bundle, including when that bundle cannot be loaded.
(() => {
  const key = "medtek-bundle-retry";
  const cooldown = 60_000;

  function showRecovery() {
    const status = document.getElementById("medtek-boot-status");
    if (status) status.hidden = true;
    const panel = document.getElementById("startup-recovery");
    if (panel) panel.hidden = false;
  }

  function recover() {
    try {
      const previous = Number(window.sessionStorage.getItem(key) || 0);
      const now = Date.now();
      if (!previous || now - previous > cooldown) {
        window.sessionStorage.setItem(key, String(now));
        const url = new URL(window.location.href);
        url.searchParams.set("__medtek_refresh", String(now));
        window.location.replace(url.toString());
        return;
      }
    } catch {
      // Storage may be unavailable. Offer a manual refresh without looping.
    }
    showRecovery();
  }

  window.addEventListener("vite:preloadError", (event) => {
    event.preventDefault();
    recover();
  });
  window.addEventListener("error", (event) => {
    const target = event.target;
    if (target instanceof HTMLScriptElement && target.src) {
      const url = new URL(target.src, window.location.href);
      if (url.origin === window.location.origin && url.pathname.startsWith("/assets/")) {
        recover();
      }
    }
    if (event instanceof ErrorEvent && document.getElementById("medtek-boot-status")) {
      showRecovery();
    }
  }, true);
  window.addEventListener("unhandledrejection", () => {
    if (document.getElementById("medtek-boot-status")) showRecovery();
  });
  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("startup-retry")?.addEventListener("click", () => {
      const url = new URL(window.location.href);
      url.searchParams.delete("__medtek_refresh");
      window.location.replace(url.toString());
    });
  });
})();
