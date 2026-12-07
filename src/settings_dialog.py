from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget, QMessageBox, QInputDialog,
    QScrollArea, QFrame, QFileDialog,
)
from PySide6.QtCore import Qt, QThread, Signal, QDir
from pathlib import Path
from PySide6.QtMultimedia import QMediaDevices

import config
import providers
import os
import subprocess
import time
import httpx
import socket
import json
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

AVATAR_STYLES = [
    ("pill", "Píldora estilo Cocou (compacta)"),
    ("orb", "Orbe flotante"),
]

DIALOG_STYLE = """
    QDialog {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0A1020, stop:0.6 #121033, stop:1 #0B1B2E);
        color: #EAF4FF;
        font-family: "Segoe UI";
        font-size: 13px;
    }
    QLabel, QCheckBox { background: transparent; color: #EAF4FF; }
    QLabel#banner {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:0.55 #3B82F6, stop:1 #06B6D4);
        border-radius: 14px;
        padding: 8px 16px;
        color: white;
        font-size: 15px;
        font-weight: 700;
    }
    QTabWidget > QWidget { background: rgba(255, 255, 255, 6); }
    QTabWidget::pane {
        border: 1px solid #3A3380;
        border-radius: 12px;
        top: -1px;
        background: rgba(10, 16, 34, 200);
    }
    QTabBar::tab {
        background: rgba(255, 255, 255, 10);
        color: #B9C7F2;
        padding: 8px 18px;
        border: 1px solid #2E2A66;
        border-bottom: none;
        border-top-left-radius: 10px;
        border-top-right-radius: 10px;
        margin-right: 3px;
    }
    QTabBar::tab:hover { background: rgba(139, 92, 246, 60); color: white; }
    QTabBar::tab:selected {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8B5CF6, stop:1 #22D3EE);
        color: white;
        font-weight: 600;
        border-color: #8B5CF6;
    }
    QGroupBox {
        border: 1px solid #3A3380;
        border-radius: 10px;
        margin-top: 14px;
        padding: 10px;
        color: #C4B5FD;
        font-weight: 600;
    }
    QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
    QLineEdit, QComboBox, QPlainTextEdit, QListWidget {
        background: rgba(255, 255, 255, 12);
        border: 1px solid #3F3C85;
        border-radius: 9px;
        padding: 6px 8px;
        color: white;
        selection-background-color: #8B5CF6;
    }
    QLineEdit, QComboBox { min-height: 22px; }
    QPushButton { min-height: 20px; }
    QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border: 1px solid #22D3EE; }
    QLineEdit:disabled, QComboBox:disabled { color: #7280A0; background: rgba(255, 255, 255, 6); }
    QComboBox::drop-down { border: none; width: 24px; }
    QComboBox QAbstractItemView {
        background: #15163A;
        color: white;
        border: 1px solid #3F3C85;
        selection-background-color: #7C3AED;
    }
    QListWidget::item { padding: 6px; border-radius: 6px; }
    QListWidget::item:hover { background: rgba(139, 92, 246, 50); }
    QListWidget::item:selected { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #2563EB); color: white; }
    QCheckBox::indicator {
        width: 18px;
        height: 18px;
        border: 1px solid #5B54B8;
        border-radius: 5px;
        background: rgba(255, 255, 255, 12);
    }
    QCheckBox::indicator:checked {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #8B5CF6, stop:1 #22D3EE);
        border-color: #22D3EE;
    }
    QPushButton {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6D28D9, stop:1 #2563EB);
        border: none;
        border-radius: 9px;
        padding: 8px 16px;
        color: white;
        font-weight: 600;
    }
    QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8B5CF6, stop:1 #3B82F6); }
    QPushButton:pressed { background: #4C1D95; }
    QPushButton:disabled { background: rgba(255, 255, 255, 14); color: #7280A0; }
    QPushButton#saveButton {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10B981, stop:1 #06B6D4);
        padding: 8px 26px;
    }
    QPushButton#saveButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #34D399, stop:1 #22D3EE); }
    QPushButton#cancelButton { background: rgba(255, 255, 255, 18); color: #D6E2FF; }
    QPushButton#cancelButton:hover { background: rgba(244, 114, 182, 80); color: white; }
    QProgressBar {
        background: rgba(255, 255, 255, 14);
        border: none;
        border-radius: 6px;
        height: 10px;
        text-align: center;
    }
    QProgressBar::chunk {
        border-radius: 6px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8B5CF6, stop:1 #22D3EE);
    }
    QScrollBar:vertical { background: transparent; width: 10px; }
    QScrollBar::handle:vertical { background: #4B46A8; border-radius: 5px; min-height: 30px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""

NOTE_STYLE = "color:#8FA8D8; font-size:10px;"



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
        # Ventana compacta: se adapta a la pantalla para que Guardar/Cancelar siempre se vean
        self.setMinimumSize(600, 420)
        self._fit_to_screen()
        self.setModal(True)

        # Modelo elegido por proveedor (se va guardando aquí mientras cambias de proveedor)
        self._models = {p: config.get_model(p) for p in providers.ORDER}
        self._current_provider = config.get_provider()
        self._local_consent_granted = config.local_consent()
        self._local_prompt_shown = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)
        banner = QLabel("⚙  Configuración de AVI")
        banner.setObjectName("banner")
        root.addWidget(banner)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._scrolled(self._brain_tab()), "Inteligencia")
        self.tabs.addTab(self._scrolled(self._personal_tab()), "Personalizar")
        self.tabs.addTab(self._scrolled(self._vision_tab()), "Visión")
        self.tabs.addTab(self._scrolled(self._voice_tab()), "Voz y micrófono")
        root.addWidget(self.tabs)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.setObjectName("cancelButton")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Guardar")
        save.setObjectName("saveButton")
        save.setDefault(True)
        save.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

    # ---------- Pestaña: Inteligencia (proveedores y API keys) ----------
    def done(self, result):
        """Evita cerrar Configuración a mitad de una descarga (dejaría procesos sueltos)."""
        center = self.findChild(IntelligenceCenter)
        state = center.busy_state() if center is not None else None
        if state == "prepare":
            QMessageBox.information(
                self, "Preparando descarga",
                "AVI está preparando Ollama para descargar el modelo. Espera a que termine para cerrar."
            )
            return
        if state == "download":
            answer = QMessageBox.question(
                self, "Descarga en curso",
                "Hay un modelo descargándose. Si cierras ahora se cancela la descarga.\n\n¿Cerrar de todos modos?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            center.stop_download()
        super().done(result)

    def _fit_to_screen(self):
        """Tamaño pequeño por defecto (700x520) y nunca más grande que la pantalla."""
        screen = (self.parent().screen() if self.parent() is not None else None) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None
        width, height = 700, 520
        if avail:
            width = min(width, int(avail.width() * 0.9))
            height = min(height, int(avail.height() * 0.85))
        self.resize(width, height)

    @staticmethod
    def _scrolled(page):
        """Cada pestaña se desplaza si no cabe, así la ventana puede ser chica."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea { background: transparent; }")
        area.viewport().setAutoFillBackground(False)
        page.setObjectName("scrollPage")
        page.setStyleSheet("#scrollPage { background: transparent; }")
        area.setWidget(page)
        return area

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

        layout.addWidget(QLabel("IA local (USB o disco)"))
        layout.addWidget(_note(
            "Escanea las unidades, elige el almacén y después selecciona en «Modelo» "
            "cuál de los modelos detectados quieres que use AVI."
        ))
        scan_row = QHBoxLayout()
        self.scan_storage_button = QPushButton("🔎 Detectar modelos en USB y discos")
        self.scan_storage_button.clicked.connect(self.scan_model_storage)
        scan_row.addWidget(self.scan_storage_button)
        layout.addLayout(scan_row)
        self.storage_status = _note("Busca almacenes Ollama existentes en AVI, USB y discos locales.")
        layout.addWidget(self.storage_status)

        layout.addWidget(_note(
            "Para descargar modelos nuevos usa la pestaña «Centro de modelos»: ahí eliges el modelo, "
            "el dispositivo (disco o USB) y ves el espacio libre."
        ))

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
        if self._current_provider == "ollama":
            local_store = config.get_models_dir()
            detected = providers._models_in_store(local_store) if local_store else []
            self._load_models("ollama", detected or None)
        else:
            self._load_models(self._current_provider)
        if self._current_provider in ("local", "ollama"):
            self.model_status.setText("IA local: pulsa ↻ para detectar servidores y modelos instalados.")
        return page

    def scan_model_storage(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = providers.scan_model_locations()
        finally:
            QApplication.restoreOverrideCursor()
        if not found:
            self.storage_status.setText("No encontré carpetas Ollama con blobs y manifests.")
            return
        labels = [f"{item['path']}  ({len(item['models'])} modelos)" for item in found]
        choice, accepted = QInputDialog.getItem(
            self, "Almacenes de modelos encontrados",
            "Selecciona dónde están tus modelos:", labels, 0, False
        )
        if not accepted:
            return
        selected = found[labels.index(choice)]
        model_path = Path(selected["path"])
        usb_root = model_path.parent
        usb_engine = usb_root / "ollama" / "ollama.exe"
        update_values = {"ollama_models_dir": selected["path"]}
        if usb_engine.is_file():
            update_values["ollama_executable"] = str(usb_engine)
            # Aísla el servidor USB del Ollama que pueda estar instalado en Windows.
            update_values["ollama_host"] = "http://127.0.0.1:11435"
            self.host_input.setText("http://127.0.0.1:11435")
        config.update(**update_values)
        self.storage_status.setText(
            f"Almacén seleccionado: {selected['path']} · "
            f"{len(selected['models'])} modelos detectados. "
            + (f"Motor USB: {usb_engine}" if usb_engine.is_file() else "No encontré ollama.exe junto al almacén.")
        )
        if selected["models"]:
            # El proveedor Ollama es la opción explícita para usar un modelo
            # almacenado en USB/disco. El combo Modelo muestra todos los hallados.
            current_model = self._models.get("ollama", "")
            preferred = current_model if current_model in selected["models"] else selected["models"][0]
            self._models["ollama"] = preferred
            if self.provider_box.currentData() == "ollama":
                self._load_models("ollama", selected["models"])
                self.model_status.setText(
                    f"{len(selected['models'])} modelos locales detectados. "
                    "Elige el que quieres usar en «Modelo»."
                )
                # Si AVI ya había iniciado Ollama, reinícialo con el almacén recién elegido.
                ok, message = providers.start_ollama_background(restart=True)
                self.storage_status.setText(self.storage_status.text() + " · " + message)
            else:
                self.model_status.setText(
                    "Modelos USB/disco: " + ", ".join(selected["models"][:12]) +
                    ". Selecciona «IA local (USB o disco)» para elegir uno."
                )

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
        previous = self._current_provider
        self._models[previous] = self.model_box.currentText().strip()
        self._current_provider = self.provider_box.currentData()
        local_providers = ("local", "ollama")
        if previous in local_providers and self._current_provider not in local_providers:
            if providers.stop_ollama():
                self.model_status.setText("Servidor Ollama iniciado por AVI detenido al cambiar a IA en la nube.")
        if self._current_provider == "ollama":
            local_store = config.get_models_dir()
            detected = providers._models_in_store(local_store) if local_store else []
            self._load_models("ollama", detected or None)
        else:
            self._load_models(self._current_provider)
        if self._current_provider in ("local", "ollama"):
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
                ok, message = providers.start_ollama_background()
                self.model_status.setText(message)
                if not ok:
                    self.model_status.setText(
                        message + " También puedes iniciar LM Studio/llama.cpp y pulsar ↻."
                    )
        else:
            self.model_status.setText("Pulsa ↻ para ver los modelos disponibles.")

    def refresh_models(self):
        provider = self.provider_box.currentData()
        key = self.key_inputs[provider].text() if provider in self.key_inputs else ""
        host = self.host_input.text().strip() or None
        if host and "://" not in host:
            host = "http://" + host
        if provider in ("local", "ollama"):
            host = None  # detectar servidores locales conocidos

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

        layout.addWidget(QLabel("Estilo del avatar"))
        self.avatar_style_box = QComboBox()
        for code, name in AVATAR_STYLES:
            self.avatar_style_box.addItem(name, code)
        self.avatar_style_box.setCurrentIndex(
            max(0, self.avatar_style_box.findData(config.get_avatar_style()))
        )
        layout.addWidget(self.avatar_style_box)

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
        try:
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
                avatar_style=self.avatar_style_box.currentData(),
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
        except Exception as error:
            QMessageBox.warning(self, "AVI", f"No se pudo guardar la configuración:\n{error}")

