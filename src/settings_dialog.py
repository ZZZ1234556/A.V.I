from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QCheckBox
)
from PySide6.QtCore import Qt

import config

MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
]


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configuración de IVI")
        self.setMinimumWidth(340)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        layout.addWidget(QLabel("API key de Groq"))
        self.key_input = QLineEdit(config.get_api_key())
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("gsk_...")
        layout.addWidget(self.key_input)

        self.show_key = QCheckBox("Mostrar clave")
        self.show_key.toggled.connect(
            lambda on: self.key_input.setEchoMode(
                QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password
            )
        )
        layout.addWidget(self.show_key)

        link = QLabel(
            '<a href="https://console.groq.com/keys" style="color:#67D9FF">'
            "Obtén una API key gratis en console.groq.com</a>"
        )
        link.setOpenExternalLinks(True)
        layout.addWidget(link)

        layout.addWidget(QLabel("Modelo"))
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.addItems(MODELS)
        self.model_box.setCurrentText(config.get_model())
        layout.addWidget(self.model_box)

        note = QLabel(
            "La clave se guarda solo en tu PC (%APPDATA%\\IVI), "
            "nunca dentro del programa."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#6E9DB8; font-size:10px;")
        layout.addWidget(note)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Guardar")
        save.setDefault(True)
        save.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def save(self):
        config.update(
            groq_api_key=self.key_input.text().strip(),
            model=self.model_box.currentText().strip() or config.DEFAULT_MODEL,
        )
        self.accept()
