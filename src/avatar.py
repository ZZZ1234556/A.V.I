import math
import random

from PySide6.QtCore import Qt, QSize, QTimer, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QRadialGradient, QPen, QLinearGradient, QCursor
from PySide6.QtWidgets import QWidget

N_BARS = 27  # impar, para que haya una barra justo en el centro
N_BARS_PILL = 13

# Cada tema tiene un (barra brillante, barra tenue) por estado: se alternan
THEMES = {
    "clasico": {
        "idle": ("#E8F4FB", "#8CA5B5"),
        "thinking": ("#C3A2FF", "#8466C7"),
        "listening": ("#FF9A9A", "#C46A6A"),
        "speaking": ("#67D9FF", "#3B93B5"),
    },
    "oceano": {
        "idle": ("#DCEBFF", "#8099C4"),
        "thinking": ("#9DB8FF", "#5C74C2"),
        "listening": ("#FFB0A0", "#C77566"),
        "speaking": ("#4D8DFF", "#2F5BB8"),
    },
    "bosque": {
        "idle": ("#E6F6E9", "#8FAE95"),
        "thinking": ("#C7E8A5", "#86A45F"),
        "listening": ("#FFB59A", "#C47C62"),
        "speaking": ("#5CFFB0", "#32A875"),
    },
    "rosa": {
        "idle": ("#FBE8F2", "#B58AA2"),
        "thinking": ("#E3A2FF", "#A66BC4"),
        "listening": ("#FF9AAE", "#C46A7D"),
        "speaking": ("#FF6FB5", "#B83F82"),
    },
    "mono": {
        "idle": ("#F2F2F2", "#9A9A9A"),
        "thinking": ("#D0D0D0", "#7A7A7A"),
        "listening": ("#FFFFFF", "#A0A0A0"),
        "speaking": ("#FFFFFF", "#8C8C8C"),
    },
}

THEME_LABELS = [
    ("clasico", "Clásico (cian)"),
    ("oceano", "Océano (azul)"),
    ("bosque", "Bosque (verde)"),
    ("rosa", "Rosa"),
    ("mono", "Blanco y negro"),
]


# Qué tan rápido siguen los ojos al cursor (0.1 = lento, 0.6 = casi instantáneo)
EYE_SPEED = 0.4


def _rgb(hex_color):
    c = QColor(hex_color)
    return [float(c.red()), float(c.green()), float(c.blue())]


def _envelope(i, n):
    """Forma de campana: las barras del centro suben más que las de las orillas."""
    x = (i - (n - 1) / 2) / max(1, ((n - 1) / 2))  # de -1 a 1
    return 0.18 + 0.82 * math.cos(x * math.pi / 2) ** 2


