
import sys

from PySide6.QtWidgets import QApplication
from interface import IVIWindow


app = QApplication(sys.argv)

app.setApplicationName("IVI")

window = IVIWindow()
window.show_at_bottom()

sys.exit(app.exec())
