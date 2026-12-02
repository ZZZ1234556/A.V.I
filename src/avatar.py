import math
import random

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush
from PySide6.QtWidgets import QWidget

STATE_COLORS = {
    "idle": QColor("#67D9FF"),
    "thinking": QColor("#B388FF"),
    "speaking": QColor("#5CFFB0"),
}
BAR_COLOR = QColor("#0B1220")  # mismo color que el fondo de la ventana

# Alturas de las barras en reposo (quietas), como en la imagen de referencia
IDLE_BARS = [0.20, 0.38, 0.62, 0.46, 0.82, 0.50, 0.66, 0.36, 0.22]


class AvatarWidget(QWidget):
    """Avatar de IVI: disco con barras de sonido y ondas laterales.

    - idle: todo quieto.
    - thinking: solo las ondas laterales palpitan.
    - speaking: las barras se mueven como una onda de voz.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(120)
        self.setMaximumHeight(180)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.state = "idle"
        self.color = QColor(STATE_COLORS["idle"])
        self.t = 0.0
        self.bars = list(IDLE_BARS)
        self.glow = 0.0
        self.phases = [random.uniform(0, 6.28) for _ in IDLE_BARS]

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)  # ~30 fps

    def set_state(self, state):
        if state in STATE_COLORS:
            self.state = state

    @staticmethod
    def _approach(value, goal):
        diff = goal - value
        if diff == 0:
            return value
        step = int(diff * 0.2)
        if step == 0:
            step = 1 if diff > 0 else -1
        return value + step

    def _tick(self):
        self.t += 0.033
        dirty = self.state == "thinking"

        # Transicion suave de color
        target = STATE_COLORS[self.state]
        r, g, bl = self.color.red(), self.color.green(), self.color.blue()
        nr = self._approach(r, target.red())
        ng = self._approach(g, target.green())
        nb = self._approach(bl, target.blue())
        if (nr, ng, nb) != (r, g, bl):
            self.color.setRgb(nr, ng, nb)
            dirty = True

        # Barras
        if self.state == "speaking":
            env = 0.30 + 0.70 * abs(math.sin(self.t * 4.6)) * (
                0.75 + 0.25 * math.sin(self.t * 1.3)
            )
            targets = []
            for i in range(len(IDLE_BARS)):
                weight = 1.0 - abs(i - 4) / 8 * 0.55
                wobble = 0.30 + 0.70 * abs(
                    math.sin(self.t * (6.5 + i * 0.9) + self.phases[i])
                )
                targets.append(min(1.0, env * wobble * weight * 1.15 + 0.06))
            smoothing = 0.45
            glow_target = env
        else:
            targets = IDLE_BARS
            smoothing = 0.25
            glow_target = 0.0

        for i, goal in enumerate(targets):
            diff = goal - self.bars[i]
            if abs(diff) < 0.003:
                if self.bars[i] != goal:
                    self.bars[i] = goal
                    dirty = True
            else:
                self.bars[i] += diff * smoothing
                dirty = True

        gdiff = glow_target - self.glow
        if abs(gdiff) > 0.003:
            self.glow += gdiff * 0.3
            dirty = True

        if dirty:
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        R = min(w * 0.26, h * 0.36)
        c = self.color

        # Ondas laterales (dos a cada lado)
        for k, (radius, span) in enumerate(((1.40, 36), (1.80, 40))):
            if self.state == "speaking":
                alpha = int(150 + 105 * self.glow)
            elif self.state == "thinking":
                alpha = int(90 + 165 * (0.5 + 0.5 * math.sin(self.t * 5 - k * 1.3)))
            else:
                alpha = 255
            col = QColor(c)
            col.setAlpha(max(0, min(255, alpha)))
            pen = QPen(col, R * 0.10)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            rect = QRectF(cx - radius * R, cy - radius * R, 2 * radius * R, 2 * radius * R)
            p.drawArc(rect, int(-span * 16), int(2 * span * 16))            # derecha
            p.drawArc(rect, int((180 - span) * 16), int(2 * span * 16))     # izquierda

        # Disco
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawEllipse(QPointF(cx, cy), R, R)

        # Barras de sonido
        gap = R * 0.165
        bw = R * 0.085
        max_half = R * 0.58
        p.setBrush(QBrush(BAR_COLOR))
        for i, value in enumerate(self.bars):
            x = cx + (i - 4) * gap
            hh = max(bw / 2, value * max_half)
            p.drawRoundedRect(QRectF(x - bw / 2, cy - hh, bw, 2 * hh), bw / 2, bw / 2)

        p.end()