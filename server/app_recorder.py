"""Transcritor para o WhatsApp Desktop (app do Windows).

A extensão não entra no app, então aqui gravamos o som que sai do PC (WASAPI loopback)
enquanto o áudio toca no WhatsApp e mandamos a gravação para o servidor local.
Precisa do servidor ligado (npm start).
"""

import io
import json
import os
import threading
import tkinter as tk
import urllib.error
import urllib.request
import wave

import pyaudiowpatch as pyaudio

SERVER = f"http://127.0.0.1:{os.environ.get('WT_PORT', '8765')}"


class Recorder:
    """Grava o som do dispositivo de saída padrão (o que você ouve)."""

    def __init__(self):
        self.pa = pyaudio.PyAudio()
        self.frames: list[bytes] = []
        self.stream = None

    def start(self):
        dev = self.pa.get_default_wasapi_loopback()
        self.channels = dev["maxInputChannels"]
        self.rate = int(dev["defaultSampleRate"])
        self.device_name = dev["name"]
        self.frames = []

        def callback(data, _count, _time, _status):
            self.frames.append(data)
            return (None, pyaudio.paContinue)

        self.stream = self.pa.open(
            format=pyaudio.paInt16,
            channels=self.channels,
            rate=self.rate,
            input=True,
            input_device_index=dev["index"],
            frames_per_buffer=1024,
            stream_callback=callback,
        )

    def stop(self) -> bytes:
        """Para a gravação e devolve um WAV em memória."""
        self.stream.stop_stream()
        self.stream.close()
        self.stream = None
        self.seconds_recorded = sum(len(f) for f in self.frames) / (2 * self.channels * self.rate)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(self.channels)
            w.setsampwidth(2)
            w.setframerate(self.rate)
            w.writeframes(b"".join(self.frames))
        return buf.getvalue()

    def seconds(self) -> float:
        if not self.frames or not self.stream:
            return 0.0
        return sum(len(f) for f in self.frames) / (2 * self.channels * self.rate)


def transcribe(wav: bytes) -> str:
    req = urllib.request.Request(
        SERVER + "/transcribe",
        data=wav,
        headers={"Content-Type": "application/octet-stream"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as res:
            return json.load(res)["text"] or "(áudio sem fala reconhecível)"
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Servidor respondeu {e.code}: {e.read().decode(errors='replace')}")
    except urllib.error.URLError:
        raise RuntimeError('Servidor local desligado. Rode "npm start" na pasta do projeto.')


class App:
    def __init__(self):
        self.rec = Recorder()
        self.recording = False
        self.hidden = False

        self.root = tk.Tk()
        self.root.title("Transcritor WhatsApp")
        self.root.attributes("-topmost", True)
        self.root.geometry("380x260")
        self.root.minsize(300, 120)

        bar = tk.Frame(self.root)
        bar.pack(fill="x", padx=8, pady=(8, 4))
        self.rec_btn = tk.Button(bar, text="Gravar", width=22, bg="#25d366", command=self.toggle_record)
        self.rec_btn.pack(side="left")
        self.hide_btn = tk.Button(bar, text="Ocultar", command=self.toggle_hidden, state="disabled")
        self.hide_btn.pack(side="left", padx=4)
        self.copy_btn = tk.Button(bar, text="Copiar", command=self.copy, state="disabled")
        self.copy_btn.pack(side="left")

        self.status = tk.Label(
            self.root,
            anchor="w",
            fg="#667781",
            text="Clique em Gravar e dê play no áudio no WhatsApp.",
        )
        self.status.pack(fill="x", padx=8)

        self.text = tk.Text(self.root, wrap="word", height=8, font=("Segoe UI", 10))
        self.text.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        self.root.protocol("WM_DELETE_WINDOW", self.close)

    # ---------- Gravação ----------

    def toggle_record(self):
        if not self.recording:
            try:
                self.rec.start()
            except Exception as e:
                self.status.config(text=f"Erro ao gravar: {e}", fg="#e5534b")
                return
            self.recording = True
            self.rec_btn.config(text="⏹ Parar e transcrever", bg="#e5534b")
            self.tick()
        else:
            self.recording = False
            wav = self.rec.stop()
            if self.rec.seconds_recorded < 0.5:
                self.rec_btn.config(text="⏺ Gravar", bg="#25d366")
                self.status.config(
                    text="Nenhum som captado. O áudio tocou nesta saída de som, com volume ligado?",
                    fg="#e5534b",
                )
                return
            self.rec_btn.config(text="⏳ Transcrevendo...", state="disabled", bg="#cccccc")
            self.status.config(text="Transcrevendo...", fg="#667781")
            threading.Thread(target=self.run_transcription, args=(wav,), daemon=True).start()

    def tick(self):
        if self.recording:
            self.status.config(
                text=f"Gravando o som do PC ({self.rec.device_name}): {self.rec.seconds():.0f}s",
                fg="#e5534b",
            )
            self.root.after(500, self.tick)

    def run_transcription(self, wav: bytes):
        try:
            text, error = transcribe(wav), None
        except Exception as e:
            text, error = None, str(e)
        self.root.after(0, self.show_result, text, error)

    def show_result(self, text, error):
        self.rec_btn.config(text="⏺ Gravar", state="normal", bg="#25d366")
        if error:
            self.status.config(text=f"Erro: {error}", fg="#e5534b")
            return
        self.status.config(text="Pronto.", fg="#667781")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.hide_btn.config(state="normal")
        self.copy_btn.config(state="normal")
        self.set_hidden(False)

    # ---------- Ocultar / copiar ----------

    def set_hidden(self, hidden: bool):
        self.hidden = hidden
        if hidden:
            self.text.pack_forget()
            self.hide_btn.config(text="👁 Mostrar")
        else:
            self.text.pack(fill="both", expand=True, padx=8, pady=(4, 8))
            self.hide_btn.config(text="Ocultar")

    def toggle_hidden(self):
        self.set_hidden(not self.hidden)

    def copy(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.text.get("1.0", "end").strip())
        self.status.config(text="Copiado!", fg="#667781")

    def close(self):
        if self.recording:
            self.rec.stop()
        self.rec.pa.terminate()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()
