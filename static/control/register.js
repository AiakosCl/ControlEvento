(() => {
  const dialog = document.querySelector("#confirmation");
  let pending = null;
  for (const form of document.querySelectorAll(".redemption-form")) {
    form.addEventListener("submit", event => {
      event.preventDefault();
      pending = form;
      document.querySelector("#confirmation-title").textContent = form.dataset.label + ": " + form.elements.quantity.value + " cupo(s)";
      dialog.returnValue = "";
      dialog.showModal();
    });
  }
  dialog.addEventListener("close", () => {
    if (dialog.returnValue !== "confirm" || !pending) return;
    for (const button of document.querySelectorAll(".redemption-form button")) button.disabled = true;
    pending.querySelector("button").textContent = "Confirmando…";
    pending.submit();
  });
})();
