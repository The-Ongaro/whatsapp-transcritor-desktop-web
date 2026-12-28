"""Servidor local de transcrição para a extensão WhatsApp Transcritor.

Recebe o áudio bruto (ogg/opus do WhatsApp) via POST /transcribe e devolve o texto.
Escuta apenas em 127.0.0.1 — nada sai do computador.
"""

import io
import os
import threading
import time

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import av
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from faster_whisper import WhisperModel

DEFAULT_MODEL = os.environ.get("WT_MODEL", "large-v3-turbo")
ALLOWED_MODELS = {"small", "medium", "large-v3-turbo", "large-v3"}
LANGUAGE = os.environ.get("WT_LANGUAGE", "pt")
CPU_THREADS = int(os.environ.get("WT_THREADS", str(os.cpu_count() or 4)))
MAX_BYTES = 50 * 1024 * 1024

# Texto opcional de contexto para o Whisper. Desligado por padrão: em áudios curtos
# ou com ruído ele faz o modelo inventar frases.
INITIAL_PROMPT = os.environ.get("WT_PROMPT", "")

_models: dict[str, WhisperModel] = {}
_models_lock = threading.Lock()
_run_lock = threading.Lock()  # um áudio por vez: usar todos os núcleos em cada um é mais rápido


def get_model(name: str) -> WhisperModel:
    with _models_lock:
        if name not in _models:
            print(f"Carregando modelo '{name}' (primeira vez faz download)...", flush=True)
            _models[name] = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=CPU_THREADS)
            print(f"Modelo '{name}' pronto.", flush=True)
        return _models[name]


get_model(DEFAULT_MODEL)
print("Servidor pronto em http://127.0.0.1:8765", flush=True)

app = FastAPI(title="WhatsApp Transcritor")

# Só a extensão (origem chrome-extension://) pode chamar o servidor; sites comuns não.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^chrome-extension://[a-p]{32}$",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def decode_audio(data: bytes, sampling_rate: int = 16000) -> np.ndarray:
    """Decodifica qualquer formato (ogg/opus do WhatsApp, mp3, m4a...) para float32 mono 16 kHz."""
    resampler = av.AudioResampler(format="s16", layout="mono", rate=sampling_rate)
    chunks = []
    with av.open(io.BytesIO(data), mode="r") as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def run_transcription(samples: np.ndarray, model_name: str):
    model = get_model(model_name)
    with _run_lock:
        started = time.perf_counter()
        segments, info = model.transcribe(
            samples,
            language=LANGUAGE or None,
            beam_size=5,
            initial_prompt=INITIAL_PROMPT or None,
            # Não "puxa" o texto anterior para o próximo trecho: evita frases inventadas em loop.
            condition_on_previous_text=False,
            vad_filter=True,
        )
        # Descarta trechos que o próprio modelo acha que não são fala.
        text = " ".join(
            s.text.strip() for s in segments if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0)
        ).strip()
        return text, info.duration, time.perf_counter() - started


@app.get("/health")
def health():
    return {"status": "ok", "model": DEFAULT_MODEL, "loaded": sorted(_models), "language": LANGUAGE}


@app.post("/transcribe")
async def transcribe(request: Request, model: str | None = None):
    origin = request.headers.get("origin", "")
    if origin and not origin.startswith("chrome-extension://"):
        raise HTTPException(status_code=403, detail="Origem não permitida")

    model_name = model or DEFAULT_MODEL
    if model_name not in ALLOWED_MODELS:
        raise HTTPException(status_code=400, detail=f"Modelo inválido: {model_name}")

    audio = await request.body()
    if not audio:
        raise HTTPException(status_code=400, detail="Áudio vazio")
    if len(audio) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Áudio grande demais")

    try:
        samples = decode_audio(audio)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Não consegui decodificar o áudio: {e}")

    print(f"Recebido: {len(audio) / 1024:.0f} KB, {len(samples) / 16000:.1f}s de áudio", flush=True)
    text, duration, elapsed = await run_in_threadpool(run_transcription, samples, model_name)
    print(f"[{model_name}] transcrito em {elapsed:.1f}s ({len(text)} caracteres)", flush=True)
    return {"text": text, "duration": duration, "elapsed": elapsed, "model": model_name}


def transcribe_bytes(audio: bytes):
    """Usado pela ponte do WhatsApp Desktop (app_bridge.py)."""
    if len(audio) > MAX_BYTES:
        raise ValueError("Áudio grande demais")
    samples = decode_audio(audio)
    print(f"[app] Recebido: {len(audio) / 1024:.0f} KB, {len(samples) / 16000:.1f}s de áudio", flush=True)
    text, _duration, elapsed = run_transcription(samples, DEFAULT_MODEL)
    print(f"[app] [{DEFAULT_MODEL}] transcrito em {elapsed:.1f}s ({len(text)} caracteres)", flush=True)
    return text, elapsed


if __name__ == "__main__":
    import uvicorn

    # Ponte com o WhatsApp Desktop. WT_DEBUG_PORT=0 desliga.
    debug_port = int(os.environ.get("WT_DEBUG_PORT", "9333"))
    if debug_port:
        from app_bridge import Bridge

        Bridge(debug_port, transcribe_bytes, health).start()

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("WT_PORT", "8765")), log_level="warning")
