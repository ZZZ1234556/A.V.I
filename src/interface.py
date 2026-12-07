import os

import config
from PySide6.QtCore import Qt, QRectF, QThread, QTimer, Signal, QEvent, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit,
    QMenu, QPushButton, QVBoxLayout, QWidget, QSizePolicy,
)

from assistant import ask_avi, reload_client, is_configured, transcribe
from settings_dialog import SettingsDialog
from avatar import AvatarWidget
from voice import Speaker
from mic import Recorder

WIDTH = 360
ORB_SIZE = 96
BTN = 26                # tamaño de los botoncitos redondos (mic / teclado)
PILL_MIN_WIDTH = 14 + 72 + 10 + BTN + 8 + BTN + 14
PILL_HEIGHT = 38
PILL_MAX_WIDTH = 460
PEEK = 4              # píxeles que asoman cuando la isla se esconde
AUTOHIDE_MS = 6000    # tiempo sin actividad antes de esconderse
PLACEHOLDER = "Hablemos..."

STYLE = """
    QFrame#island {
        background: #000000;
        border: none;
        border-top-left-radius: 0px;
        border-top-right-radius: 0px;
        border-bottom-left-radius: 22px;
        border-bottom-right-radius: 22px;
    }
    QFrame#panel { background: transparent; border: none; }
    QFrame#dynamicPill { background: transparent; border: none; }
    QLineEdit#chatInput {
        background: rgba(255, 255, 255, 16);
        border: none;
        border-radius: 15px;
        padding: 6px 12px;
        color: #F1F7FB;
        font-family: "Segoe UI";
        font-size: 13px;
        selection-background-color: #12658A;
    }
    QLineEdit#chatInput:disabled {
        color: #8EA8BA;
    }
    QPushButton#pillButton {
        background: rgba(255, 255, 255, 12);
        border: 1px solid rgba(255, 255, 255, 22);
        border-radius: 13px;
        color: #EEF7FC;
        font-size: 13px;
    }
    QPushButton#pillButton:hover {
        background: rgba(255, 255, 255, 28);
    }
    QPushButton#pillButton:disabled {
        color: #6E8294;
        background: rgba(255,255,255,8);
        border-color: rgba(255,255,255,12);
    }
    QLabel#statusLabel {
        color: #F2F8FC;
        font-family: "Segoe UI";
        font-size: 12px;
        padding-left: 2px;
    }
    QLabel#hint {
        color: rgba(210, 225, 236, 145);
        font-family: "Segoe UI";
        font-size: 10px;
        padding-right: 6px;
    }
"""

MENU_STYLE = """
    QMenu {
        background: #101B2A;
        color: #E0F4FF;
        border: 1px solid #28516D;
        padding: 4px;
        font-family: "Segoe UI";
    }
    QMenu::item { padding: 6px 20px; border-radius: 6px; }
    QMenu::item:selected { background: #12658A; }
    QMenu::separator { height: 1px; background: #28516D; margin: 4px 8px; }
"""


