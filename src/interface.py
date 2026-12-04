import os

import config
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit,
    QMenu, QPushButton, QVBoxLayout, QWidget,
)

from assistant import ask_avi, reload_client, is_configured, transcribe
from settings_dialog import SettingsDialog
from avatar import AvatarWidget
from voice import Speaker
from mic import Recorder

WIDTH = 340
PLACEHOLDER = "Hablemos..."

STYLE = """
    QFrame#pill {
        background: rgba(16, 20, 28, 238);
        border: 1px solid rgba(103, 217, 255, 70);
        border-radius: 23px;
    }
    QLineEdit#chatInput {
        background: transparent;
        border: none;
        color: #E0F4FF;
        font-family: "Segoe UI";
        font-size: 14px;
        selection-background-color: #12658A;
    }
    QPushButton#pillButton {
        background: transparent;
        border: none;
        border-radius: 17px;
        color: #BFE6F5;
        font-size: 16px;
    }
    QPushButton#pillButton:hover {
        background: rgba(103, 217, 255, 55);
    }
    QPushButton#pillButton:disabled {
        color: #4C6272;
    }
    QLabel#caption {
        background: rgba(11, 18, 32, 225);
        border: 1px solid rgba(103, 217, 255, 60);
        border-radius: 14px;
        color: #E0F4FF;
        font-family: "Segoe UI";
        font-size: 12px;
        padding: 8px 12px;
    }
"""

MENU_STYLE = """
    QMenu {
        background: #0F1A2A;
        color: #E0F4FF;
        border: 1px solid #28516D;
        padding: 4px;
        font-family: "Segoe UI";
    }
    QMenu::item { padding: 6px 20px; border-radius: 6px; }
    QMenu::item:selected { background: #12658A; }
    QMenu::separator { height: 1px; background: #28516D; margin: 4px 8px; }
"""


class AIWorker(QThread):
    finished_response = Signal(str)
    status = Signal(str)  # nombre de la herramienta que AVI está usando

    def __init__(self, message):
        super().__init__()
        self.message = message

    def run(self):
        try:
            response = ask_avi(self.message, self.status.emit)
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


class DoubleClickLineEdit(QLineEdit):
    double_clicked = Signal()

    def mouseDoubleClickEvent(self, event):
        self.double_clicked.emit()


class Pill(QFrame):
    double_clicked = Signal()

    def mouseDoubleClickEvent(self, event):
        self.double_clicked.emit()