class AvatarWidget(QWidget):
    """Avatar de AVI.

    Modos:
    - orb: orbe flotante con onda dentro.
    - pill: visual compacta (ojitos en idle, barras al hablar/escuchar/pensar).

    draw_shell:
    - True: dibuja cuerpo/fondo del orbe/píldora (modo independiente).
    - False: dibuja solo el contenido (para incrustarlo en una píldora dinámica).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.shape = "pill"  # "orb" | "pill"
        self.draw_shell = True
        self.state = "idle"
        self.t = 0.0
        self._n = N_BARS_PILL
        self.heights = [0.0] * self._n
        self.phases = [random.uniform(0, 6.28) for _ in range(self._n)]
        self.level = 0.0
        self.level_target = 0.0
        self.palette = THEMES["clasico"]
        self.bright = _rgb(self.palette["idle"][0])
        self.dim = _rgb(self.palette["idle"][1])
        self._eye = QPointF(0.0, 0.0)
        self._eye_target = QPointF(0.0, 0.0)
        self._blink = 0.0
        self._next_blink = 2.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)  # ~60 fps (ojos más fluidos)

    def sizeHint(self):
        if self.shape == "pill":
            return QSize(72, 36)
        return QSize(96, 96)

    def set_shape(self, shape):
        shape = "pill" if shape == "pill" else "orb"
        if self.shape == shape:
            return
        self.shape = shape
        self._n = N_BARS_PILL if shape == "pill" else N_BARS
        self.heights = [0.0] * self._n
        self.phases = [random.uniform(0, 6.28) for _ in range(self._n)]
        self.updateGeometry()
        self.update()

    def set_draw_shell(self, value):
        self.draw_shell = bool(value)
        self.update()

    def set_theme(self, name):
        self.palette = THEMES.get(name, THEMES["clasico"])

    def set_state(self, state):
        if state in self.palette:
            self.state = state
            if state != "listening":
                self.level_target = 0.0

    def set_level(self, level):
        """Volumen del micrófono (0 a 1) mientras se graba."""
        self.level_target = max(0.0, min(1.0, level * 3.0))

    def _tick(self):
        self.t += 0.016
        dirty = False

        # Transición suave de color
        goal_bright, goal_dim = (_rgb(c) for c in self.palette[self.state])
        for current, goal in ((self.bright, goal_bright), (self.dim, goal_dim)):
            for k in range(3):
                diff = goal[k] - current[k]
                if abs(diff) > 0.4:
                    current[k] += diff * 0.1
                    dirty = True
                elif diff != 0.0:
                    current[k] = goal[k]
                    dirty = True

        self.level += (self.level_target - self.level) * 0.3

        # Ojos: siguen el cursor cuando está en idle (modo pill)
        if self.shape == "pill" and self.state == "idle":
            try:
                gp = QCursor.pos()
                local = self.mapFromGlobal(gp)
                cx, cy = self.width() / 2, self.height() / 2
                dx = local.x() - cx
                dy = local.y() - cy
                dist = math.hypot(dx, dy) or 1.0
                max_off = 6.0
                # cuando el cursor está lejos, mira en esa dirección; cerca, menos
                scale = min(1.0, dist / 110.0)
                self._eye_target = QPointF((dx / dist) * max_off * scale, (dy / dist) * max_off * 0.55 * scale)
            except Exception:
                self._eye_target = QPointF(0.0, 0.0)
            # parpadeo
            self._next_blink -= 0.016
            if self._next_blink <= 0:
                self._blink = 1.0
                self._next_blink = random.uniform(2.2, 4.8)
            if self._blink > 0:
                self._blink = max(0.0, self._blink - 0.07)
        else:
            self._eye_target = QPointF(0.0, 0.0)
            self._blink = 0.0

        # suavizar movimiento de ojos
        ex = self._eye_target.x() - self._eye.x()
        ey = self._eye_target.y() - self._eye.y()
        if abs(ex) > 0.1 or abs(ey) > 0.1:
            self._eye.setX(self._eye.x() + ex * EYE_SPEED)
            self._eye.setY(self._eye.y() + ey * EYE_SPEED)
            dirty = True

        n = self._n
        if self.state == "speaking":
            env = 0.30 + 0.70 * abs(math.sin(self.t * 4.6)) * (
                0.75 + 0.25 * math.sin(self.t * 1.3)
            )
            targets = [
                min(1.0, env * _envelope(i, n) * 1.25 * (
                    0.30 + 0.70 * abs(math.sin(self.t * (6.5 + i * 0.45) + self.phases[i]))
                ))
                for i in range(n)
            ]
            smoothing = 0.26
        elif self.state == "listening":
            targets = [
                min(1.0, self.level * _envelope(i, n) * 1.3 * (
                    0.35 + 0.65 * abs(math.sin(self.t * (7 + i * 0.5) + self.phases[i]))
                ))
                for i in range(n)
            ]
            smoothing = 0.3
        elif self.state == "thinking":
            targets = [
                max(0.0, 0.10 + 0.14 * math.sin(self.t * 5.0 - i * 0.55))
                for i in range(n)
            ]
            smoothing = 0.17
        else:
            targets = [0.02 + 0.01 * math.sin(self.t * 1.8 - i * 0.25) for i in range(n)]
            smoothing = 0.14

        if len(self.heights) != n:
            self.heights = [0.0] * n
            self.phases = [random.uniform(0, 6.28) for _ in range(n)]
        for i, goal in enumerate(targets):
            diff = goal - self.heights[i]
            if abs(diff) < 0.002:
                if self.heights[i] != goal:
                    self.heights[i] = goal
                    dirty = True
            else:
                self.heights[i] += diff * smoothing
                dirty = True

        # modo idle en pill siempre anima un poquito (ojos)
        if self.shape == "pill" and self.state == "idle":
            dirty = True
        if dirty:
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Fondo casi invisible para mantener la ventana arrastrable
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))

        if self.shape == "pill":
            self._paint_pill(p)
        else:
            self._paint_orb(p)
        p.end()

    def _paint_orb(self, p):
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        radius = min(w, h) / 2 - 2
        accent = QColor(int(self.bright[0]), int(self.bright[1]), int(self.bright[2]))

        if self.draw_shell:
            # Halo suave exterior
            glow_radius = radius + 2
            glow = QRadialGradient(QPointF(cx, cy), glow_radius)
            glow.setColorAt(0.72, QColor(accent.red(), accent.green(), accent.blue(), 55))
            glow.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(cx, cy), glow_radius, glow_radius)

            # Cuerpo del orbe
            body = QRadialGradient(QPointF(cx - radius * 0.25, cy - radius * 0.30), radius * 1.6)
            body.setColorAt(0.0, QColor(42, 58, 78, 245))
            body.setColorAt(0.65, QColor(16, 24, 36, 245))
            body.setColorAt(1.0, QColor(10, 16, 26, 250))
            p.setBrush(body)
            p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 90), 1.2))
            p.drawEllipse(QPointF(cx, cy), radius - 4, radius - 4)

            # Brillo superior sutil
            highlight = QRadialGradient(QPointF(cx, cy - radius * 0.45), radius * 0.9)
            highlight.setColorAt(0.0, QColor(255, 255, 255, 28))
            highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(highlight)
            p.drawEllipse(QPointF(cx, cy), radius - 4, radius - 4)

        self._paint_wave(p, cx, cy, (radius - 10) * 2, (radius - 12) * 1.55, radius * 0.16)

    def _paint_pill(self, p):
        w, h = self.width(), self.height()
        accent = QColor(int(self.bright[0]), int(self.bright[1]), int(self.bright[2]))
        rect = QRectF(3, 4, w - 6, h - 8)
        radius = rect.height() / 2

        if self.draw_shell:
            # Glow
            glow = QRadialGradient(QPointF(rect.center().x(), rect.center().y()), w * 0.45)
            glow.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 30))
            glow.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawRoundedRect(rect.adjusted(-2, -4, 2, 4), radius + 4, radius + 4)

            # Body
            body = QLinearGradient(0, rect.top(), 0, rect.bottom())
            body.setColorAt(0.0, QColor(28, 36, 48, 245))
            body.setColorAt(1.0, QColor(12, 18, 28, 248))
            p.setBrush(body)
            p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 85), 1.1))
            p.drawRoundedRect(rect, radius, radius)

            # Inner notch-like sheen
            sheen = QLinearGradient(0, rect.top(), 0, rect.center().y())
            sheen.setColorAt(0.0, QColor(255, 255, 255, 18))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(sheen)
            p.drawRoundedRect(rect.adjusted(2, 2, -2, -rect.height() / 2), radius - 2, radius - 2)

        # Idle => dos ojitos que siguen cursor. Otros estados => barras de voz.
        if self.state == "idle":
            self._paint_eyes(p, rect, accent)
        else:
            self._paint_wave(p, rect.center().x(), rect.center().y(), rect.width() * 0.72, rect.height() * 0.72, 5.0)

    def _paint_eyes(self, p, rect, accent):
        cx = rect.center().x()
        cy = rect.center().y() + 1
        spacing = min(18, rect.width() * 0.22)
        eye_r = 3.2
        blink = self._blink
        open_y = max(0.35, 1.0 - blink)

        for side in (-1, 1):
            ex = cx + side * spacing + self._eye.x()
            ey = cy + self._eye.y() * 0.6
            # white/glow soft
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 35))
            p.drawEllipse(QPointF(ex, ey), eye_r + 3.5, (eye_r + 3.5) * open_y)

            color = QColor(235, 245, 252, 235)
            p.setBrush(color)
            p.drawEllipse(QPointF(ex, ey), eye_r, eye_r * open_y)

    def _paint_wave(self, p, cx, cy, inner_w, max_h, max_bw):
        n = self._n
        pitch = (inner_w * 0.92) / max(1, n)
        bw = max(2.2, min(pitch * 0.55, max_bw))
        x0 = cx - (pitch * n) / 2 + pitch / 2
        p.setPen(Qt.PenStyle.NoPen)
        for i, value in enumerate(self.heights):
            bh = bw + max(0.0, min(1.0, value)) * max(0.0, (max_h - bw))
            x = x0 + i * pitch
            rect = QRectF(x - bw / 2, cy - bh / 2, bw, bh)

            # Sombrita oscura
            p.setBrush(QColor(6, 10, 18, 80))
            p.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), bw / 2 + 1, bw / 2 + 1)

            c = self.bright if i % 2 == 0 else self.dim
            bar_color = QColor(int(c[0]), int(c[1]), int(c[2]))
            bar_color.setAlpha(245 if i % 2 == 0 else 185)
            p.setBrush(bar_color)
            p.drawRoundedRect(rect, bw / 2, bw / 2)
