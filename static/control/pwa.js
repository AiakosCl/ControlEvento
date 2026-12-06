(() => {
  const install = document.querySelector("#pwa-install");
  const guide = document.querySelector("#pwa-install-help");
  const offline = document.querySelector("#pwa-offline-notice");
  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/service-worker.js").catch(() => {});
  }
  function updateConnectionNotice() {
    if (offline) offline.hidden = navigator.onLine;
  }
  updateConnectionNotice();
  window.addEventListener("online", updateConnectionNotice);
  window.addEventListener("offline", updateConnectionNotice);

  if (!install || !guide || matchMedia("(display-mode: standalone)").matches || navigator.standalone) return;
  let prompt;
  install.hidden = false;
  window.addEventListener("beforeinstallprompt", event => {
    event.preventDefault();
    prompt = event;
  });
  install.addEventListener("click", async () => {
    if (!prompt) {
      guide.hidden = !guide.hidden;
      install.setAttribute("aria-expanded", String(!guide.hidden));
      return;
    }
    const pending = prompt;
    prompt = undefined;
    try {
      await pending.prompt();
    } catch {
      guide.hidden = false;
      install.setAttribute("aria-expanded", "true");
    }
  });
  window.addEventListener("appinstalled", () => {
    install.hidden = guide.hidden = true;
  });
})();
