"""Voz de IVI: genera audio con edge-tts (voces neuronales de Microsoft, gratis)
y lo reproduce con Qt. El avatar se anima solo mientras suena el audio."""
import asyncio
import os
import re
import tempfile
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

import config

try:
    import edge_tts
except ImportError:  # pragma: no cover
    edge_tts = None


def clean_text(text):
    """Quita formato Markdown, enlaces y simbolos que sonarian raro al leerlos."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[*_`#>|~]+", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class _TTSWorker(QThread):
    ready = Signal(int, str)   # token, ruta del mp3
    failed = Signal(int, str)  # token, mensaje de error

    def __init__(self, token, text, voice):
        super().__init__()
        self.token = token
        self.text = text
        self.voice = voice

    def run(self):
        try:
            if edge_tts is None:
                raise RuntimeError("falta instalar edge-tts (pip install edge-tts)")
            path = str(Path(tempfile.gettempdir()) / f"ivi_{uuid.uuid4().hex}.mp3")

            async def go():
                await edge_tts.Communicate(self.text, self.voice).save(path)

            asyncio.run(go())
            self.ready.emit(self.token, path)
        except Exception as error:
            self.failed.emit(self.token, str(error))


class Speaker(QObject):
    speaking_changed = Signal(bool)
    error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._token = 0
        self._worker = None
        self._current = None

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(1.0)
        self.player.setAudioOutput(self.audio)
        self.player.playbackStateChanged.connect(self._on_state)

        # Limpia restos de ejecuciones anteriores
        for old in Path(tempfile.gettempdir()).glob("ivi_*.mp3"):
            try:
                old.unlink()
            except OSError:
                pass

    def speak(self, text):
        """Devuelve True si empezo a generar voz."""
        if not config.voice_enabled():
            return False
        text = clean_text(text)
        if not text:
            return False

        self.stop()
        self._token += 1
        worker = _TTSWorker(self._token, text[:1500], config.get_voice())
        worker.ready.connect(self._on_ready)
        worker.failed.connect(self._on_failed)
        self._worker = worker
        worker.start()
        return True

    def stop(self):
        self._token += 1  # invalida cualquier audio que aun se este generando
        self.player.stop()

    def _on_ready(self, token, path):
        if token != self._token:
            self._remove(path)
            return
        previous = self._current
        self._current = path
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()
        if previous:
            self._remove(previous)

    def _on_failed(self, token, message):
        if token == self._token:
            self.speaking_changed.emit(False)
            self.error.emit(message)

    def _on_state(self, state):
        self.speaking_changed.emit(state == QMediaPlayer.PlaybackState.PlayingState)

    @staticmethod
    def _remove(path):
        try:
            os.remove(path)
        except OSError:
            pass