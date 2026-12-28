"""Ponte para o WhatsApp Desktop (app do Windows).

O app é o WhatsApp Web rodando dentro de um WebView2. Com a depuração remota ligada só
para ele (veja o README), este módulo se conecta pelo protocolo do DevTools e injeta os
mesmos scripts da extensão (page-hook.js + content.js + content.css). O áudio volta pelo
próprio canal do DevTools, sem passar por HTTP.
"""

import base64
import json
import threading
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

EXT = Path(__file__).resolve().parent.parent / "extension"
BINDING = "wtBridge"

# Substitui chrome.runtime / chrome.storage, que só existem dentro de uma extensão.
SHIM = r"""
(() => {
  if (window.__wtInstalled) return;
  window.__wtInstalled = true;

  // Sem o servidor rodando, ninguém recebe o pedido: sem confirmação (__wtAck) a tempo,
  // responde com erro em vez de deixar o botão esperando para sempre.
  const ACK_TIMEOUT = 5000;
  const OFFLINE = "Servidor local desligado. Rode \"npm start\" na pasta do projeto e tente de novo.";
  const pending = new Map(); // id -> { resolve, timer }
  const finish = (id, res) => {
    const p = pending.get(id);
    if (p) { pending.delete(id); clearTimeout(p.timer); p.resolve(res); }
  };
  window.__wtResolve = finish;
  window.__wtAck = (id) => {
    const p = pending.get(id);
    if (p) clearTimeout(p.timer);
  };
  // Chamado pela ponte ao (re)conectar: pedidos da conexão anterior nunca terão resposta.
  window.__wtReset = () => {
    for (const id of [...pending.keys()]) {
      finish(id, { ok: false, error: "A conexão com o servidor caiu. Tente de novo." });
    }
  };

  const PREFIX = "wt:";
  const keyList = (k) => (k == null ? [] : Array.isArray(k) ? k : [k]);
  const chrome = {
    runtime: {
      sendMessage(msg) {
        return new Promise((resolve) => {
          const id = "r" + Date.now() + Math.random().toString(36).slice(2);
          const timer = setTimeout(() => finish(id, { ok: false, error: OFFLINE }), ACK_TIMEOUT);
          pending.set(id, { resolve, timer });
          try {
            window.%(binding)s(JSON.stringify({ id, msg }));
          } catch (_) {
            finish(id, { ok: false, error: OFFLINE });
          }
        });
      },
    },
    storage: {
      local: {
        async get(keys) {
          const out = {};
          for (const k of keyList(keys)) {
            const v = localStorage.getItem(PREFIX + k);
            if (v !== null) out[k] = JSON.parse(v);
          }
          return out;
        },
        async set(obj) {
          for (const [k, v] of Object.entries(obj)) localStorage.setItem(PREFIX + k, JSON.stringify(v));
        },
        async remove(keys) {
          for (const k of keyList(keys)) localStorage.removeItem(PREFIX + k);
        },
      },
    },
  };

  const addStyle = () => {
    const style = document.createElement("style");
    style.textContent = %(css)s;
    document.head.appendChild(style);
  };

  // ---- page-hook.js ----
%(page_hook)s

  // ---- content.js (precisa do body pronto) ----
  const runContent = () => {
    addStyle();
    (function (chrome) {
%(content)s
    })(chrome);
  };
  if (document.body) runContent();
  else document.addEventListener("DOMContentLoaded", runContent, { once: true });
})();
"""


def build_bundle() -> str:
    read = lambda name: (EXT / name).read_text(encoding="utf-8")
    return SHIM % {
        "binding": BINDING,
        "css": json.dumps(read("content.css")),
        "page_hook": read("page-hook.js"),
        "content": read("content.js"),
    }


class Bridge:
    def __init__(self, port: int, transcribe_fn, health_fn):
        self.port = port
        self.transcribe_fn = transcribe_fn  # bytes -> (text, elapsed)
        self.health_fn = health_fn
        self.ws = None
        self.send_lock = threading.Lock()
        self.next_id = 0
        self.state = None

    def log_state(self, state: str, msg: str):
        if state != self.state:
            self.state = state
            print(msg, flush=True)

    def send(self, method: str, **params):
        with self.send_lock:
            self.next_id += 1
            self.ws.send(json.dumps({"id": self.next_id, "method": method, "params": params}))

    def find_page(self):
        url = f"http://127.0.0.1:{self.port}/json"
        with urllib.request.urlopen(url, timeout=2) as res:
            targets = json.load(res)
        for t in targets:
            if t.get("type") == "page" and "web.whatsapp.com" in t.get("url", ""):
                return t["webSocketDebuggerUrl"]
        return None

    def handle(self, payload: str, context_id: int):
        req = json.loads(payload)
        msg = req["msg"]
        try:
            if msg.get("type") == "transcribe":
                text, elapsed = self.transcribe_fn(base64.b64decode(msg["audio"]))
                result = {"ok": True, "text": text, "elapsed": elapsed}
            elif msg.get("type") == "health":
                result = {"ok": True, **self.health_fn()}
            else:
                result = {"ok": False, "error": "Mensagem desconhecida"}
        except Exception as e:
            result = {"ok": False, "error": str(e)}
        expr = f"window.__wtResolve({json.dumps(req['id'])}, {json.dumps(result)})"
        self.send("Runtime.evaluate", expression=expr, contextId=context_id)

    def serve(self, ws_url: str):
        bundle = build_bundle()
        with connect(ws_url, max_size=None, open_timeout=5) as ws:
            self.ws = ws
            self.send("Runtime.enable")
            self.send("Page.enable")
            self.send("Runtime.addBinding", name=BINDING)
            self.send("Page.addScriptToEvaluateOnNewDocument", source=bundle)
            self.send("Runtime.evaluate", expression=bundle)
            # Libera botões que ficaram esperando enquanto o servidor estava desligado.
            self.send("Runtime.evaluate", expression="window.__wtReset && window.__wtReset()")
            self.log_state("connected", "WhatsApp Desktop conectado: botões injetados no app.")
            for raw in ws:
                ev = json.loads(raw)
                if ev.get("method") == "Runtime.bindingCalled" and ev["params"]["name"] == BINDING:
                    p = ev["params"]
                    # Confirma o recebimento na hora; a transcrição em si pode demorar.
                    req_id = json.loads(p["payload"])["id"]
                    self.send(
                        "Runtime.evaluate",
                        expression=f"window.__wtAck && window.__wtAck({json.dumps(req_id)})",
                        contextId=p["executionContextId"],
                    )
                    threading.Thread(
                        target=self.handle, args=(p["payload"], p["executionContextId"]), daemon=True
                    ).start()

    def loop(self):
        while True:
            try:
                ws_url = self.find_page()
                if ws_url:
                    self.serve(ws_url)
                    self.log_state("lost", "Conexão com o WhatsApp Desktop perdida, tentando de novo...")
                else:
                    self.log_state("no-page", "WhatsApp Desktop aberto, mas sem a página do WhatsApp ainda.")
            except OSError:
                self.log_state(
                    "off",
                    f"WhatsApp Desktop não encontrado na porta {self.port} "
                    "(app fechado ou depuração não ativada; veja o README).",
                )
            except Exception as e:
                self.log_state("error:" + type(e).__name__, f"Ponte com o app: {e!r}")
            time.sleep(3)

    def start(self):
        threading.Thread(target=self.loop, daemon=True, name="wt-app-bridge").start()
