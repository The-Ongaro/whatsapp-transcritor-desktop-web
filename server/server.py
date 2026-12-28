"""Servidor local de transcrição para a extensão WhatsApp Transcritor.

Recebe o áudio bruto (ogg/opus do WhatsApp) via POST /transcribe e devolve o texto.
Escuta apenas em 127.0.0.1 — nada sai do computador.
"""

import io
import os
import time

import av
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from faster_whisper import WhisperModel

MODEL_NAME = os.environ.get("WT_MODEL", "large-v3-turbo")
LANGUAGE = os.environ.get("WT_LANGUAGE", "pt")
CPU_THREADS = int(os.environ.get("WT_THREADS", str(os.cpu_count() or 4)))
MAX_BYTES = 50 * 1024 * 1024

print(f"Carregando modelo '{MODEL_NAME}' (primeira vez faz download)...", flush=True)
model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8", cpu_threads=CPU_THREADS)
print("Modelo pronto.", flush=True)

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


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_NAME, "language": LANGUAGE}


@app.post("/transcribe")
async def transcribe(request: Request):
    origin = request.headers.get("origin", "")
    if origin and not origin.startswith("chrome-extension://"):
        raise HTTPException(status_code=403, detail="Origem não permitida")

    audio = await request.body()
    if not audio:
        raise HTTPException(status_code=400, detail="Áudio vazio")
    if len(audio) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Áudio grande demais")

    try:
        samples = decode_audio(audio)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Não consegui decodificar o áudio: {e}")

    started = time.perf_counter()
    segments, info = model.transcribe(
        samples,
        language=LANGUAGE or None,
        beam_size=5,
        vad_filter=True,
    )
    text = " ".join(s.text.strip() for s in segments).strip()
    elapsed = time.perf_counter() - started

    print(f"Transcrito {info.duration:.1f}s de áudio em {elapsed:.1f}s", flush=True)
    return {"text": text, "duration": info.duration, "elapsed": elapsed}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("WT_PORT", "8765")), log_level="warning")