class IconButton(QPushButton):
    """Botón redondo con el icono dibujado (micrófono, teclado o detener): se ve igual en cualquier PC."""

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.active = False      # resaltado (teclado visible / grabando)
        self.recording = False   # rojo mientras graba
        self.setFixedSize(BTN, BTN)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_active(self, value):
        self.active = bool(value)
        self.update()

    def set_recording(self, value):
        self.recording = bool(value)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled = self.isEnabled()
        if self.recording:
            bg = QColor(214, 64, 76, 235)
        elif self.active:
            bg = QColor(103, 217, 255, 70)
        elif self.underMouse() and enabled:
            bg = QColor(255, 255, 255, 40)
        else:
            bg = QColor(255, 255, 255, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawEllipse(self.rect().adjusted(0, 0, -1, -1))

        fg = QColor(238, 247, 252) if enabled else QColor(110, 130, 148)
        pen = QPen(fg, 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        c = BTN / 2
        kind = "stop" if self.recording else self.kind
        if kind == "mic":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(c - 3, c - 8, 6, 10), 3, 3)
            p.drawArc(QRectF(c - 6, c - 6, 12, 11), 200 * 16, 140 * 16)
            p.drawLine(int(c), int(c + 5), int(c), int(c + 8))
            p.drawLine(int(c - 3), int(c + 8), int(c + 3), int(c + 8))
        elif kind == "kbd":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(c - 8, c - 5, 16, 10), 2.5, 2.5)
            p.setPen(QPen(fg, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for dx in (-4.5, -1.5, 1.5, 4.5):
                p.drawPoint(QRectF(c + dx, c - 2.2, 0, 0).topLeft())
            p.drawLine(int(c - 3), int(c + 2), int(c + 3), int(c + 2))
        else:  # stop
            p.setBrush(QColor(255, 255, 255))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(c - 4, c - 4, 8, 8), 2, 2)
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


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


class PanelFrame(QFrame):
    double_clicked = Signal()

    def mouseDoubleClickEvent(self, event):
        self.double_clicked.emit()


class DynamicPill(QFrame):
    clicked = Signal()
    double_clicked = Signal()

    def mousePressEvent(self, event):
        # El drag/click real lo maneja la ventana, pero esto permite estilo cursor.
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)