class AVIWindow(QWidget):
    """Solo la onda de AVI y, debajo, su barrita para escribirle.

    - Clic en la onda: muestra u oculta la barra (también con Esc).
    - Doble clic en la barra: abre la configuración.
    - Arrastrar: mueve la ventana. Clic derecho: menú (incluye Salir).
    """

    def __init__(self):
        super().__init__()

        self.worker = None
        self.stt_worker = None
        self.last_response = ""
        self._press_pos = None
        self._drag_offset = None
        self._moved = False

        self.setWindowTitle("AVI")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        # Onda de sonido
        self.wave = AvatarWidget()
        self.wave.setFixedSize(WIDTH - 20, 100)
        self.wave.set_theme(config.get_theme())
        layout.addWidget(self.wave)

        # Texto de apoyo (solo aparece si AVI no puede hablar o hay un aviso)
        self.caption = QLabel()
        self.caption.setObjectName("caption")
        self.caption.setWordWrap(True)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setFixedWidth(WIDTH - 20)
        self.caption.hide()
        layout.addWidget(self.caption)

        self.caption_timer = QTimer(self)
        self.caption_timer.setSingleShot(True)
        self.caption_timer.timeout.connect(self.caption.hide)

        # Barrita para escribir
        self.bar = Pill()
        self.bar.setObjectName("pill")
        self.bar.setFixedHeight(46)
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(18, 0, 8, 0)
        row.setSpacing(2)

        self.input = DoubleClickLineEdit()
        self.input.setObjectName("chatInput")
        self.input.setPlaceholderText(PLACEHOLDER)
        row.addWidget(self.input, 1)

        self.mic_button = QPushButton("🎤")
        self.mic_button.setObjectName("pillButton")
        self.mic_button.setFixedSize(34, 34)
        self.mic_button.setToolTip("Hablar con AVI")
        row.addWidget(self.mic_button)

        self.send_button = QPushButton("➤")
        self.send_button.setObjectName("pillButton")
        self.send_button.setFixedSize(34, 34)
        self.send_button.setToolTip("Enviar")
        row.addWidget(self.send_button)

        layout.addWidget(self.bar)

        # Voz
        self.speaker = Speaker(self)
        self.speaker.speaking_changed.connect(self.on_speaking_changed)
        self.speaker.error.connect(self.on_voice_error)

        # Micrófono
        self.recorder = Recorder(self)
        self.recorder.recording_changed.connect(self.on_recording_changed)
        self.recorder.level.connect(self.wave.set_level)
        self.recorder.finished.connect(self.on_recording_finished)
        self.recorder.error.connect(self.on_mic_error)

        # Conexiones
        self.input.returnPressed.connect(self.respond)
        self.send_button.clicked.connect(self.respond)
        self.mic_button.clicked.connect(self.toggle_mic)
        self.input.double_clicked.connect(self.request_settings)
        self.bar.double_clicked.connect(self.request_settings)

        hide_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        hide_shortcut.activated.connect(self.hide_bar)

        # Primer uso: pedir la API key
        if not is_configured():
            self.show_caption(
                "Antes de empezar necesito una API key (Groq, ChatGPT, Gemini, Claude) o Ollama. "
                "Dale doble clic a la barra para configurarla.",
                7000,
            )
            QTimer.singleShot(400, self.open_settings)

    # ---------- Barra ----------
    def hide_bar(self):
        if self.recorder.is_recording:
            self.recorder.cancel()
            self.wave.set_state("idle")
            self.restore_input()
        self.bar.hide()

    def show_bar(self):
        self.bar.show()
        self.activateWindow()
        self.input.setFocus()

    def toggle_bar(self):
        if self.bar.isVisible():
            self.hide_bar()
        else:
            self.show_bar()

    # ---------- Avisos ----------
    def show_caption(self, text, ms=None):
        text = (text or "").strip()
        if not text:
            return
        if len(text) > 240:
            text = text[:237] + "..."
        self.caption.setText(text)
        self.caption.setFixedHeight(self.caption.heightForWidth(WIDTH - 20) + 4)
        self.caption.show()
        self.caption_timer.start(ms or max(4000, len(text) * 70))

    # ---------- Configuración ----------
    def request_settings(self):
        # Se abre después del doble clic, no dentro de él
        QTimer.singleShot(0, self.open_settings)

    def open_settings(self):
        dialog = SettingsDialog(self)
        if dialog.exec():
            reload_client()
            self.wave.set_theme(config.get_theme())
            if is_configured():
                self.show_caption("Configuración guardada.", 2500)
            else:
                self.show_caption("Aún no hay API key configurada.")

    # ---------- Conversación ----------
    def set_busy(self, busy):
        self.input.setDisabled(busy)
        self.send_button.setDisabled(busy)
        self.mic_button.setDisabled(busy)

    def restore_input(self):
        self.set_busy(False)
        self.input.setPlaceholderText(PLACEHOLDER)

    def respond(self):
        text = self.input.text().strip()

        if not text:
            return

        if self.worker is not None and self.worker.isRunning():
            return

        self.speaker.stop()
        self.caption.hide()
        self.wave.set_state("thinking")
        self.input.clear()
        self.input.setPlaceholderText("Pensando...")
        self.set_busy(True)

        self.worker = AIWorker(text)
        self.worker.finished_response.connect(self.show_response)
        self.worker.status.connect(self.on_tool_status)
        self.worker.start()

    def on_tool_status(self, tool_name):
        if tool_name == "look_at_screen":
            self.show_caption("👀 Mirando tu pantalla...", 8000)

    def show_response(self, response):
        self.last_response = response
        self.caption.hide()
        self.restore_input()
        if self.bar.isVisible():
            self.input.setFocus()

        # La onda sigue en "pensando" hasta que empiece el audio
        if not self.speaker.speak(response):
            # Sin voz: se muestra el texto un momento
            self.wave.set_state("idle")
            self.show_caption(response)

    # ---------- Voz ----------
    def on_speaking_changed(self, speaking):
        self.wave.set_state("speaking" if speaking else "idle")

    def on_voice_error(self, message):
        self.wave.set_state("idle")
        self.show_caption(self.last_response or f"No pude generar la voz: {message[:100]}")

    # ---------- Micrófono ----------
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
            self.show_caption("Necesito una API key (de Groq o de OpenAI) para entender tu voz.")
            return

        self.speaker.stop()  # para que AVI no se escuche a sí mismo
        self.recorder.start()

    def on_recording_changed(self, recording):
        if recording:
            self.wave.set_state("listening")
            self.mic_button.setText("⏹")
            self.mic_button.setStyleSheet(
                "background: rgba(179, 38, 58, 220); color: white; border-radius: 17px;"
            )
            self.mic_button.setToolTip("Terminar y enviar")
            self.input.setPlaceholderText("Escuchando... pulsa ⏹ para enviar")
            self.input.setDisabled(True)
            self.send_button.setDisabled(True)
        else:
            self.mic_button.setText("🎤")
            self.mic_button.setStyleSheet("")
            self.mic_button.setToolTip("Hablar con AVI")
            self.wave.set_level(0.0)

    def on_recording_finished(self, path):
        self.wave.set_state("thinking")
        self.input.setPlaceholderText("Transcribiendo...")
        self.mic_button.setDisabled(True)
        self.stt_worker = STTWorker(path)
        self.stt_worker.text_ready.connect(self.on_transcribed)
        self.stt_worker.failed.connect(self.on_mic_error)
        self.stt_worker.start()

    def on_transcribed(self, text):
        self.restore_input()
        if not text:
            self.wave.set_state("idle")
            self.show_caption("No te entendí, intenta de nuevo.", 3000)
            return
        self.input.setText(text)
        self.respond()

    def on_mic_error(self, message):
        self.wave.set_state("idle")
        self.restore_input()
        self.show_caption(f"Micrófono: {message[:160]}")

    # ---------- Ratón: arrastrar, clic en la onda, menú ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            self._moved = False

    def mouseMoveEvent(self, event):
        if (
            event.buttons() & Qt.MouseButton.LeftButton
            and self._drag_offset is not None
        ):
            if (event.position().toPoint() - self._press_pos).manhattanLength() > 4:
                self._moved = True
            if self._moved:
                self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._drag_offset is not None
            and not self._moved
        ):
            pos = event.position().toPoint()
            if self.wave.geometry().contains(pos):
                self.toggle_bar()
            elif self.caption.isVisible() and self.caption.geometry().contains(pos):
                self.caption.hide()
        self._drag_offset = None

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        toggle = menu.addAction(
            "Ocultar barra" if self.bar.isVisible() else "Mostrar barra"
        )
        settings = menu.addAction("Configuración")
        menu.addSeparator()
        quit_action = menu.addAction("Salir")

        chosen = menu.exec(event.globalPos())
        if chosen == toggle:
            self.toggle_bar()
        elif chosen == settings:
            self.open_settings()
        elif chosen == quit_action:
            QApplication.quit()

    # ---------- Posición inicial ----------
    def show_at_bottom(self):
        screen = self.screen()
        size = self.sizeHint()

        if screen:
            area = screen.availableGeometry()
            x = area.right() - size.width() - 20
            y = area.bottom() - size.height() - 20
            self.move(x, y)

        self.show()
        self.activateWindow()
        self.input.setFocus()
