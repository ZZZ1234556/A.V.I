import math
import random

from PySide6.QtCore import Qt, QSize, QTimer, QRectF
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QWidget

N_BARS = 27  # impar, para que haya una barra justo en el centro

# Cada tema tiene un (barra brillante, barra tenue) por estado: se alternan,
# como el negro y el gris de la imagen de referencia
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


def _rgb(hex_color):
    c = QColor(hex_color)
    return [float(c.red()), float(c.green()), float(c.blue())]


def _envelope(i):
    """Forma de campana: las barras del centro suben más que las de las orillas."""
    x = (i - (N_BARS - 1) / 2) / ((N_BARS - 1) / 2)  # de -1 a 1
    return 0.18 + 0.82 * math.cos(x * math.pi / 2) ** 2


class AvatarWidget(QWidget):
    """Onda de sonido de AVI.

    - idle: todas las barras quietas, convertidas en puntitos.
    - thinking: los puntitos laten suavemente en ola.
    - listening: las barras siguen el volumen de tu voz (micrófono).
    - speaking: las barras se mueven como una onda de voz.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.state = "idle"
        self.t = 0.0
        self.heights = [0.0] * N_BARS
        self.phases = [random.uniform(0, 6.28) for _ in range(N_BARS)]
        self.level = 0.0
        self.level_target = 0.0
        self.palette = THEMES["clasico"]
        self.bright = _rgb(self.palette["idle"][0])
        self.dim = _rgb(self.palette["idle"][1])

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)  # ~30 fps

    def sizeHint(self):
        return QSize(320, 100)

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
        self.t += 0.033
        dirty = False

        # Transición suave de color
        goal_bright, goal_dim = (_rgb(c) for c in self.palette[self.state])
        for current, goal in ((self.bright, goal_bright), (self.dim, goal_dim)):
            for k in range(3):
                diff = goal[k] - current[k]
                if abs(diff) > 0.4:
                    current[k] += diff * 0.18
                    dirty = True
                elif diff != 0.0:
                    current[k] = goal[k]
                    dirty = True

        self.level += (self.level_target - self.level) * 0.5

        n = N_BARS
        if self.state == "speaking":
            env = 0.30 + 0.70 * abs(math.sin(self.t * 4.6)) * (
                0.75 + 0.25 * math.sin(self.t * 1.3)
            )
            targets = [
                min(1.0, env * _envelope(i) * 1.25 * (
                    0.30 + 0.70 * abs(math.sin(self.t * (6.5 + i * 0.45) + self.phases[i]))
                ))
                for i in range(n)
            ]
            smoothing = 0.45
        elif self.state == "listening":
            targets = [
                min(1.0, self.level * _envelope(i) * 1.3 * (
                    0.35 + 0.65 * abs(math.sin(self.t * (7 + i * 0.5) + self.phases[i]))
                ))
                for i in range(n)
            ]
            smoothing = 0.5
        elif self.state == "thinking":
            targets = [
                max(0.0, 0.07 + 0.09 * math.sin(self.t * 4.5 - i * 0.55))
                for i in range(n)
            ]
            smoothing = 0.3
        else:
            targets = [0.0] * n
            smoothing = 0.3

        for i, goal in enumerate(targets):
            diff = goal - self.heights[i]
            if abs(diff) < 0.002:
                if self.heights[i] != goal:
                    self.heights[i] = goal
                    dirty = True
            else:
                self.heights[i] += diff * smoothing
                dirty = True

        if dirty:
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Fondo casi invisible: así Windows deja agarrar y arrastrar toda la zona
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))

        w, h = self.width(), self.height()
        pitch = (w * 0.94) / N_BARS
        bw = max(3.0, min(pitch * 0.55, h * 0.12))   # ancho de barra = diámetro del punto
        x0 = (w - pitch * N_BARS) / 2 + pitch / 2
        max_h = h * 0.92
        cy = h / 2

        p.setPen(Qt.PenStyle.NoPen)
        for i, value in enumerate(self.heights):
            bh = bw + max(0.0, min(1.0, value)) * (max_h - bw)
            x = x0 + i * pitch
            rect = QRectF(x - bw / 2, cy - bh / 2, bw, bh)

            # Sombrita oscura para que se vea sobre fondos claros
            p.setBrush(QColor(6, 10, 18, 70))
            p.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), bw / 2 + 1, bw / 2 + 1)

            c = self.bright if i % 2 == 0 else self.dim
            p.setBrush(QColor(int(c[0]), int(c[1]), int(c[2])))
            p.drawRoundedRect(rect, bw / 2, bw / 2)

        p.end()