class AVIWindow(QWidget):
    """AVI estilo "píldora dinámica" (sin burbuja flotante).

    - Reposo: píldora pequeña con 2 puntitos que siguen el cursor.
    - Al hablar/escuchar/pensar/actuar: la píldora se expande y muestra texto + rayitas.
    - Clic en la píldora: abre/cierra panel de comando.
    - Doble clic: configuración. Clic fuera/Esc: oculta panel.
    """

    def __init__(self):
        super().__init__()

        self.worker = None
        self.stt_worker = None
        self.last_response = ""
        self._press_pos = None
        self._drag_offset = None
        self._moved = False
        self._tool_running = False
        self._status_sticky = False
        self._hidden = False
        self._offset = 0.0
        self._dock_screen = None

        self.setWindowTitle("AVI")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        # La isla: una sola forma negra pegada al borde superior de la pantalla
        self.island = QFrame()
        self.island.setObjectName("island")
        island_layout = QVBoxLayout(self.island)
        island_layout.setContentsMargins(0, 0, 0, 0)
        island_layout.setSpacing(0)

        # Cabecera de la isla (avatar + estado)
        self.pill = DynamicPill()
        self.pill.setObjectName("dynamicPill")
        self.pill.setFixedHeight(PILL_HEIGHT)
        self.pill.setFixedWidth(PILL_MIN_WIDTH)
        self.pill.setToolTip("Clic: mostrar/ocultar teclado · doble clic: ajustes")
        pill_layout = QHBoxLayout(self.pill)
        pill_layout.setContentsMargins(14, 6, 14, 6)
        pill_layout.setSpacing(8)

        self.orb = AvatarWidget()
        self.orb.set_theme(config.get_theme())
        self.orb.set_draw_shell(False)
        self.orb.setFixedSize(72, 26)
        pill_layout.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignVCenter)

        self.status_label = QLabel("")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setVisible(False)
        self.status_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        pill_layout.addWidget(self.status_label, 1, Qt.AlignmentFlag.AlignVCenter)

        # Micrófono y teclado: pegados a los ojitos, dentro de la píldora
        self.mic_button = IconButton("mic")
        self.mic_button.setToolTip("Hablar con AVI")
        pill_layout.addWidget(self.mic_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.kbd_button = IconButton("kbd")
        self.kbd_button.setToolTip("Mostrar / ocultar el teclado")
        pill_layout.addWidget(self.kbd_button, 0, Qt.AlignmentFlag.AlignVCenter)

        island_layout.addWidget(self.pill, 0, Qt.AlignmentFlag.AlignHCenter)

        # Panel de comandos (se despliega hacia abajo, dentro de la misma isla)
        self.panel = PanelFrame()
        self.panel.setObjectName("panel")
        self.panel.setFixedWidth(WIDTH)
        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(16, 2, 12, 12)
        panel_layout.setSpacing(8)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.input = DoubleClickLineEdit()
        self.input.setObjectName("chatInput")
        self.input.setPlaceholderText(PLACEHOLDER)
        row.addWidget(self.input, 1)

        self.send_button = QPushButton(">")
        self.send_button.setObjectName("pillButton")
        self.send_button.setFixedSize(BTN + 6, BTN + 6)
        self.send_button.setToolTip("Enviar")
        row.addWidget(self.send_button)
        panel_layout.addLayout(row)

        self.panel.hide()
        island_layout.addWidget(self.panel)
        root.addWidget(self.island)

        self.status_timer = QTimer(self)
        self.status_timer.setSingleShot(True)
        self.status_timer.timeout.connect(self._clear_status_if_idle)

        # La isla se esconde sola cuando no hay actividad y asoma al pasar el mouse
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self._maybe_autohide)

        self._pill_anim = QVariantAnimation(self)
        self._pill_anim.setDuration(220)
        self._pill_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pill_anim.valueChanged.connect(self._set_pill_width)

        self._offset_anim = QVariantAnimation(self)
        self._offset_anim.setDuration(260)
        self._offset_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._offset_anim.valueChanged.connect(self._set_offset)

        # Voz
        self.speaker = Speaker(self)
        self.speaker.speaking_changed.connect(self.on_speaking_changed)
        self.speaker.error.connect(self.on_voice_error)

        # Micrófono
        self.recorder = Recorder(self)
        self.recorder.recording_changed.connect(self.on_recording_changed)
        self.recorder.level.connect(self.orb.set_level)
        self.recorder.finished.connect(self.on_recording_finished)
        self.recorder.error.connect(self.on_mic_error)

        # Conexiones
        self.input.returnPressed.connect(self.respond)
        self.send_button.clicked.connect(self.respond)
        self.mic_button.clicked.connect(self.toggle_mic)
        self.kbd_button.clicked.connect(self.toggle_panel)
        self.input.double_clicked.connect(self.request_settings)
        self.panel.double_clicked.connect(self.request_settings)
        self.pill.double_clicked.connect(self.request_settings)

        hide_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        hide_shortcut.activated.connect(self.hide_panel)

        # Ocultar panel al hacer clic fuera (estilo "aparece y se va")
        app = QApplication.instance()
        if app:
            app.installEventFilter(self)

        self._apply_avatar_style()
        self._sync_pill()

        # Primer uso
        if not is_configured():
            self.show_status("Configura una API key o servidor local", 9000)
            QTimer.singleShot(500, self._open_first_time)

    # ---------- Panel ----------
    def hide_panel(self, cancel_recording=True):
        if cancel_recording and self.recorder.is_recording:
            self.recorder.cancel()
            self.orb.set_state("idle")
            self.restore_input()
        self.panel.hide()
        self.kbd_button.set_active(False)
        self._adjust_size()
        self._kick_autohide()

    def show_panel(self):
        self.reveal()
        self.panel.show()
        self.kbd_button.set_active(True)
        self._adjust_size()
        self.activateWindow()
        self.input.setFocus()

    def toggle_panel(self):
        # El teclado se quita/pone sin cortar una grabación que esté en curso
        if self.panel.isVisible():
            self.hide_panel(cancel_recording=False)
        else:
            self.show_panel()

    def _adjust_size(self):
        self.adjustSize()
        self._dock()

    # ---------- La isla: anclaje, animación y auto-ocultado ----------
    def _dock(self):
        """Centra la ventana en el borde superior de la pantalla."""
        screen = self._dock_screen or QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.geometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() - int(self._offset)
        self.move(x, y)

    def _set_pill_width(self, value):
        self.pill.setFixedWidth(int(value))
        self._adjust_size()

    def _animate_pill_width(self, target):
        target = int(target)
        start = self.pill.width()
        if not self.isVisible() or abs(start - target) < 2:
            self._pill_anim.stop()
            self._set_pill_width(target)
            return
        self._pill_anim.stop()
        self._pill_anim.setStartValue(start)
        self._pill_anim.setEndValue(target)
        self._pill_anim.start()

    def _set_offset(self, value):
        self._offset = float(value)
        self._dock()

    def _animate_offset(self, target):
        self._offset_anim.stop()
        self._offset_anim.setStartValue(float(self._offset))
        self._offset_anim.setEndValue(float(target))
        self._offset_anim.start()

    def _is_busy(self):
        return bool(
            self._status_sticky
            or self._tool_running
            or self.recorder.is_recording
            or (self.worker is not None and self.worker.isRunning())
            or (self.stt_worker is not None and self.stt_worker.isRunning())
            or self.speaker.player.playbackState() == self.speaker.player.PlaybackState.PlayingState
        )

    def _kick_autohide(self):
        if config.island_autohide():
            self.hide_timer.start(AUTOHIDE_MS)
        else:
            self.hide_timer.stop()

    def _maybe_autohide(self):
        if not config.island_autohide() or self._hidden:
            return
        if (
            self.panel.isVisible()
            or self._is_busy()
            or self.underMouse()
            or QApplication.activeModalWidget() is not None
        ):
            self.hide_timer.start(AUTOHIDE_MS)
            return
        self._hidden = True
        self._animate_offset(max(0, self.height() - PEEK))

    def reveal(self):
        """Saca la isla si estaba escondida y reinicia el temporizador."""
        if self._hidden:
            self._hidden = False
            self._animate_offset(0)
        self._kick_autohide()

    def enterEvent(self, event):
        self.reveal()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._kick_autohide()
        super().leaveEvent(event)

    def _apply_avatar_style(self):
        # Opción 1: píldora dinámica por defecto. Modo orbe queda disponible.
        style = config.get_avatar_style()
        self.orb.set_shape("pill" if style == "pill" else "orb")
        if style == "pill":
            self.orb.setFixedSize(72, 26)
            self.orb.set_draw_shell(False)
            self.pill.setVisible(True)
            self.pill.setMinimumWidth(PILL_MIN_WIDTH)
            self.pill.setMaximumWidth(PILL_MAX_WIDTH)
        else:
            self.orb.setFixedSize(ORB_SIZE, ORB_SIZE)
            self.orb.set_draw_shell(True)
            self.pill.setMinimumWidth(ORB_SIZE + 24 + 2 * BTN + 16)
            self.pill.setMaximumWidth(ORB_SIZE + 24 + 2 * BTN + 16)
            self.pill.setFixedHeight(ORB_SIZE + 16)
            self.status_label.setVisible(False)
        self._sync_pill()

    # ---------- Estado en píldora (sin burbuja) ----------
    def show_status(self, text, ms=None, sticky=False):
        text = " ".join((text or "").split())
        if not text:
            return
        if len(text) > 72:
            text = text[:69] + "..."
        self._status_sticky = bool(sticky)
        self.status_label.setText(text)
        self.status_label.setVisible(True)
        self._sync_pill()
        if ms is None and not sticky:
            ms = 3500
        if ms:
            self.status_timer.start(ms)

    def _clear_status_if_idle(self):
        busy = (
            self._status_sticky
            or self._tool_running
            or self.recorder.is_recording
            or (self.worker is not None and self.worker.isRunning())
            or (self.stt_worker is not None and self.stt_worker.isRunning())
            or self.speaker.player.playbackState() == self.speaker.player.PlaybackState.PlayingState
        )
        if not busy:
            self.status_label.clear()
            self.status_label.setVisible(False)
            self._sync_pill()

    def _sync_pill(self):
        style = config.get_avatar_style()
        if style != "pill":
            # modo orbe: que se vea el orbe sin texto
            self.pill.setFixedSize(ORB_SIZE + 24 + 2 * BTN + 16, ORB_SIZE + 16)
            self._adjust_size()
            return

        self.pill.setFixedHeight(PILL_HEIGHT)
        if self.status_label.isVisible() and self.status_label.text().strip():
            fm = self.status_label.fontMetrics()
            text_w = fm.horizontalAdvance(self.status_label.text()) + 8
            width = 14 + 72 + 8 + text_w + 8 + BTN + 8 + BTN + 14
            width = max(PILL_MIN_WIDTH, min(PILL_MAX_WIDTH, width))
        else:
            width = PILL_MIN_WIDTH
        self._animate_pill_width(width)
        self.reveal()

    # ---------- Configuración ----------
    def request_settings(self):
        QTimer.singleShot(0, self.open_settings)

    def _open_first_time(self):
        self.show_panel()
        self.open_settings()

    def open_settings(self):
        was_visible = self.panel.isVisible()
        dialog = SettingsDialog(self)
        try:
            accepted = dialog.exec()
        except Exception as error:
            self.show_status(f"Error en configuración: {error}", 8000)
            return
        if accepted:
            # Aplicar después de cerrar el diálogo para evitar cierres/crashes por reentrada UI.
            QTimer.singleShot(0, self._apply_saved_settings)
        elif was_visible:
            self.show_panel()

    def _apply_saved_settings(self):
        try:
            reload_client()
            self._apply_avatar_style()
            self.orb.set_theme(config.get_theme())
        except Exception as error:
            self.show_status(f"No se pudo aplicar: {error}", 8000)
            return
        if is_configured():
            self.show_status("Configuración guardada", 2200)
        else:
            self.show_status("Falta configurar un proveedor", 5000)

    def eventFilter(self, obj, event):
        # Clic fuera de la ventana => ocultar panel (comportamiento tipo Cocou)
        if event.type() == QEvent.Type.MouseButtonPress and self.panel.isVisible():
            # Ignorar clics cuando hay un diálogo modal (ej. Configuración) abierto
            if QApplication.activeModalWidget() is not None:
                return super().eventFilter(obj, event)
            try:
                gp = event.globalPosition().toPoint()
                w = QApplication.widgetAt(gp)
            except Exception:
                w = None
            if w is None or (w is not self and not self.isAncestorOf(w)):
                busy = (
                    self.recorder.is_recording
                    or (self.worker is not None and self.worker.isRunning())
                    or (self.stt_worker is not None and self.stt_worker.isRunning())
                )
                if not busy:
                    self.hide_panel()
        return super().eventFilter(obj, event)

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
        self.status_timer.stop()
        self._status_sticky = False
        self._tool_running = False
        self.orb.set_state("thinking")
        self.show_status("Pensando...", sticky=True)
        self.input.clear()
        self.input.setPlaceholderText("Pensando...")
        self.set_busy(True)

        self.worker = AIWorker(text)
        self.worker.finished_response.connect(self.show_response)
        self.worker.status.connect(self.on_tool_status)
        self.worker.start()

    def on_tool_status(self, tool_name):
        labels = {
            "look_at_screen": "Mirando tu pantalla...",
            "open_app": "Abriendo aplicación...",
            "open_url": "Abriendo página...",
            "web_search": "Buscando en la web...",
            "volume": "Ajustando volumen...",
            "screenshot": "Tomando captura...",
            "system_info": "Revisando el sistema...",
            "lock_pc": "Bloqueando equipo...",
            "power": "Ejecutando acción...",
            "run_command": "Ejecutando comando...",
            "open_path": "Abriendo ruta...",
            "type_text": "Escribiendo...",
            "press_keys": "Enviando teclas...",
            "close_app": "Cerrando aplicación...",
        }
        self._tool_running = True
        self.orb.set_state("thinking")
        self.show_status(labels.get(tool_name, "Trabajando..."), sticky=True)

    def show_response(self, response):
        self._tool_running = False
        self._status_sticky = False
        self.last_response = response
        self.status_timer.stop()
        self.restore_input()
        if self.panel.isVisible():
            self.input.setFocus()

        # La onda/píldora se mantiene en "pensando" hasta que empiece el audio
        if not self.speaker.speak(response):
            self.orb.set_state("idle")
            self.show_status(response, ms=max(3500, min(12000, len(response) * 55)))

    # ---------- Voz ----------
    def on_speaking_changed(self, speaking):
        self.orb.set_state("speaking" if speaking else "idle")
        if speaking:
            if self.last_response:
                self.show_status(self.last_response, sticky=True)
        else:
            self._tool_running = False
            self._status_sticky = False
            # dejar que la última respuesta se desvanezca
            if self.last_response:
                self.show_status(self.last_response, ms=2600)
            else:
                self._clear_status_if_idle()

    def on_voice_error(self, message):
        self.orb.set_state("idle")
        self._status_sticky = False
        self.show_status(self.last_response or f"Voz: {message[:90]}", 5000)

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
            self.show_status("Configura un proveedor para usar el micrófono", 5000)
            self.request_settings()
            return

        self.speaker.stop()
        self.recorder.start()

    def on_recording_changed(self, recording):
        if recording:
            self.orb.set_state("listening")
            self.mic_button.set_recording(True)
            self.mic_button.setToolTip("Detener y enviar")
            self.input.setPlaceholderText("Escuchando... pulsa el cuadrito rojo para enviar")
            self.input.setDisabled(True)
            self.send_button.setDisabled(True)
            self.show_status("Escuchando...", sticky=True)
        else:
            self.mic_button.set_recording(False)
            self.mic_button.setToolTip("Hablar con AVI")
            self.orb.set_level(0.0)

    def on_recording_finished(self, path):
        self.orb.set_state("thinking")
        self.input.setPlaceholderText("Transcribiendo...")
        self.mic_button.setDisabled(True)
        self.show_status("Transcribiendo...", sticky=True)
        self.stt_worker = STTWorker(path)
        self.stt_worker.text_ready.connect(self.on_transcribed)
        self.stt_worker.failed.connect(self.on_mic_error)
        self.stt_worker.start()

    def on_transcribed(self, text):
        self.restore_input()
        if not text:
            self.orb.set_state("idle")
            self.show_status("No te entendí", 2500)
            return
        self.input.setText(text)
        self.respond()

    def on_mic_error(self, message):
        self.orb.set_state("idle")
        self._status_sticky = False
        self.restore_input()
        self.show_status(f"Micrófono: {message[:90]}", 5000)

    # ---------- Ratón: arrastrar, clic en la píldora, menú ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
            pos = event.position().toPoint()
            if self.pill.geometry().contains(pos):
                self.toggle_panel()
        self._press_pos = None

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        toggle = menu.addAction(
            "Ocultar panel" if self.panel.isVisible() else "Mostrar panel"
        )
        autohide = menu.addAction("Ocultar automáticamente")
        autohide.setCheckable(True)
        autohide.setChecked(config.island_autohide())
        settings = menu.addAction("Configuración")
        menu.addSeparator()
        quit_action = menu.addAction("Salir")

        chosen = menu.exec(event.globalPos())
        if chosen == toggle:
            self.toggle_panel()
        elif chosen == autohide:
            config.update(island_autohide=autohide.isChecked())
            self.reveal()
        elif chosen == settings:
            self.open_settings()
        elif chosen == quit_action:
            QApplication.quit()

    # ---------- Posición inicial ----------
    def show_island(self):
        self._dock_screen = self.screen() or QApplication.primaryScreen()
        self._offset = 0.0
        self._hidden = False
        self.adjustSize()
        self._dock()
        self.show()
        self.activateWindow()
        self._kick_autohide()

    show_at_bottom = show_island  # nombre anterior, por compatibilidad