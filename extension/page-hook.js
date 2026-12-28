// Roda no contexto da própria página (world: MAIN) para enxergar os áudios que o
// WhatsApp Web já baixou e descriptografou. Conversa com content.js via postMessage.
(() => {
  const audioBlobs = new Map(); // blob URL -> Blob
  let lastSrc = null;
  let pendingCapture = null; // { id, timer }

  const origCreateObjectURL = URL.createObjectURL;
  URL.createObjectURL = function (obj) {
    const url = origCreateObjectURL.apply(this, arguments);
    try {
      if (obj instanceof Blob && /^(audio|video)\//.test(obj.type)) audioBlobs.set(url, obj);
    } catch (_) {}
    return url;
  };

  const origRevoke = URL.revokeObjectURL;
  URL.revokeObjectURL = function (url) {
    // Mantém o blob do último áudio tocado para o botão "último áudio".
    if (url !== lastSrc) audioBlobs.delete(url);
    return origRevoke.apply(this, arguments);
  };

  function reply(msg, transfer) {
    window.postMessage({ source: "wt-page", ...msg }, location.origin, transfer || []);
  }

  async function readAudio(src) {
    const blob = audioBlobs.get(src);
    if (blob) return blob.arrayBuffer();
    const res = await fetch(src);
    return res.arrayBuffer();
  }

  function waitForSrc(el, timeoutMs) {
    return new Promise((resolve) => {
      const start = Date.now();
      (function check() {
        const src = el.currentSrc || el.src;
        if (src) return resolve(src);
        if (Date.now() - start > timeoutMs) return resolve(null);
        setTimeout(check, 100);
      })();
    });
  }

  async function capture(el, req, restore) {
    const src = await waitForSrc(el, 5000);
    // Para a reprodução que nós mesmos disparamos.
    el.pause();
    try { el.currentTime = 0; } catch (_) {}
    restore();
    if (!src) return reply({ type: "error", id: req.id, error: "Não encontrei a origem do áudio." });
    lastSrc = src;
    try {
      const buffer = await readAudio(src);
      reply({ type: "audio", id: req.id, buffer }, [buffer]);
    } catch (e) {
      reply({ type: "error", id: req.id, error: "Falha ao ler o áudio: " + e.message });
    }
  }

  const origPlay = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    if (pendingCapture) {
      const req = pendingCapture;
      pendingCapture = null;
      clearTimeout(req.timer);
      const el = this;
      const { muted, volume } = el;
      el.muted = true;
      el.volume = 0;
      // Pausa no primeiro instante de reprodução, antes de qualquer som chegar à saída.
      const stopEarly = () => { el.pause(); try { el.currentTime = 0; } catch (_) {} };
      el.addEventListener("playing", stopEarly, { once: true });
      const restore = () => {
        el.removeEventListener("playing", stopEarly);
        // Restaura depois que o pause já foi processado.
        setTimeout(() => { el.muted = muted; el.volume = volume; }, 300);
      };
      const p = origPlay.apply(el, arguments);
      capture(el, req, restore);
      return p;
    }
    waitForSrc(this, 5000).then((src) => { if (src) lastSrc = src; });
    return origPlay.apply(this, arguments);
  };

  window.addEventListener("message", async (ev) => {
    if (ev.source !== window || !ev.data || ev.data.source !== "wt-content") return;
    const { type, id } = ev.data;

    if (type === "arm-capture") {
      // O content.js vai clicar no play logo em seguida; o próximo play() é nosso.
      const timer = setTimeout(() => {
        if (pendingCapture && pendingCapture.id === id) {
          pendingCapture = null;
          reply({ type: "error", id, error: "O áudio não começou a tocar (tempo esgotado)." });
        }
      }, 20000);
      pendingCapture = { id, timer };
      reply({ type: "armed", id });
    } else if (type === "last-played") {
      if (!lastSrc) return reply({ type: "error", id, error: "Nenhum áudio tocado ainda. Dê play em um áudio primeiro." });
      try {
        const buffer = await readAudio(lastSrc);
        reply({ type: "audio", id, buffer }, [buffer]);
      } catch (e) {
        reply({ type: "error", id, error: "Falha ao ler o último áudio: " + e.message });
      }
    }
  });
})();
