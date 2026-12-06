(() => {
  const Audio = window.AudioContext || window.webkitAudioContext;
  const preference = "controlevento-sound";
  const toggle = document.querySelector("#sound-toggle");
  if (!Audio || !toggle) return;
  let context;
  let muted = localStorage.getItem(preference) === "off";
  let submitting = false;

  function updateToggle() {
    toggle.textContent = muted ? "Sonido apagado" : "Sonido activo";
    toggle.setAttribute("aria-pressed", String(!muted));
  }
  function unlock() {
    if (muted) return;
    try {
      context ??= new Audio();
      context.resume().catch(() => {});
    } catch {
      // La confirmación visual permanece disponible sin audio.
    }
  }
  function play(rejected) {
    if (muted || context?.state !== "running") return false;
    const tone = context.createOscillator();
    const volume = context.createGain();
    const now = context.currentTime;
    tone.type = rejected ? "triangle" : "sine";
    tone.frequency.setValueAtTime(rejected ? 330 : 620, now);
    tone.frequency.setValueAtTime(rejected ? 210 : 880, now + 0.09);
    volume.gain.setValueAtTime(0.12, now);
    volume.gain.exponentialRampToValueAtTime(0.001, now + 0.19);
    tone.connect(volume).connect(context.destination);
    tone.start(now);
    tone.stop(now + 0.2);
    return true;
  }

  toggle.hidden = false;
  updateToggle();
  toggle.addEventListener("click", () => {
    muted = !muted;
    localStorage.setItem(preference, muted ? "off" : "on");
    updateToggle();
    unlock();
  });
  document.addEventListener("pointerdown", unlock);
  document.addEventListener("keydown", unlock);

  async function submitWithSound(form) {
    if (submitting) return;
    submitting = true;
    const buttons = [...form.querySelectorAll("button[type=submit], button:not([type])")];
    buttons.forEach(button => { button.disabled = true; });
    try {
      // Un campo llamado action puede ocultar la propiedad form.action.
      const target = form.getAttribute("action") || location.href;
      const response = await fetch(target, { method: "POST", body: new FormData(form) });
      if (!response.ok || new URL(response.url).origin !== location.origin) throw new Error();
      const html = await response.text();
      const page = new DOMParser().parseFromString(html, "text/html");
      const rejected = Boolean(page.querySelector(".notice.sound-rejected"));
      if ((rejected || page.querySelector(".notice.sound-success")) && play(rejected)) {
        await new Promise(resolve => setTimeout(resolve, 210));
      }
      history.replaceState(null, "", response.url);
      document.dispatchEvent(new Event("service-page-replace"));
      document.open();
      document.write(html);
      document.close();
    } catch {
      const error = document.createElement("p");
      error.className = "notice error";
      error.setAttribute("role", "alert");
      error.textContent = "No se pudo confirmar la respuesta. Revisa los registros antes de reintentar.";
      (form.closest("details") || form).before(error);
      buttons.forEach(button => { button.disabled = false; });
      submitting = false;
    }
  }

  const lookup = document.querySelector("#lookup-form");
  lookup?.addEventListener("submit", event => {
    event.preventDefault();
    submitWithSound(lookup);
  });
  window.submitWithServiceSound = submitWithSound;
})();
