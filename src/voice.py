
import asyncio
import os
import tempfile
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QMediaDevices

import config

try:
    import edge_tts
except ImportError:
    edge_tts = None


class TTSWorker(QThread):
    ready = Signal(int, str)
    failed = Signal(int, str)

    def __init__(self, token, text, voice):
        super().__init__()
        self.token = token
        self.text = text
        self.voice = voice

    def run(self):
        path = str(
            Path(tempfile.gettempdir()) /
            f"avi_{uuid.uuid4().hex}.mp3"
        )

        try:
            if edge_tts is None:
                raise RuntimeError(
                    "No está instalado edge-tts."
                )

            async def generate():
                communicate = edge_tts.Communicate(
                    self.text,
                    self.voice
                )
                await communicate.save(path)

            asyncio.run(generate())

            if not os.path.exists(path) or os.path.getsize(path) == 0:
                raise RuntimeError(
                    "El archivo de voz se generó vacío."
                )

            self.ready.emit(self.token, path)

        except Exception as error:
            self.failed.emit(self.token, str(error))


class Speaker(QObject):
    speaking_changed = Signal(bool)
    error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.token = 0
        self.worker = None
        self.current_file = None
        self.pending_path = None

        self.audio = QAudioOutput(self)
        self.audio.setVolume(1.0)
        self.audio.setMuted(False)
        self.refresh_output_device()

        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio)

        self.player.mediaStatusChanged.connect(
            self.on_media_status
        )

        self.player.errorOccurred.connect(
            self.on_player_error
        )

        self.player.playbackStateChanged.connect(
            self.on_playback_state
        )

    def refresh_output_device(self):
        """Aplica la salida elegida; si fue desconectada usa la predeterminada."""
        wanted = config.get_audio_output()
        devices = QMediaDevices.audioOutputs()
        selected = next(
            (device for device in devices if bytes(device.id()).hex() == wanted),
            None,
        ) if wanted else None
        if selected is None:
            selected = QMediaDevices.defaultAudioOutput()
        if selected and not selected.isNull():
            self.audio.setDevice(selected)
        return selected.description() if selected and not selected.isNull() else "Sin salida de audio"

    def speak(self, text):
        self.refresh_output_device()
        if not config.voice_enabled():
            return False

        text = " ".join((text or "").split())

        if not text:
            return False

        self.stop()
        self.token += 1

        self.pending_path = None

        self.worker = TTSWorker(
            self.token,
            text[:1500],
            config.get_voice()
        )

        self.worker.ready.connect(self.on_ready)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

        return True

    def stop(self):
        self.token += 1

        self.player.stop()
        self.player.setSource(QUrl())

        self.pending_path = None
        self.speaking_changed.emit(False)

        self.remove_current_file()

    def on_ready(self, token, path):
        if token != self.token:
            self.remove_file(path)
            return

        self.remove_current_file()

        self.current_file = path
        self.pending_path = path

        self.player.setSource(
            QUrl.fromLocalFile(path)
        )

    def on_media_status(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            if self.pending_path:
                self.pending_path = None
                self.player.play()

        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self.error.emit(
                "Windows no pudo cargar el archivo de audio."
            )

        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.speaking_changed.emit(False)
            self.player.setSource(QUrl())
            self.remove_current_file()

    def on_player_error(self, error, message):
        self.speaking_changed.emit(False)

        self.error.emit(
            f"Error del reproductor: {message}"
        )

    def on_playback_state(self, state):
        self.speaking_changed.emit(
            state == QMediaPlayer.PlaybackState.PlayingState
        )

    def on_failed(self, token, message):
        if token == self.token:
            self.speaking_changed.emit(False)
            self.error.emit(
                f"No pude generar la voz: {message}"
            )

    def remove_current_file(self):
        if self.current_file:
            self.remove_file(self.current_file)
            self.current_file = None

    @staticmethod
    def remove_file(path):
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass
