(() => {
  const input = document.querySelector("#person-search");
  const select = document.querySelector("#id_person");
  if (!input || !select) return;
  if (select.disabled) { input.disabled = true; return; }
  const options = Array.from(select.options, option => ({value: option.value, text: option.text}));
  const normalize = text => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\./g, "").toLowerCase();
  input.addEventListener("input", () => {
    const selected = select.value;
    const query = normalize(input.value);
    const matches = options.filter(option => !option.value || normalize(option.text).includes(query));
    select.replaceChildren(...matches.map(option => {
      const node = document.createElement("option");
      node.value = option.value;
      node.textContent = option.text;
      return node;
    }));
    select.value = matches.some(option => option.value === selected) ? selected : "";
    document.querySelector("#person-search-status").textContent = matches.filter(option => option.value).length + " trabajadores disponibles para seleccionar.";
  });
})();