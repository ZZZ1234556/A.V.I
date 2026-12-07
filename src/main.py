import sys
import traceback
import atexit
import providers

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

import config
from interface import AVIWindow


def _excepthook(exc_type, exc, tb):
    traceback.print_exception(exc_type, exc, tb)


sys.excepthook = _excepthook
atexit.register(providers.stop_ollama)

# Windows agrupa por "identidad de aplicación": sin esto la barra de tareas muestra el icono de Python
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AVI.Asistente.Virtual")
    except Exception:
        pass

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setApplicationName("AVI")
app.setWindowIcon(QIcon(str(config.resource_path("AVI.ico"))))

window = AVIWindow()
window.show_island()

sys.exit(app.exec())