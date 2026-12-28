const dot = document.getElementById("dot");
const status = document.getElementById("status");
const info = document.getElementById("info");

chrome.runtime.sendMessage({ type: "health" }, (r) => {
  if (r && r.ok) {
    dot.className = "dot ok";
    status.textContent = "Servidor local ativo";
    info.textContent = `Modelo: ${r.model} · Idioma: ${r.language}`;
  } else {
    dot.className = "dot off";
    status.textContent = "Servidor local desligado";
    info.textContent = 'Rode "npm start" na pasta do projeto.';
  }
});

document.getElementById("clear").onclick = async () => {
  const all = await chrome.storage.local.get(null);
  await chrome.storage.local.remove(Object.keys(all).filter((k) => k.startsWith("t:") || k.startsWith("h:")));
  info.textContent = "Transcrições salvas apagadas.";
};
