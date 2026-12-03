from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QCheckBox
)
from PySide6.QtCore import Qt

import config
from mic import list_microphones

VOICES = [
    ("es-MX-DaliaNeural", "Dalia (México)"),
    ("es-SV-LorenaNeural", "Lorena (El Salvador)"),
    ("es-ES-ElviraNeural", "Elvira (España)"),
    ("es-AR-ElenaNeural", "Elena (Argentina)"),
    ("es-CO-SalomeNeural", "Salomé (Colombia)"),
    ("es-US-PalomaNeural", "Paloma (EE. UU.)"),
    ("es-CL-CatalinaNeural", "Catalina (Chile)"),
    ("es-PE-CamilaNeural", "Camila (Perú)"),
    ("es-VE-PaolaNeural", "Paola (Venezuela)"),
]

MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
]


DIALOG_STYLE = """
    QDialog, QLabel, QCheckBox {
        background-color: #0B1220;
        color: #E0F4FF;
        font-family: "Segoe UI";
    }
    QLineEdit, QComboBox {
        background: #152438;
        border: 1px solid #28516D;
        border-radius: 8px;
        padding: 6px;
        color: white;
    }
    QComboBox QAbstractItemView {
        background: #152438;
        color: white;
        selection-background-color: #12658A;
    }
    QPushButton {
        background: #12658A;
        border: none;
        border-radius: 8px;
        padding: 8px 14px;
        color: white;
    }
    QPushButton:hover {
        background: #168AB8;
    }
"""


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowTitle("Configuración de AVI")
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

        self.voice_on = QCheckBox("AVI habla en voz alta")
        self.voice_on.setChecked(config.voice_enabled())
        layout.addWidget(self.voice_on)

        layout.addWidget(QLabel("Voz"))
        self.voice_box = QComboBox()
        for code, label in VOICES:
            self.voice_box.addItem(label, code)
        index = self.voice_box.findData(config.get_voice())
        self.voice_box.setCurrentIndex(index if index >= 0 else 0)
        layout.addWidget(self.voice_box)

        layout.addWidget(QLabel("Micrófono"))
        self.mic_box = QComboBox()
        self.mic_box.addItem("Predeterminado de Windows", "")
        for mic_id, name in list_microphones():
            self.mic_box.addItem(name, mic_id)
        index = self.mic_box.findData(config.get_mic())
        self.mic_box.setCurrentIndex(index if index >= 0 else 0)
        layout.addWidget(self.mic_box)

        note = QLabel(
            "La clave se guarda solo en tu PC (%APPDATA%\\AVI), "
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
            voice=self.voice_box.currentData(),
            voice_enabled=self.voice_on.isChecked(),
            mic=self.mic_box.currentData() or "",
        )
        self.accept()