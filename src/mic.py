"""Micrófono de AVI: graba con Qt (sin librerías extra), usando el micrófono
elegido en Ajustes, y guarda un .wav temporal para transcribirlo."""
import array
import tempfile
import uuid
import wave
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

import config

MAX_SECONDS = 30      # se detiene solo si te olvidas de parar
MIN_SECONDS = 0.3     # menos que esto se descarta
MIN_PEAK = 400        # volumen mínimo (de 32767) para considerar que hubo voz


def _has_error(source):
    """True si Qt reporta algún error al abrir el micrófono."""
    err = source.error()
    return getattr(err, "name", str(err)) != "NoError"


def list_microphones():
    """Lista de (id_guardable, nombre) de los micrófonos que ve Windows."""
    return [(bytes(dev.id()).hex(), dev.description())
            for dev in QMediaDevices.audioInputs()]


def find_device():
    """El micrófono elegido; si no hay (o está desconectado), el predeterminado."""
    wanted = config.get_mic()
    if wanted:
        for dev in QMediaDevices.audioInputs():
            if bytes(dev.id()).hex() == wanted:
                return dev
    return QMediaDevices.defaultAudioInput()


class Recorder(QObject):
    recording_changed = Signal(bool)
    level = Signal(float)    # volumen en vivo (0 a 1), para animar la onda
    finished = Signal(str)   # ruta del .wav listo
    error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source = None
        self._io = None
        self._format = None
        self._data = bytearray()

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(MAX_SECONDS * 1000)
        self._timer.timeout.connect(self.stop)

    @property
    def is_recording(self):
        return self._source is not None

    def start(self):
        if self._source is not None:
            return
        device = find_device()
        if device.isNull():
            self.error.emit("No encontré ningún micrófono.")
            return

        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not device.isFormatSupported(fmt):
            fmt = device.preferredFormat()

        source = QAudioSource(device, fmt, self)
        io = source.start()
        if io is None or _has_error(source):
            source.stop()
            self.error.emit(
                "No pude abrir el micrófono. Revisa el permiso en "
                "Configuración de Windows > Privacidad > Micrófono."
            )
            return

        self._source, self._io, self._format = source, io, fmt
        self._data = bytearray()
        io.readyRead.connect(self._read)
        self._timer.start()
        self.recording_changed.emit(True)

    def stop(self):
        if self._source is None:
            return
        self._timer.stop()
        self._read()
        self._source.stop()
        self._source = None
        self._io = None
        self.recording_changed.emit(False)
        self._save()

    def cancel(self):
        """Corta la grabación y la descarta (no se envía nada)."""
        if self._source is None:
            return
        self._timer.stop()
        self._source.stop()
        self._source = None
        self._io = None
        self._data = bytearray()
        self.recording_changed.emit(False)

    def _read(self):
        if self._io is None:
            return
        raw = bytes(self._io.readAll())
        if raw:
            self._data += raw
            self.level.emit(self._chunk_level(raw))

    def _chunk_level(self, raw):
        """Volumen (0 a 1) de un pedacito de audio."""
        sample_format = self._format.sampleFormat()
        try:
            if sample_format == QAudioFormat.SampleFormat.Int16:
                samples, scale = array.array("h"), 32768.0
                samples.frombytes(raw[: len(raw) // 2 * 2])
            elif sample_format == QAudioFormat.SampleFormat.Float:
                samples, scale = array.array("f"), 1.0
                samples.frombytes(raw[: len(raw) // 4 * 4])
            elif sample_format == QAudioFormat.SampleFormat.Int32:
                samples, scale = array.array("i"), 2147483648.0
                samples.frombytes(raw[: len(raw) // 4 * 4])
            else:
                return 0.0
            return min(1.0, max((abs(x) for x in samples), default=0) / scale)
        except Exception:
            return 0.0

    def _save(self):
        fmt = self._format
        raw = bytes(self._data)
        sample_format = fmt.sampleFormat()

        if sample_format == QAudioFormat.SampleFormat.Int16:
            pcm = array.array("h")
            pcm.frombytes(raw[: len(raw) // 2 * 2])
        elif sample_format == QAudioFormat.SampleFormat.Float:
            floats = array.array("f")
            floats.frombytes(raw[: len(raw) // 4 * 4])
            pcm = array.array(
                "h", [max(-32768, min(32767, int(x * 32767))) for x in floats]
            )
        elif sample_format == QAudioFormat.SampleFormat.Int32:
            ints = array.array("i")
            ints.frombytes(raw[: len(raw) // 4 * 4])
            pcm = array.array("h", [x >> 16 for x in ints])
        else:
            self.error.emit("Este micrófono usa un formato de audio no soportado.")
            return

        seconds = len(pcm) / max(1, fmt.sampleRate() * fmt.channelCount())
        if seconds < MIN_SECONDS:
            self.error.emit("La grabación fue muy corta.")
            return
        if max((abs(x) for x in pcm), default=0) < MIN_PEAK:
            self.error.emit(
                "No te escuché. Habla más cerca o elige otro micrófono (doble clic en la barra)."
            )
            return

        path = Path(tempfile.gettempdir()) / f"avi_mic_{uuid.uuid4().hex}.wav"
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(fmt.channelCount())
            wav.setsampwidth(2)
            wav.setframerate(fmt.sampleRate())
            wav.writeframes(pcm.tobytes())
        self.finished.emit(str(path))