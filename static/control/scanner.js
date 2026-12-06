(() => {
  const start = document.querySelector("#scan-start");
  if (!start) return;
  const video = document.querySelector("#camera");
  const box = document.querySelector("#scanner");
  const status = document.querySelector("#scan-status");
  const selector = document.querySelector("#qr-camera");
  const zoom = document.querySelector("#qr-zoom");
  const torch = document.querySelector("#qr-torch");
  const photo = document.querySelector("#qr-photo");
  const photoButton = document.querySelector("#qr-photo-button");
  let stream, controls, guidance, selectedCamera;
  let generation = 0;

  function stop() {
    generation += 1;
    clearTimeout(guidance);
    controls?.stop();
    stream?.getTracks().forEach(track => track.stop());
    controls = stream = undefined;
    video.srcObject = null;
    box.hidden = true;
    start.disabled = false;
    photoButton.disabled = false;
    torch.setAttribute("aria-pressed", "false");
  }

  function found(value) {
    stop();
    const input = document.querySelector("#rut");
    if (value.length > Number(input.maxLength) && input.maxLength > 0) {
      status.textContent = "Código demasiado largo. Usa el registro manual.";
      return;
    }
    input.value = value;
    status.textContent = "Código leído. Buscando inscripción…";
    document.querySelector("#lookup-form").requestSubmit();
  }

  async function apply(track, values) {
    if (!track?.applyConstraints) return false;
    try {
      await track.applyConstraints({advanced: [values]});
      return true;
    } catch {
      return false;
    }
  }

  async function setupControls(track, current) {
    const capabilities = track.getCapabilities?.() || {};
    const settings = track.getSettings?.() || {};
    document.querySelector("#qr-zoom-option").hidden = !capabilities.zoom || capabilities.zoom.max <= capabilities.zoom.min;
    if (capabilities.zoom) {
      const {min, max, step} = capabilities.zoom;
      Object.assign(zoom, {min, max, step: step || "any", value: settings.zoom ?? min});
    }
    torch.hidden = capabilities.torch !== true;
    if (capabilities.focusMode?.includes("continuous")) void apply(track, {focusMode: "continuous"});

    const cameras = await navigator.mediaDevices.enumerateDevices().catch(() => []);
    if (current !== generation) return;
    const inputs = cameras.filter(device => device.kind === "videoinput" && device.deviceId);
    const activeId = settings.deviceId || selectedCamera;
    const automatic = new Option("Selección automática", "");
    selector.replaceChildren(automatic, ...inputs.map((device, index) =>
      new Option(device.label || `Cámara ${index + 1}`, device.deviceId)));
    selector.value = inputs.some(device => device.deviceId === activeId) ? activeId : "";
    document.querySelector("#qr-camera-option").hidden = inputs.length < 2;
  }

  async function openCamera() {
    stop();
    const current = generation;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      status.textContent = "La cámara necesita HTTPS. También puedes elegir una foto o digitar el RUT.";
      return;
    }
    if (!window.ZXingBrowser) {
      status.textContent = "El lector no está disponible. Digita el RUT.";
      return;
    }
    start.disabled = true;
    box.hidden = false;
    status.textContent = "Abriendo cámara…";
    document.querySelector("#qr-camera-option").hidden = true;
    document.querySelector("#qr-zoom-option").hidden = true;
    torch.hidden = true;
    try {
      const target = selectedCamera ? {deviceId: {exact: selectedCamera}} : {facingMode: {ideal: "environment"}};
      const candidate = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {...target, width: {ideal: 1920}, height: {ideal: 1080}},
      });
      if (current !== generation) {
        candidate.getTracks().forEach(track => track.stop());
        return;
      }
      stream = candidate;
      video.srcObject = candidate;
      await video.play();
      if (current !== generation) return;
      const reader = new ZXingBrowser.BrowserQRCodeReader(undefined, {delayBetweenScanAttempts: 160});
      status.textContent = "Encuadra el QR completo y mantén la cédula quieta.";
      guidance = setTimeout(() => {
        if (current === generation) {
          status.textContent = "Si se ve borroso, aleja un poco la cédula o cambia de cámara. También puedes probar con una foto.";
        }
      }, 7000);
      void setupControls(candidate.getVideoTracks()[0], current).catch(() => {});
      // El componente cierra su propio stream al cambiar de lente o de pantalla.
      const resultControls = await reader.decodeFromVideoElement(video, (result, error, activeControls) => {
        if (current !== generation) {
          activeControls?.stop();
        } else if (result) {
          controls = activeControls;
          found(result.getText());
        }
      });
      if (current === generation) controls = resultControls;
      else resultControls.stop();
    } catch {
      if (current === generation) {
        stop();
        selectedCamera = undefined;
        status.textContent = "No se pudo abrir la cámara. Revisa el permiso, elige una foto o digita el RUT.";
      }
    }
  }

  function readImage(file) {
    const url = URL.createObjectURL(file);
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => { URL.revokeObjectURL(url); resolve(image); };
      image.onerror = () => { URL.revokeObjectURL(url); reject(new Error("Imagen no compatible")); };
      image.src = url;
    });
  }

  function decodePhoto(image) {
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", {willReadFrequently: true});
    const reader = new ZXingBrowser.BrowserQRCodeReader();
    const width = image.naturalWidth;
    const height = image.naturalHeight;
    const center = Math.min(width, height) * 0.65;
    const crops = [[0, 0, width, height], [(width - center) / 2, (height - center) / 2, center, center]];
    for (const [x, y, w, h] of crops) {
      for (const maxSide of [1500, 2400]) {
        const scale = Math.min(1, maxSide / Math.max(w, h));
        canvas.width = Math.max(1, Math.round(w * scale));
        canvas.height = Math.max(1, Math.round(h * scale));
        ctx.fillStyle = "white";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(image, x, y, w, h, 0, 0, canvas.width, canvas.height);
        try {
          return reader.decodeFromCanvas(canvas).getText();
        } catch {
          // La versión compacta de ZXing no conserva los nombres de sus errores.
          // Intenta la siguiente escala o recorte antes de pedir otra foto.
        }
        if (scale === 1) break;
      }
    }
    return null;
  }

  start.addEventListener("click", openCamera);
  document.querySelector("#scan-stop").addEventListener("click", () => {
    stop();
    status.textContent = "Cámara cerrada.";
  });
  selector.addEventListener("change", () => {
    selectedCamera = selector.value;
    void openCamera();
  });
  zoom.addEventListener("change", async () => {
    const track = stream?.getVideoTracks()[0];
    await apply(track, {zoom: Number(zoom.value)});
    if (track === stream?.getVideoTracks()[0]) zoom.value = track?.getSettings?.().zoom ?? zoom.value;
  });
  torch.addEventListener("click", async () => {
    const track = stream?.getVideoTracks()[0];
    const on = torch.getAttribute("aria-pressed") === "false";
    if (await apply(track, {torch: on}) && track === stream?.getVideoTracks()[0]) {
      torch.setAttribute("aria-pressed", String(track.getSettings?.().torch ?? on));
    }
  });
  photoButton.addEventListener("click", () => photo.click());
  photo.addEventListener("change", async () => {
    const file = photo.files[0];
    photo.value = "";
    if (!file) return;
    stop();
    if (file.size > 15 * 1024 * 1024) {
      status.textContent = "Elige una foto de hasta 15 MB.";
      return;
    }
    const current = generation;
    photoButton.disabled = true;
    status.textContent = "Leyendo foto en este dispositivo…";
    try {
      const image = await readImage(file);
      if (current !== generation) return;
      const result = decodePhoto(image);
      if (result) found(result);
      else status.textContent = "No se pudo leer el QR. Prueba con una foto nítida del código completo.";
    } catch {
      if (current === generation) status.textContent = "No se pudo procesar la foto. Prueba con una imagen JPG o PNG, o digita el RUT.";
    } finally {
      if (current === generation) photoButton.disabled = false;
    }
  });
  window.addEventListener("pagehide", stop);
  document.addEventListener("service-page-replace", stop);
  if (start.dataset.autoStart === "1") start.click();
})();
