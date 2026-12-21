"""
core/voice.py
-------------
Local, offline voice for Finley.

Text-to-speech (TTS) runs on its own background thread fed by a queue, so
speaking never blocks the aquarium. `voice.is_speaking` is True while audio is
playing (main.py uses it to blow bubbles in sync).

Backends, picked automatically (override with env BETTA_TTS=kokoro|say|pyttsx3|none):
  kokoro   Natural neural voice. Needs `pip install kokoro-onnx sounddevice` and the
           two model files in assets/voices/ (see README).
  say      macOS built-in `say` command (zero setup, very reliable on Mac).
  pyttsx3  Uses the OS voice (SAPI5 on Windows, espeak on Linux). Zero setup.
  none     Silent; replies only appear in the speech bubble.

Speech-to-text (STT) uses PyAudio to record the mic until you stop talking,
then faster-whisper to transcribe it locally. `listen_async(callback)` returns
immediately and calls callback(text) from the worker thread when done.

Env BETTA_WHISPER_MODEL picks the whisper size (tiny.en, base.en, small.en...).
"""

from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from core.paths import APP_ROOT  # noqa: E402

VOICES_DIR = APP_ROOT / "assets" / "voices"
KOKORO_MODEL = VOICES_DIR / "kokoro-v1.0.onnx"
KOKORO_VOICES = VOICES_DIR / "voices-v1.0.bin"
KOKORO_VOICE_NAME = os.environ.get("BETTA_KOKORO_VOICE", "am_puck")
WHISPER_MODEL = os.environ.get("BETTA_WHISPER_MODEL", "base.en")

# Mic recording settings
SAMPLE_RATE = 16000
CHUNK = 1024
MAX_RECORD_SECONDS = 12
SILENCE_TO_STOP = 1.1        # seconds of quiet after speech ends the recording
WAIT_FOR_SPEECH = 6.0        # give up if nobody talks within this long


class Voice:
    def __init__(self, backend: str | None = None):
        self.backend = self._pick_backend(backend or os.environ.get("BETTA_TTS", "auto"))
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._speaking = threading.Event()
        self.is_listening = False
        self.last_error: str | None = None
        self._whisper = None
        self._kokoro = None
        threading.Thread(target=self._tts_worker, name="tts", daemon=True).start()
        print(f"[voice] TTS backend: {self.backend}")

    # =========================================================================
    # Text to speech
    # =========================================================================
    @property
    def is_speaking(self) -> bool:
        return self._speaking.is_set()

    def say(self, text: str) -> None:
        """Queue text to be spoken. Returns instantly."""
        if text and self.backend != "none":
            self._queue.put(text)

    def stop(self) -> None:
        """Drop anything not yet spoken."""
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    @staticmethod
    def _pick_backend(choice: str) -> str:
        choice = choice.lower()
        if choice != "auto":
            return choice
        if KOKORO_MODEL.exists() and KOKORO_VOICES.exists():
            try:
                import kokoro_onnx  # noqa: F401
                import sounddevice  # noqa: F401
                return "kokoro"
            except ImportError:
                pass
        if sys.platform == "darwin" and shutil.which("say"):
            return "say"
        try:
            import pyttsx3  # noqa: F401
            return "pyttsx3"
        except ImportError:
            return "none"

    def _tts_worker(self) -> None:
        # Windows' speech engine is COM based; each thread must initialise COM.
        if sys.platform == "win32":
            try:
                import comtypes
                comtypes.CoInitialize()
            except Exception:
                pass
        while True:
            text = self._queue.get()
            self._speaking.set()
            try:
                self._speak_blocking(text)
            except Exception as exc:
                self.last_error = f"TTS failed: {exc}"
                print(f"[voice] {self.last_error}")
                # Estimate a speaking time so the bubbles still look right.
                time.sleep(min(6.0, 0.06 * len(text)))
            finally:
                self._speaking.clear()

    def _speak_blocking(self, text: str) -> None:
        if self.backend == "kokoro":
            import sounddevice as sd
            if self._kokoro is None:
                from kokoro_onnx import Kokoro
                self._kokoro = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
            samples, sr = self._kokoro.create(text, voice=KOKORO_VOICE_NAME, speed=1.05, lang="en-us")
            sd.play(samples, sr)
            sd.wait()
        elif self.backend == "say":
            subprocess.run(["say", text], check=False)
        elif self.backend == "pyttsx3":
            import pyttsx3
            # A fresh engine per line avoids pyttsx3's well-known "hangs after the
            # first runAndWait()" bug on some platforms.
            engine = pyttsx3.init()
            engine.setProperty("rate", 175)
            engine.say(text)
            engine.runAndWait()
            engine.stop()
            del engine
        else:
            time.sleep(min(6.0, 0.06 * len(text)))

    # =========================================================================
    # Speech to text
    # =========================================================================
    def listen_async(self, on_text: Callable[[str], None]) -> bool:
        """Record one phrase from the mic and transcribe it on a background thread.

        Calls on_text("") if nothing was understood. Returns False if already listening.
        """
        if self.is_listening:
            return False
        self.is_listening = True

        def worker():
            text = ""
            try:
                while self.is_speaking:     # don't record Finley's own voice
                    time.sleep(0.05)
                audio = self._record_phrase()
                if audio is not None:
                    text = self._transcribe(audio)
            except Exception as exc:
                self.last_error = f"Mic/STT failed: {exc}"
                print(f"[voice] {self.last_error}")
            finally:
                self.is_listening = False
            on_text(text)

        threading.Thread(target=worker, name="stt", daemon=True).start()
        return True

    def _record_phrase(self):
        """Simple energy-based voice activity detection. Returns float32 numpy audio or None."""
        import numpy as np
        import pyaudio

        pa = pyaudio.PyAudio()
        stream = pa.open(format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE,
                         input=True, frames_per_buffer=CHUNK)
        chunk_secs = CHUNK / SAMPLE_RATE
        frames, started, silent_for, waited = [], False, 0.0, 0.0
        try:
            # Measure background noise for ~0.3 s.
            noise = [np.abs(np.frombuffer(stream.read(CHUNK, exception_on_overflow=False),
                                          np.int16)).mean() for _ in range(5)]
            threshold = max(300.0, float(np.mean(noise)) * 2.5)

            while len(frames) * chunk_secs < MAX_RECORD_SECONDS:
                data = stream.read(CHUNK, exception_on_overflow=False)
                level = np.abs(np.frombuffer(data, np.int16)).mean()
                if level > threshold:
                    started, silent_for = True, 0.0
                elif started:
                    silent_for += chunk_secs
                if started:
                    frames.append(data)
                    if silent_for >= SILENCE_TO_STOP:
                        break
                else:
                    waited += chunk_secs
                    if waited > WAIT_FOR_SPEECH:
                        return None
        finally:
            stream.stop_stream()
            stream.close()
            pa.terminate()

        if not frames:
            return None
        return np.frombuffer(b"".join(frames), np.int16).astype(np.float32) / 32768.0

    def _transcribe(self, audio) -> str:
        if self._whisper is None:
            from faster_whisper import WhisperModel
            print(f"[voice] Loading whisper model '{WHISPER_MODEL}' (first time downloads it)...")
            self._whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        segments, _info = self._whisper.transcribe(audio, language="en", beam_size=1, vad_filter=True)
        return " ".join(seg.text.strip() for seg in segments).strip()

    # -------------------------------------------------------------------------
    # Future hook: wake word ("Hey Finley") with openwakeword could run a loop on
    # its own thread here and call listen_async() when the word is detected.
    # -------------------------------------------------------------------------
