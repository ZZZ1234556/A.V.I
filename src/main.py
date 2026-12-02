import sys

from PySide6.QtWidgets import QApplication
from interface import AVIWindow


app = QApplication(sys.argv)

app.setApplicationName("AVI")

window = AVIWindow()
window.show_at_bottom()

sys.exit(app.exec())