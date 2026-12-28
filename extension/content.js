// Injeta botões "Transcrever" nas mensagens de voz do WhatsApp Web e exibe o resultado.

// O WhatsApp muda o HTML de tempos em tempos; se os botões sumirem, ajuste aqui.
const PLAY_SELECTORS = [
  '[data-icon="audio-play"]',
  '[data-icon="ptt-play"]',
  '[data-icon^="audio-play"]',
  'button[aria-label="Reproduzir mensagem de voz"]',
  'button[aria-label="Play voice message"]',
].join(",");

const listeners = new Map(); // id -> (msg) => void

window.addEventListener("message", (ev) => {
  if (ev.source !== window || !ev.data || ev.data.source !== "wt-page") return;
  const cb = listeners.get(ev.data.id);
  if (cb) cb(ev.data);
});

// Pede um áudio ao page-hook. onArmed é chamado quando a captura está pronta
// (só então é seguro clicar no play, senão o áudio toca normalmente).
function askPage(type, id, onArmed) {
  return new Promise((resolve, reject) => {
    listeners.set(id, (msg) => {
      if (msg.type === "armed") return onArmed && onArmed();
      listeners.delete(id);
      if (msg.type === "audio") resolve(msg.buffer);
      else reject(new Error(msg.error));
    });
    window.postMessage({ source: "wt-content", type, id }, location.origin);
  });
}

function toBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}

async function transcribeBuffer(buffer) {
  const res = await chrome.runtime.sendMessage({ type: "transcribe", audio: toBase64(buffer) });
  if (!res || !res.ok) throw new Error(res ? res.error : "Sem resposta da extensão.");
  return res.text || "(áudio sem fala reconhecível)";
}

const newId = () => "wt-" + Date.now() + "-" + Math.random().toString(36).slice(2);

// ---------- Botão por mensagem ----------

function findPlayButton(container) {
  const icon = container.querySelector(PLAY_SELECTORS);
  return icon ? icon.closest("button") || icon : null;
}

function showResult(box, text, isError) {
  box.textContent = "";
  box.className = "wt-result" + (isError ? " wt-error" : "");
  box.textContent = text;
  if (!isError) {
    const copy = document.createElement("button");
    copy.className = "wt-copy";
    copy.textContent = "copiar";
    copy.onclick = (e) => {
      e.stopPropagation();
      navigator.clipboard.writeText(text);
      copy.textContent = "copiado!";
      setTimeout(() => (copy.textContent = "copiar"), 1500);
    };
    box.appendChild(copy);
  }
}

async function onTranscribeClick(container, btn, box) {
  const msgId = container.getAttribute("data-id");
  btn.disabled = true;
  box.className = "wt-result wt-loading";
  box.textContent = "Capturando áudio...";
  try {
    const playBtn = findPlayButton(container);
    if (!playBtn) throw new Error("Botão de play não encontrado (o áudio está tocando?).");
    const buffer = await askPage("arm-capture", newId(), () => playBtn.click());
    box.textContent = "Transcrevendo...";
    const text = await transcribeBuffer(buffer);
    showResult(box, text, false);
    if (msgId) chrome.storage.local.set({ ["t:" + msgId]: text });
    markDone(btn);
  } catch (e) {
    showResult(box, "Erro: " + e.message, true);
  }
  btn.disabled = false;
}

// Depois de transcrito, o botão vira "refazer" (útil para tentar com o modelo preciso).
function markDone(btn) {
  btn.textContent = "↻ Refazer";
  btn.classList.add("wt-redo");
}

function decorate(container) {
  if (container.dataset.wtDone) return;
  container.dataset.wtDone = "1";

  const bubble = container.querySelector(".message-in, .message-out") || container;
  const wrap = document.createElement("div");
  wrap.className = "wt-wrap";
  const btn = document.createElement("button");
  btn.className = "wt-btn";
  btn.textContent = "📝 Transcrever";
  const box = document.createElement("div");
  box.className = "wt-result wt-hidden";
  wrap.append(btn, box);
  bubble.appendChild(wrap);

  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    onTranscribeClick(container, btn, box);
  });

  const msgId = container.getAttribute("data-id");
  if (msgId) {
    chrome.storage.local.get("t:" + msgId).then((r) => {
      const cached = r["t:" + msgId];
      if (cached) {
        showResult(box, cached, false);
        markDone(btn);
      }
    });
  }
}

function scan() {
  document.querySelectorAll(PLAY_SELECTORS).forEach((icon) => {
    const container = icon.closest("[data-id]") || icon.closest('[role="row"]');
    if (container) decorate(container);
  });
}

new MutationObserver(() => {
  clearTimeout(scan.t);
  scan.t = setTimeout(scan, 300);
}).observe(document.body, { childList: true, subtree: true });
scan();

// ---------- Botão flutuante: "transcrever último áudio tocado" ----------
// Plano B que funciona mesmo se o WhatsApp mudar o HTML das mensagens.

const fab = document.createElement("button");
fab.className = "wt-fab";
fab.title = "Transcrever o último áudio que você tocou";
fab.textContent = "📝";
const panel = document.createElement("div");
panel.className = "wt-panel wt-hidden";
document.body.append(fab, panel);

fab.addEventListener("click", async () => {
  panel.classList.remove("wt-hidden");
  panel.className = "wt-panel wt-loading";
  panel.textContent = "Transcrevendo último áudio...";
  try {
    const buffer = await askPage("last-played", newId());
    const text = await transcribeBuffer(buffer);
    panel.className = "wt-panel";
    showResult(panel, text, false);
    panel.classList.add("wt-panel");
  } catch (e) {
    panel.className = "wt-panel";
    showResult(panel, "Erro: " + e.message, true);
    panel.classList.add("wt-panel");
  }
  const close = document.createElement("button");
  close.className = "wt-close";
  close.textContent = "×";
  close.onclick = () => panel.classList.add("wt-hidden");
  panel.prepend(close);
});
