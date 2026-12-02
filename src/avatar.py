import math
import random

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QRadialGradient, QPen, QBrush, QPainterPath
)
from PySide6.QtWidgets import QWidget

STATE_COLORS = {
    "idle": QColor("#67D9FF"),
    "thinking": QColor("#B388FF"),
    "speaking": QColor("#5CFFB0"),
}


class AvatarWidget(QWidget):
    """Avatar animado de IVI: un nucleo con ojos que parpadean."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(110)
        self.setMaximumHeight(170)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.state = "idle"
        self.color = QColor(STATE_COLORS["idle"])
        self.t = 0.0
        self.next_blink = 2.0
        self.blink_until = 0.0
        self.mouth = 0.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)  # ~30 fps

    def set_state(self, state):
        if state in STATE_COLORS:
            self.state = state

    def _tick(self):
        self.t += 0.033

        # Transicion suave de color
        target = STATE_COLORS[self.state]
        self.color.setRed(int(self.color.red() + (target.red() - self.color.red()) * 0.15))
        self.color.setGreen(int(self.color.green() + (target.green() - self.color.green()) * 0.15))
        self.color.setBlue(int(self.color.blue() + (target.blue() - self.color.blue()) * 0.15))

        # Parpadeo
        if self.t >= self.next_blink:
            self.blink_until = self.t + 0.16
            self.next_blink = self.t + random.uniform(2.5, 5.0)

        # Boca al hablar
        if self.state == "speaking":
            goal = abs(math.sin(self.t * 11)) * random.uniform(0.4, 1.0)
        else:
            goal = 0.0
        self.mouth += (goal - self.mouth) * 0.4

        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        breathe = 1 + 0.03 * math.sin(self.t * 2.2)
        r = min(w, h) * 0.36 * breathe
        c = self.color

        # Resplandor
        glow = QRadialGradient(QPointF(cx, cy), r * 1.9)
        g0 = QColor(c); g0.setAlpha(90)
        g1 = QColor(c); g1.setAlpha(0)
        glow.setColorAt(0.45, g0)
        glow.setColorAt(1.0, g1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(cx, cy), r * 1.9, r * 1.9)

        # Cara
        face = QRadialGradient(QPointF(cx - r * 0.3, cy - r * 0.4), r * 1.4)
        face.setColorAt(0.0, QColor("#1B3350"))
        face.setColorAt(1.0, QColor("#0A1424"))
        p.setBrush(QBrush(face))
        p.setPen(QPen(c, 2.5))
        p.drawEllipse(QPointF(cx, cy), r, r)

        # Anillo giratorio al pensar
        if self.state == "thinking":
            ring = QRectF(cx - r * 1.2, cy - r * 1.2, r * 2.4, r * 2.4)
            pen = QPen(c, 3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            start = int(-self.t * 300 * 16) % (360 * 16)
            p.drawArc(ring, start, 100 * 16)
            p.drawArc(ring, start + 180 * 16, 100 * 16)

        # Ojos
        blinking = self.t < self.blink_until
        eye_w = r * 0.26
        eye_h = r * 0.05 if blinking else r * 0.34
        look = math.sin(self.t * 3) * r * 0.08 if self.state == "thinking" else 0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        for side in (-1, 1):
            ex = cx + side * r * 0.36 + look
            ey = cy - r * 0.12
            p.drawRoundedRect(
                QRectF(ex - eye_w / 2, ey - eye_h / 2, eye_w, eye_h),
                eye_w / 2, eye_w / 2,
            )

        # Boca
        my = cy + r * 0.42
        if self.state == "speaking":
            mh = r * (0.06 + 0.26 * self.mouth)
            mw = r * 0.42
            p.setBrush(QBrush(c))
            p.drawRoundedRect(QRectF(cx - mw / 2, my - mh / 2, mw, mh), mh / 2, mh / 2)
        else:
            path = QPainterPath()
            path.moveTo(cx - r * 0.22, my - r * 0.03)
            path.quadTo(cx, my + r * 0.14, cx + r * 0.22, my - r * 0.03)
            pen = QPen(c, 2.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

        p.end()
