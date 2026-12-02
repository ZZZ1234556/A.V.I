import os

from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QLineEdit,
    QSizeGrip, QPlainTextEdit
)
from PySide6.QtCore import Qt, QThread, QTimer, Signal


from assistant import ask_avi, reload_client, is_configured, transcribe
from settings_dialog import SettingsDialog
from avatar import AvatarWidget
from voice import Speaker
from mic import Recorder
import config


class AIWorker(QThread):
    finished_response = Signal(str)

    def __init__(self, message):
        super().__init__()
        self.message = message

    def run(self):
        try:
            response = ask_avi(self.message)
        except Exception as error:
            response = f"Error: {error}"

        self.finished_response.emit(response)


class STTWorker(QThread):
    text_ready = Signal(str)
    failed = Signal(str)

    def __init__(self, path):
        super().__init__()
        self.path = path

    def run(self):
        try:
            self.text_ready.emit(transcribe(self.path))
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            try:
                os.remove(self.path)
            except OSError:
                pass


class AVIWindow(QWidget):

    def __init__(self):
        super().__init__()

        self.worker = None
        self.stt_worker = None
        self.drag_position = None
        self.is_maximized = False
        self.normal_geometry = None

        self.setWindowTitle("AVI")
        self.resize(380, 480)
        self.setMinimumSize(300, 400)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )

        self.setStyleSheet("""
            QWidget {
                background-color: #0B1220;
                color: #E0F4FF;
                font-family: Segoe UI;
            }

            QLabel#title {
                color: #67D9FF;
                font-size: 25px;
                font-weight: bold;
            }

            QLabel#status {
                color: #6E9DB8;
                font-size: 10px;
            }

            QLabel#response {
                color: #C5E8F5;
                font-size: 12px;
            }

            QPlainTextEdit {
                background: #101D2E;
                border: 1px solid #203B55;
                border-radius: 9px;
                padding: 8px;
                color: #C5E8F5;
                font-size: 12px;
            }

            QLineEdit {
                background: #152438;
                border: 1px solid #28516D;
                border-radius: 10px;
                padding: 10px;
                color: white;
            }

            QPushButton {
                background: #12658A;
                border: none;
                border-radius: 8px;
                padding: 8px;
                color: white;
            }

            QPushButton:hover {
                background: #168AB8;
            }

            QPushButton:disabled {
                background: #26394A;
                color: #8295A5;
            }

            QPushButton#windowButton {
                background: #152438;
                font-size: 15px;
                padding: 4px;
            }

            QPushButton#windowButton:hover {
                background: #28516D;
            }

            QPushButton#micButton {
                background: #152438;
                border: 1px solid #28516D;
                border-radius: 10px;
                font-size: 15px;
                padding: 6px;
            }

            QPushButton#micButton:hover {
                background: #28516D;
            }
        """)

        # Diseño principal
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 12, 15, 10)
        layout.setSpacing(10)

        # Barra superior
        header = QHBoxLayout()

        title = QLabel("A.V.I.")
        title.setObjectName("title")

        settings_button = QPushButton("⚙")
        settings_button.setObjectName("windowButton")
        settings_button.setFixedSize(30, 28)
        settings_button.setToolTip("Configuración")
        settings_button.clicked.connect(self.open_settings)

        minimize_button = QPushButton("—")
        minimize_button.setObjectName("windowButton")
        minimize_button.setFixedSize(30, 28)
        minimize_button.clicked.connect(self.showMinimized)

        maximize_button = QPushButton("□")
        maximize_button.setObjectName("windowButton")
        maximize_button.setFixedSize(30, 28)
        maximize_button.clicked.connect(self.toggle_maximize)

        close_button = QPushButton("×")
        close_button.setObjectName("windowButton")
        close_button.setFixedSize(30, 28)
        close_button.clicked.connect(self.close)

        header.addWidget(title)
        header.addStretch()
        header.addWidget(settings_button)
        header.addWidget(minimize_button)
        header.addWidget(maximize_button)
        header.addWidget(close_button)

        layout.addLayout(header)

        # Estado
        status = QLabel(
            "ASISTENTE VIRTUAL INDEPENDIENTE"
        )
        status.setObjectName("status")
        layout.addWidget(status)

        # Avatar
        self.avatar = AvatarWidget()
        layout.addWidget(self.avatar)

        # Voz
        self.speaker = Speaker(self)
        self.speaker.speaking_changed.connect(self.on_speaking_changed)
        self.speaker.error.connect(self.on_voice_error)

        # Conversación
        self.chat = QPlainTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setPlainText(
            "AVI: Sistema iniciado. A tus órdenes."
        )
        layout.addWidget(self.chat, 1)

        # Micrófono
        self.recorder = Recorder(self)
        self.recorder.recording_changed.connect(self.on_recording_changed)
        self.recorder.finished.connect(self.on_recording_finished)
        self.recorder.error.connect(self.on_mic_error)

        # Entrada de texto + botón de micrófono
        input_row = QHBoxLayout()
        input_row.setSpacing(6)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Escribe a AVI...")
        input_row.addWidget(self.input, 1)

        self.mic_button = QPushButton("🎤")
        self.mic_button.setObjectName("micButton")
        self.mic_button.setFixedSize(42, 40)
        self.mic_button.setToolTip("Hablar con AVI")
        self.mic_button.clicked.connect(self.toggle_mic)
        input_row.addWidget(self.mic_button)

        layout.addLayout(input_row)

        # Botón enviar
        self.send_button = QPushButton("ENVIAR")
        layout.addWidget(self.send_button)

        # Control de tamaño
        grip_layout = QHBoxLayout()
        grip_layout.addStretch()

        self.size_grip = QSizeGrip(self)
        grip_layout.addWidget(self.size_grip)

        layout.addLayout(grip_layout)

        self.input.returnPressed.connect(self.respond)
        self.send_button.clicked.connect(self.respond)

        # Primer uso: pedir la API key
        if not is_configured():
            self.chat.appendPlainText(
                "\nIVI: Antes de empezar necesito tu API key de Groq."
            )
            QTimer.singleShot(400, self.open_settings)

    # Configuracion
    def open_settings(self):
        dialog = SettingsDialog(self)
        if dialog.exec():
            reload_client()
            if is_configured():
                self.chat.appendPlainText("\nIVI: Configuración guardada.")
            else:
                self.chat.appendPlainText("\nIVI: Aún no hay API key configurada.")

    # Enviar mensaje
    def respond(self):
        text = self.input.text().strip()

        if not text:
            return

        if self.worker is not None and self.worker.isRunning():
            return

        self.speaker.stop()
        self.chat.appendPlainText("\nTú: " + text)
        self.chat.appendPlainText("AVI: Estoy pensando...")

        self.avatar.set_state("thinking")
        self.input.clear()
        self.input.setDisabled(True)
        self.send_button.setDisabled(True)
        self.mic_button.setDisabled(True)

        self.worker = AIWorker(text)

        self.worker.finished_response.connect(
            self.show_response
        )

        self.worker.start()

    # Mostrar respuesta
    def show_response(self, response):
        cursor = self.chat.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)

        # Sustituir el mensaje de espera (ultimo bloque del chat)
        cursor.select(cursor.SelectionType.BlockUnderCursor)
        if cursor.selectedText().strip() == "AVI: Estoy pensando...":
            cursor.removeSelectedText()

        self.chat.appendPlainText("AVI: " + response)
        self.chat.verticalScrollBar().setValue(
            self.chat.verticalScrollBar().maximum()
        )

        # Voz: el avatar sigue en "pensando" hasta que empiece el audio
        if not self.speaker.speak(response):
            self.avatar.set_state("idle")

        self.input.setDisabled(False)
        self.send_button.setDisabled(False)
        self.mic_button.setDisabled(False)
        self.input.setFocus()

    # Micrófono
    def toggle_mic(self):
        if self.recorder.is_recording:
            self.recorder.stop()
            return

        busy = (
            (self.worker is not None and self.worker.isRunning())
            or (self.stt_worker is not None and self.stt_worker.isRunning())
        )
        if busy:
            return

        if not is_configured():
            self.chat.appendPlainText(
                "\nIVI: Necesito tu API key de Groq para entender tu voz (⚙)."
            )
            return

        self.speaker.stop()  # para que AVI no se escuche a sí misma
        self.recorder.start()

    def on_recording_changed(self, recording):
        if recording:
            self.mic_button.setText("⏹")
            self.mic_button.setStyleSheet("background: #B3263A;")
            self.mic_button.setToolTip("Terminar y enviar")
            self.input.setPlaceholderText("Escuchando... pulsa ⏹ para enviar")
            self.input.setDisabled(True)
            self.send_button.setDisabled(True)
        else:
            self.mic_button.setText("🎤")
            self.mic_button.setStyleSheet("")
            self.mic_button.setToolTip("Hablar con AVI")

    def on_recording_finished(self, path):
        self.input.setPlaceholderText("Transcribiendo...")
        self.mic_button.setDisabled(True)
        self.stt_worker = STTWorker(path)
        self.stt_worker.text_ready.connect(self.on_transcribed)
        self.stt_worker.failed.connect(self.on_mic_error)
        self.stt_worker.start()

    def on_transcribed(self, text):
        self.restore_input()
        if not text:
            self.chat.appendPlainText("\n(No te entendí, intenta de nuevo.)")
            return
        self.input.setText(text)
        self.respond()

    def on_mic_error(self, message):
        self.restore_input()
        self.chat.appendPlainText(f"\n(Micrófono: {message[:160]})")

    def restore_input(self):
        self.input.setDisabled(False)
        self.send_button.setDisabled(False)
        self.mic_button.setDisabled(False)
        self.input.setPlaceholderText("Escribe a AVI...")

    # Voz
    def on_speaking_changed(self, speaking):
        self.avatar.set_state("speaking" if speaking else "idle")

    def on_voice_error(self, message):
        self.avatar.set_state("idle")
        self.chat.appendPlainText(
            f"(No pude generar la voz: {message[:120]})"
        )

    # Maximizar y restaurar
    def toggle_maximize(self):
        if not self.is_maximized:
            self.normal_geometry = self.geometry()

            screen = self.screen()

            if screen:
                self.setGeometry(screen.availableGeometry())

            self.is_maximized = True

        else:
            if self.normal_geometry:
                self.setGeometry(self.normal_geometry)

            self.is_maximized = False

    # Mover ventana
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = (
                event.globalPosition().toPoint()
                - self.frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, event):
        if (
            event.buttons() & Qt.MouseButton.LeftButton
            and self.drag_position is not None
            and not self.is_maximized
        ):
            self.move(
                event.globalPosition().toPoint()
                - self.drag_position
            )

    def mouseReleaseEvent(self, event):
        self.drag_position = None

    # Posición inicial
    def show_at_bottom(self):
        screen = self.screen()

        if screen:
            area = screen.availableGeometry()

            x = area.right() - self.width() - 20
            y = area.bottom() - self.height() - 20

            self.move(x, y)

        self.show()
        self.activateWindow()