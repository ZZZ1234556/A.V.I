from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget, QMessageBox,
)
from PySide6.QtCore import Qt
from PySide6.QtMultimedia import QMediaDevices

import config
import providers
from avatar import THEME_LABELS
from mic import list_microphones
from intelligence_center import IntelligenceCenter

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

DIALOG_STYLE = """
    QDialog, QLabel, QCheckBox, QTabWidget > QWidget {
        background-color: #0B1220;
        color: #E0F4FF;
        font-family: "Segoe UI";
    }
    QTabWidget::pane {
        border: 1px solid #203B55;
        border-radius: 8px;
        top: -1px;
    }
    QTabBar::tab {
        background: #101D2E;
        color: #9FC4D8;
        padding: 7px 14px;
        border: 1px solid #203B55;
        border-bottom: none;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        margin-right: 2px;
    }
    QTabBar::tab:selected {
        background: #152438;
        color: #E0F4FF;
    }
    QLineEdit, QComboBox, QPlainTextEdit {
        background: #152438;
        border: 1px solid #28516D;
        border-radius: 8px;
        padding: 6px;
        color: white;
    }
    QLineEdit:disabled, QComboBox:disabled {
        color: #6E8294;
        background: #101D2E;
    }
    QComboBox QAbstractItemView {
        background: #152438;
        color: white;
        selection-background-color: #12658A;
    }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
        border: 1px solid #28516D;
        border-radius: 4px;
        background: #152438;
    }
    QCheckBox::indicator:checked {
        background: #12658A;
        border-color: #67D9FF;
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

NOTE_STYLE = "color:#6E9DB8; font-size:10px;"


def _note(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(NOTE_STYLE)
    return label


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowTitle("Configuración de AVI")
        self.setMinimumSize(1080, 760)
        self.resize(1180, 840)
        self.setModal(True)

        # Modelo elegido por proveedor (se va guardando aquí mientras cambias de proveedor)
        self._models = {p: config.get_model(p) for p in providers.ORDER}
        self._current_provider = config.get_provider()
        self._local_consent_granted = config.local_consent()
        self._local_prompt_shown = False

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._brain_tab(), "Inteligencia")
        self.tabs.addTab(self._personal_tab(), "Personalizar")
        self.tabs.addTab(self._vision_tab(), "Visión")
        self.tabs.addTab(self._voice_tab(), "Voz y micrófono")
        root.addWidget(self.tabs)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Guardar")
        save.setDefault(True)
        save.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

    # ---------- Pestaña: Inteligencia (proveedores y API keys) ----------
    def _brain_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(6)

        inner_tabs = QTabWidget()
        provider_page = QWidget()
        layout = QVBoxLayout(provider_page)
        layout.setSpacing(6)

        layout.addWidget(QLabel("¿Con qué cerebro piensa AVI?"))
        self.provider_box = QComboBox()
        for provider in providers.ORDER:
            self.provider_box.addItem(providers.label(provider), provider)
        self.provider_box.setCurrentIndex(
            max(0, self.provider_box.findData(self._current_provider))
        )
        layout.addWidget(self.provider_box)

        layout.addWidget(QLabel("Modelo"))
        model_row = QHBoxLayout()
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        model_row.addWidget(self.model_box, 1)
        self.refresh_button = QPushButton("↻")
        self.refresh_button.setFixedWidth(40)
        self.refresh_button.setToolTip("Buscar los modelos disponibles ahora mismo")
        self.refresh_button.clicked.connect(self.refresh_models)
        model_row.addWidget(self.refresh_button)
        layout.addLayout(model_row)

        self.model_status = _note(
            "Los modelos cambian seguido: pulsa ↻ para ver los que tienes disponibles "
            "(primero escribe tu API key). Para IA local, AVI detecta los servidores activos y sus modelos."
        )
        layout.addWidget(self.model_status)

        layout.addSpacing(6)
        layout.addWidget(QLabel("API keys (solo llena las que vayas a usar)"))

        self.key_inputs = {}
        for provider in providers.KEY_PROVIDERS:
            row = QHBoxLayout()
            link = QLabel(
                f'<a href="{providers.PROVIDERS[provider]["key_url"]}" '
                f'style="color:#67D9FF">{providers.label(provider)}</a>'
            )
            link.setOpenExternalLinks(True)
            link.setToolTip("Clic para conseguir una API key")
            link.setFixedWidth(140)
            row.addWidget(link)

            edit = QLineEdit(config.get_key(provider))
            edit.setEchoMode(QLineEdit.EchoMode.Password)
            edit.setPlaceholderText("pega aquí tu key")
            self.key_inputs[provider] = edit
            row.addWidget(edit, 1)
            layout.addLayout(row)

        host_row = QHBoxLayout()
        host_label = QLabel(
            f'<a href="{providers.PROVIDERS["ollama"]["key_url"]}" '
            'style="color:#67D9FF">Ollama (dirección)</a>'
        )
        host_label.setOpenExternalLinks(True)
        host_label.setFixedWidth(140)
        host_row.addWidget(host_label)
        self.host_input = QLineEdit(config.get_ollama_host())
        self.host_input.setPlaceholderText(config.DEFAULT_OLLAMA_HOST)
        host_row.addWidget(self.host_input, 1)
        layout.addLayout(host_row)

        self.show_keys = QCheckBox("Mostrar claves")
        self.show_keys.toggled.connect(self._toggle_keys)
        layout.addWidget(self.show_keys)

        layout.addWidget(_note(
            "Las claves se guardan solo en tu PC (%APPDATA%\\AVI), nunca dentro del "
            "programa. La opción IA local detecta Ollama, LM Studio y servidores compatibles. "
            "El micrófono usa Whisper de Groq o de OpenAI, así que necesita una de esas dos."
        ))
        layout.addStretch()

        inner_tabs.addTab(provider_page, "Proveedores y conexión")
        inner_tabs.addTab(IntelligenceCenter(page), "Centro de modelos")
        page_layout = page.layout()
        page_layout.addWidget(inner_tabs)

        self.provider_box.currentIndexChanged.connect(self._provider_changed)
        self._load_models(self._current_provider)
        if self._current_provider == "local":
            self.model_status.setText("IA local: pulsa ↻ para detectar servidores y modelos instalados.")
        return page

    def _toggle_keys(self, visible):
        mode = QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        for edit in self.key_inputs.values():
            edit.setEchoMode(mode)

    def _load_models(self, provider, names=None):
        info = providers.PROVIDERS[provider]
        names = names or info["hints"]
        wanted = self._models.get(provider) or info["default_model"]
        self.model_box.blockSignals(True)
        self.model_box.clear()
        self.model_box.addItems(names)
        self.model_box.setCurrentText(wanted)
        self.model_box.blockSignals(False)

    def _provider_changed(self):
        # Guarda el modelo del proveedor anterior y carga el del nuevo
        self._models[self._current_provider] = self.model_box.currentText().strip()
        self._current_provider = self.provider_box.currentData()
        self._load_models(self._current_provider)
        if self._current_provider == "local":
            if not self._local_consent_granted and not self._local_prompt_shown:
                self._local_prompt_shown = True
                answer = QMessageBox.question(
                    self, "Activar IA local",
                    "AVI puede detectar y utilizar modelos de IA instalados en esta PC.\n\n"
                    "¿Deseas permitir que AVI inicie Ollama automáticamente en segundo plano "
                    "cuando no haya un servidor local activo? No se abrirá CMD ni se descargarán modelos.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                self._local_consent_granted = answer == QMessageBox.StandardButton.Yes
                if not self._local_consent_granted:
                    self.model_status.setText("No se activó la IA local. Puedes elegir otro proveedor.")
                    return
                ok, message = providers.start_ollama_background()
                self.model_status.setText(message)
                if not ok:
                    self.model_status.setText(message + " También puedes iniciar LM Studio/llama.cpp y pulsar ↻.")
            else:
                self.model_status.setText("IA local: pulsa ↻ para detectar servidores y modelos instalados.")
        else:
            self.model_status.setText("Pulsa ↻ para ver los modelos disponibles.")

    def refresh_models(self):
        provider = self.provider_box.currentData()
        key = self.key_inputs[provider].text() if provider in self.key_inputs else ""
        host = self.host_input.text().strip() or None
        if host and "://" not in host:
            host = "http://" + host
        if provider == "local":
            host = None  # detectar cualquier servidor local conocido, no solo Ollama

        self._models[provider] = self.model_box.currentText().strip()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            names = providers.list_models(provider, key=key, host=host)
        except providers.ProviderError as error:
            self.model_status.setText(f"No pude buscar los modelos: {error}")
            return
        finally:
            QApplication.restoreOverrideCursor()

        if not names:
            self.model_status.setText("No encontré modelos en ese proveedor.")
            return
        self._load_models(provider, names)
        self.model_status.setText(f"{len(names)} modelos disponibles.")

    # ---------- Pestaña: Personalizar ----------
    def _personal_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(6)

        layout.addWidget(QLabel("¿Cómo te llamas?"))
        self.name_input = QLineEdit(config.get_user_name())
        self.name_input.setPlaceholderText("AVI te llamará así")
        layout.addWidget(self.name_input)

        layout.addWidget(QLabel("¿Cómo quieres que sea AVI?"))
        self.extra_input = QPlainTextEdit(config.get_extra_prompt())
        self.extra_input.setPlaceholderText(
            "Ej: háblame como un amigo cercano, con humor, y sé muy breve."
        )
        self.extra_input.setFixedHeight(100)
        layout.addWidget(self.extra_input)

        layout.addWidget(QLabel("Color de la onda"))
        self.theme_box = QComboBox()
        for code, name in THEME_LABELS:
            self.theme_box.addItem(name, code)
        self.theme_box.setCurrentIndex(max(0, self.theme_box.findData(config.get_theme())))
        layout.addWidget(self.theme_box)

        layout.addWidget(_note(
            "Lo que escribas en 'cómo quieres que sea AVI' se le envía al proveedor "
            "junto con cada mensaje."
        ))
        layout.addStretch()
        return page

    # ---------- Pestaña: Visión ----------
    def _vision_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(6)

        self.vision_on = QCheckBox("Permitir que AVI mire mi pantalla cuando haga falta")
        self.vision_on.setChecked(config.vision_enabled())
        layout.addWidget(self.vision_on)

        layout.addWidget(_note(
            "Cuando le preguntes por algo que estás viendo ('¿qué es esto?', 'ayúdame con "
            "este error'), AVI toma una captura de tu pantalla por su cuenta y se la manda "
            "al proveedor para analizarla. No se guarda en tu PC. Solo mira cuando tú "
            "le preguntas algo; no vigila todo el tiempo."
        ))

        layout.addWidget(QLabel("¿Quién mira la imagen?"))
        self.vision_provider_box = QComboBox()
        self.vision_provider_box.addItem("Automático (el proveedor activo)", "")
        for provider in providers.ORDER:
            self.vision_provider_box.addItem(providers.label(provider), provider)
        self.vision_provider_box.setCurrentIndex(
            max(0, self.vision_provider_box.findData(config.get_vision_provider()))
        )
        layout.addWidget(self.vision_provider_box)

        layout.addWidget(QLabel("Modelo que ve imágenes"))
        self.vision_model_input = QLineEdit(config.get_vision_model())
        self.vision_model_input.setPlaceholderText("vacío = el recomendado")
        layout.addWidget(self.vision_model_input)

        layout.addWidget(_note(
            "ChatGPT, Gemini y Claude ya ven imágenes con su modelo normal. En Groq se usa "
            "un modelo aparte y con Ollama necesitas uno que vea (por ejemplo llama3.2-vision)."
        ))
        layout.addStretch()

        self.vision_provider_box.currentIndexChanged.connect(self._vision_provider_changed)
        self._vision_provider_changed()
        return page

    def _vision_provider_changed(self):
        # El modelo solo se puede elegir si escoges un proveedor concreto
        self.vision_model_input.setEnabled(bool(self.vision_provider_box.currentData()))

    # ---------- Pestaña: Voz y micrófono ----------
    def _voice_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(6)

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

        layout.addWidget(QLabel("Salida de audio (dónde habla AVI)"))
        output_row = QHBoxLayout()
        self.audio_output_box = QComboBox()
        self._fill_audio_outputs()
        output_row.addWidget(self.audio_output_box, 1)
        output_refresh = QPushButton("↻")
        output_refresh.setFixedWidth(40)
        output_refresh.setToolTip("Volver a detectar audífonos y parlantes")
        output_refresh.clicked.connect(self._fill_audio_outputs)
        output_row.addWidget(output_refresh)
        layout.addLayout(output_row)
        layout.addWidget(_note("Si AVI no se escucha, selecciona tus audífonos, parlantes o monitor. Si desconectas el dispositivo, AVI vuelve a la salida predeterminada."))

        layout.addWidget(QLabel("Micrófono"))
        self.mic_box = QComboBox()
        self.mic_box.addItem("Predeterminado de Windows", "")
        for mic_id, name in list_microphones():
            self.mic_box.addItem(name, mic_id)
        index = self.mic_box.findData(config.get_mic())
        self.mic_box.setCurrentIndex(index if index >= 0 else 0)
        layout.addWidget(self.mic_box)

        layout.addStretch()
        return page

    def _fill_audio_outputs(self):
        wanted = self.audio_output_box.currentData()
        if wanted is None:
            wanted = config.get_audio_output()
        self.audio_output_box.blockSignals(True)
        self.audio_output_box.clear()
        self.audio_output_box.addItem("Predeterminada de Windows", "")
        for device in QMediaDevices.audioOutputs():
            self.audio_output_box.addItem(device.description(), bytes(device.id()).hex())
        index = self.audio_output_box.findData(wanted)
        self.audio_output_box.setCurrentIndex(index if index >= 0 else 0)
        self.audio_output_box.blockSignals(False)

    # ---------- Guardar ----------
    def save(self):
        self._models[self._current_provider] = self.model_box.currentText().strip()

        host = self.host_input.text().strip()
        config.update(
            provider=self.provider_box.currentData(),
            keys={p: edit.text().strip() for p, edit in self.key_inputs.items()},
            models={p: m for p, m in self._models.items() if m},
            ollama_host=host if host != config.DEFAULT_OLLAMA_HOST else "",
            local_consent=self._local_consent_granted,
            user_name=self.name_input.text().strip(),
            extra_prompt=self.extra_input.toPlainText().strip(),
            theme=self.theme_box.currentData(),
            vision_enabled=self.vision_on.isChecked(),
            vision_provider=self.vision_provider_box.currentData() or "",
            vision_model=self.vision_model_input.text().strip(),
            voice=self.voice_box.currentData(),
            voice_enabled=self.voice_on.isChecked(),
            audio_output=self.audio_output_box.currentData() or "",
            mic=self.mic_box.currentData() or "",
        )
        self.accept()
