(() => {
  const start = document.querySelector("#scan-start");
  const stop = document.querySelector("#scan-stop");
  const box = document.querySelector("#scanner");
  const video = document.querySelector("#camera");
  const status = document.querySelector("#scan-status");
  let controls = null, reader = null, generation = 0;
  function close() {
    generation++;
    controls?.stop();
    controls = null;
    if (video.srcObject) for (const track of video.srcObject.getTracks()) track.stop();
    video.srcObject = null;
    box.hidden = true;
    start.disabled = false;
  }
  start.addEventListener("click", async () => {
    const current = ++generation;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      status.textContent = "La cámara necesita HTTPS o localhost. Puedes digitar el RUT.";
      return;
    }
    if (!window.ZXingBrowser) {
      status.textContent = "El lector no está disponible. Digita el RUT.";
      return;
    }
    start.disabled = true;
    box.hidden = false;
    status.textContent = "Apunta al QR de la cédula. También puedes cerrar la cámara y digitar el RUT.";
    try {
      reader = new ZXingBrowser.BrowserQRCodeReader();
      const resultControls = await reader.decodeFromConstraints(
        {video: {facingMode: {ideal: "environment"}}, audio: false}, video,
        (result, error, activeControls) => {
          if (current !== generation) { activeControls?.stop(); return; }
          if (!result) return;
          document.querySelector("#rut").value = result.getText();
          controls = activeControls;
          close();
          status.textContent = "Código leído. Buscando inscripción…";
          document.querySelector("#lookup-form").requestSubmit();
        }
      );
      if (current !== generation) resultControls.stop();
      else controls = resultControls;
    } catch {
      if (current === generation) {
        close();
        status.textContent = "No se pudo abrir la cámara. Revisa el permiso o digita el RUT.";
      }
    }
  });
  stop.addEventListener("click", () => {close(); status.textContent = "Cámara cerrada.";});
  window.addEventListener("pagehide", close);
  document.addEventListener("service-page-replace", close);
  if (start.dataset.autoStart === "1") start.click();
})();
