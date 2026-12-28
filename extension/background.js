const SERVER = "http://127.0.0.1:8765";

function fromBase64(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes;
}

async function transcribe(audioB64) {
  let res;
  try {
    res = await fetch(SERVER + "/transcribe", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: fromBase64(audioB64),
    });
  } catch (_) {
    throw new Error("Servidor local desligado. Rode \"npm start\" na pasta do projeto.");
  }
  if (!res.ok) throw new Error("Servidor respondeu " + res.status + ": " + (await res.text()));
  return res.json();
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "transcribe") {
    transcribe(msg.audio)
      .then((r) => sendResponse({ ok: true, text: r.text, elapsed: r.elapsed }))
      .catch((e) => sendResponse({ ok: false, error: e.message }));
    return true;
  }
  if (msg.type === "health") {
    fetch(SERVER + "/health")
      .then((r) => r.json())
      .then((r) => sendResponse({ ok: true, ...r }))
      .catch(() => sendResponse({ ok: false }));
    return true;
  }
});
