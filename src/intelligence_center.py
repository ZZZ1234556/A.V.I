"""Centro de modelos integrado en Configuración de A.V.I.

El catálogo se consulta en línea y no depende de una lista fija. Los datos del
catálogo proceden de un servicio comunitario que indexa la biblioteca pública
 de Ollama; la descarga siempre se realiza con el CLI oficial de Ollama.
"""
import os
import platform
import shutil
import subprocess
import urllib.parse

import httpx
from PySide6.QtCore import Qt, QProcess, QThread, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QPlainTextEdit, QMessageBox, QTabWidget, QGroupBox,
    QFormLayout, QProgressBar, QLineEdit, QComboBox, QSplitter
)

import providers

OLLAMA_LIBRARY = "https://ollama.com/library"
CATALOG_API = "https://ollama.kinduff.com/api/models"


def _human_size(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "Tamaño no indicado"
    if value <= 0:
        return "Tamaño no indicado"
    units = ["B", "KB", "MB", "GB", "TB"]
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1024


def hardware_report():
    """Lee RAM, CPU y GPU; los requisitos de modelos se tratan como estimaciones."""
    ram_gb = 0.0
    try:
        import psutil
        ram_gb = psutil.virtual_memory().total / (1024 ** 3)
    except Exception:
        try:
            if os.name == "nt":
                out = subprocess.check_output(
                    ["wmic", "computersystem", "get", "TotalPhysicalMemory", "/value"],
                    stderr=subprocess.DEVNULL, text=True, timeout=5
                )
                value = next((x.split("=", 1)[1] for x in out.splitlines()
                              if x.startswith("TotalPhysicalMemory=")), "")
                ram_gb = int(value) / (1024 ** 3) if value else 0
        except Exception:
            pass
    cpu = platform.processor() or platform.machine() or "No identificado"
    cores = os.cpu_count() or 0
    gpu = "No identificada automáticamente"
    if os.name == "nt":
        try:
            out = subprocess.check_output(
                ["wmic", "path", "win32_VideoController", "get", "name"],
                stderr=subprocess.DEVNULL, text=True, timeout=6
            )
            names = [x.strip() for x in out.splitlines()[1:] if x.strip()]
            if names:
                gpu = ", ".join(names)
        except Exception:
            pass
    return {"ram": ram_gb, "cpu": cpu, "cores": cores, "gpu": gpu}


class CatalogWorker(QThread):
    completed = Signal(str, object, str)

    def __init__(self, action, value="", parent=None):
        super().__init__(parent)
        self.action = action
        self.value = value

    def run(self):
        try:
            if self.action == "list":
                params = {}
                if self.value.strip():
                    params["q"] = self.value.strip()
                response = httpx.get(CATALOG_API, params=params, timeout=25,
                                     headers={"User-Agent": "AVI-Desktop/1.0"})
                response.raise_for_status()
                data = response.json()
                models = data.get("models", []) if isinstance(data, dict) else []
                self.completed.emit(self.action, models, "")
            elif self.action == "detail":
                safe_name = urllib.parse.quote(self.value, safe="/")
                response = httpx.get(f"{CATALOG_API}/{safe_name}", timeout=20,
                                     headers={"User-Agent": "AVI-Desktop/1.0"})
                response.raise_for_status()
                self.completed.emit(self.action, response.json(), "")
        except Exception as exc:
            self.completed.emit(self.action, None, str(exc))


class IntelligenceCenter(QWidget):
    """Panel QWidget: se incrusta en la ventana principal de Configuración."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("intelligenceCenter")
        self._models = []
        self._selected_model = None
        self._worker = None
        self._pending_detail = ""
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.readyReadStandardError.connect(self._read_output)
        self.process.finished.connect(self._download_finished)
        self._build_ui()
        self.scan_hardware()
        self.refresh_installed()
        self.load_catalog()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 10, 4, 4)
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title = QLabel("BIBLIOTECA DE MODELOS OLLAMA")
        title.setStyleSheet("font-size:19px;font-weight:700;color:#67D9FF;")
        subtitle = QLabel("Explora modelos, revisa tu PC y descarga desde aquí sin salir de Configuración.")
        subtitle.setStyleSheet("color:#91B8CC;")
        subtitle.setWordWrap(True)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col, 1)
        self.catalog_status = QLabel("Conectando con la biblioteca…")
        self.catalog_status.setStyleSheet("color:#91B8CC;")
        header.addWidget(self.catalog_status)
        root.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._hardware_tab(), "Mi PC")
        self.tabs.addTab(self._catalog_tab(), "Todos los modelos")
        self.tabs.addTab(self._downloads_tab(), "Descargas")
        root.addWidget(self.tabs, 1)

    def _hardware_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        box = QGroupBox("Diagnóstico del equipo")
        form = QFormLayout(box)
        self.ram_label = QLabel("Analizando…")
        self.cpu_label = QLabel("—")
        self.core_label = QLabel("—")
        self.gpu_label = QLabel("—")
        form.addRow("Memoria RAM:", self.ram_label)
        form.addRow("Procesador:", self.cpu_label)
        form.addRow("Núcleos/hilos lógicos:", self.core_label)
        form.addRow("Gráficos:", self.gpu_label)
        layout.addWidget(box)
        self.recommendation = QLabel("Analizando compatibilidad…")
        self.recommendation.setWordWrap(True)
        self.recommendation.setStyleSheet("font-size:14px;padding:14px;background:#13283A;border-radius:8px;")
        layout.addWidget(self.recommendation)
        row = QHBoxLayout()
        scan = QPushButton("Volver a analizar")
        scan.clicked.connect(self.scan_hardware)
        installed = QPushButton("Actualizar modelos instalados")
        installed.clicked.connect(self.refresh_installed)
        row.addWidget(scan)
        row.addWidget(installed)
        row.addStretch()
        layout.addLayout(row)
        self.installed_label = QLabel("Buscando Ollama…")
        self.installed_label.setWordWrap(True)
        layout.addWidget(self.installed_label)
        layout.addStretch()
        return page

    def _catalog_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        controls = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Buscar en toda la biblioteca: llama, qwen, gemma, deepseek…")
        self.search_input.returnPressed.connect(self.load_catalog)
        controls.addWidget(self.search_input, 1)
        self.search_button = QPushButton("Buscar")
        self.search_button.clicked.connect(self.load_catalog)
        controls.addWidget(self.search_button)
        self.reload_button = QPushButton("↻ Actualizar")
        self.reload_button.clicked.connect(self.load_catalog)
        controls.addWidget(self.reload_button)
        layout.addLayout(controls)

        self.capability_filter = QComboBox()
        self.capability_filter.addItem("Todas las capacidades", "")
        for label, value in [("Herramientas", "tools"), ("Visión", "vision"),
                             ("Razonamiento", "thinking"), ("Embeddings", "embedding")]:
            self.capability_filter.addItem(label, value)
        self.capability_filter.currentIndexChanged.connect(self._apply_filters)
        layout.addWidget(self.capability_filter)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.model_list = QListWidget()
        self.model_list.setMinimumWidth(260)
        self.model_list.currentItemChanged.connect(self._show_model)
        splitter.addWidget(self.model_list)

        detail_panel = QWidget()
        right = QVBoxLayout(detail_panel)
        self.model_title = QLabel("Selecciona un modelo")
        self.model_title.setStyleSheet("font-size:20px;font-weight:700;color:#67D9FF;")
        self.model_title.setWordWrap(True)
        right.addWidget(self.model_title)
        self.model_info = QLabel("Aquí aparecerán la descripción, capacidades, tamaños y variantes disponibles.")
        self.model_info.setWordWrap(True)
        self.model_info.setAlignment(Qt.AlignmentFlag.AlignTop)
        right.addWidget(self.model_info, 1)
        right.addWidget(QLabel("Versión / tamaño para descargar"))
        self.tag_box = QComboBox()
        self.tag_box.setEnabled(False)
        right.addWidget(self.tag_box)
        self.download_button = QPushButton("Descargar modelo seleccionado")
        self.download_button.clicked.connect(self.download_selected)
        self.download_button.setEnabled(False)
        right.addWidget(self.download_button)
        self.open_library_button = QPushButton("Abrir ficha oficial en Ollama")
        self.open_library_button.clicked.connect(self.open_model_page)
        self.open_library_button.setEnabled(False)
        right.addWidget(self.open_library_button)
        splitter.addWidget(detail_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)
        self.results_label = QLabel("La biblioteca se cargará automáticamente.")
        self.results_label.setStyleSheet("color:#91B8CC;")
        layout.addWidget(self.results_label)
        return page

    def _downloads_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("Terminal integrada — salida real del comando ollama pull"))
        self.download_status = QLabel("No hay descargas en curso.")
        layout.addWidget(self.download_status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setPlaceholderText("Aquí aparecerá el progreso de las descargas.")
        layout.addWidget(self.terminal, 1)
        row = QHBoxLayout()
        self.stop_button = QPushButton("Detener descarga")
        self.stop_button.clicked.connect(self.stop_download)
        self.stop_button.setEnabled(False)
        clear = QPushButton("Limpiar terminal")
        clear.clicked.connect(self.terminal.clear)
        row.addWidget(self.stop_button)
        row.addWidget(clear)
        row.addStretch()
        layout.addLayout(row)
        return page

    def load_catalog(self):
        if self._worker and self._worker.isRunning():
            return
        query = self.search_input.text().strip()
        self.catalog_status.setText("Buscando modelos…")
        self.search_button.setEnabled(False)
        self.reload_button.setEnabled(False)
        self._worker = CatalogWorker("list", query, self)
        self._worker.completed.connect(self._catalog_result)
        self._worker.start()

    def _catalog_result(self, action, data, error):
        self.search_button.setEnabled(True)
        self.reload_button.setEnabled(True)
        if error:
            self.catalog_status.setText("No se pudo conectar con el catálogo")
            self.results_label.setText(
                "No pude cargar la biblioteca en línea. Revisa tu conexión e inténtalo otra vez. "
                "También puedes abrir la biblioteca oficial de Ollama."
            )
            self.model_list.clear()
            return
        if action == "list":
            self._models = data or []
            self._apply_filters()
            self.catalog_status.setText(f"{len(self._models)} modelos indexados")
            self.results_label.setText(
                "Catálogo actualizado desde un índice comunitario de la biblioteca pública de Ollama. "
                "La lista puede tardar en reflejar publicaciones muy recientes."
            )
        elif action == "detail":
            self._fill_model_detail(data)

    def _apply_filters(self):
        if not hasattr(self, "model_list"):
            return
        capability = self.capability_filter.currentData()
        query = self.search_input.text().strip().lower()
        self.model_list.clear()
        matches = []
        for model in self._models:
            name = str(model.get("name", ""))
            description = str(model.get("description", ""))
            caps = model.get("capabilities") or []
            if capability and capability not in caps:
                continue
            if query and query not in name.lower() and query not in description.lower():
                continue
            matches.append(model)
            pulls = model.get("pulls_label") or ""
            text = name + (f"   ·   {pulls} descargas" if pulls else "")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, model)
            self.model_list.addItem(item)
        self.results_label.setText(f"{len(matches)} modelos encontrados en el catálogo cargado.")
        if matches:
            self.model_list.setCurrentRow(0)

    def _show_model(self, current, previous=None):
        if not current:
            return
        model = current.data(Qt.ItemDataRole.UserRole)
        self._selected_model = model
        self.model_title.setText(model.get("name", "Modelo"))
        caps = ", ".join(model.get("capabilities") or []) or "No especificadas"
        sizes = ", ".join(model.get("sizes") or []) or "Consultar variantes"
        size_bytes = model.get("size_bytes") or {}
        latest_size = size_bytes.get("latest") or next(iter(size_bytes.values()), 0)
        self.model_info.setText(
            f"{model.get('description') or 'Sin descripción disponible.'}\n\n"
            f"Capacidades: {caps}\nVariantes: {sizes}\n"
            f"Tamaño aproximado de latest: {_human_size(latest_size)}\n"
            f"Descargas: {model.get('pulls_label') or 'No indicado'}\n"
            f"Última actualización: {model.get('updated_label') or 'No indicada'}\n\n"
            "Consultando etiquetas y tamaños disponibles…"
        )
        self.tag_box.clear()
        self.tag_box.addItem("Cargando variantes…", "")
        self.tag_box.setEnabled(False)
        self.download_button.setEnabled(False)
        self.open_library_button.setEnabled(True)
        self._load_model_detail(model.get("name", ""))

    def _load_model_detail(self, name):
        if not name:
            return
        if self._worker and self._worker.isRunning():
            self._pending_detail = name
            QTimer.singleShot(120, self._start_pending_detail)
            return
        self._worker = CatalogWorker("detail", name, self)
        self._worker.completed.connect(self._catalog_result)
        self._worker.start()

    def _start_pending_detail(self):
        if not self._pending_detail:
            return
        if self._worker and self._worker.isRunning():
            QTimer.singleShot(120, self._start_pending_detail)
            return
        name = self._pending_detail
        self._pending_detail = ""
        if self._selected_model and self._selected_model.get("name") == name:
            self._load_model_detail(name)

    def _fill_model_detail(self, detail):
        if not isinstance(detail, dict) or not self._selected_model:
            return
        if detail.get("name") != self._selected_model.get("name"):
            return
        tags = detail.get("tag_details") or []
        self.tag_box.clear()
        if tags:
            for tag in tags:
                tag_name = tag.get("tag", "latest")
                size = _human_size(tag.get("size_bytes") or tag.get("size_bytes_max"))
                context = tag.get("context")
                label = f"{tag_name}  ·  {size}" + (f"  ·  contexto {context}" if context else "")
                self.tag_box.addItem(label, tag_name)
        else:
            self.tag_box.addItem("latest (predeterminada)", "latest")
        self.tag_box.setEnabled(True)
        self.download_button.setEnabled(True)
        base = self.model_info.text().replace("\n\nConsultando etiquetas y tamaños disponibles…", "")
        self.model_info.setText(base + f"\n\nVariantes disponibles: {len(tags) if tags else 'predeterminada'}")

    def open_model_page(self):
        if self._selected_model:
            import webbrowser
            webbrowser.open(self._selected_model.get("url") or f"{OLLAMA_LIBRARY}/{self._selected_model.get('name', '')}")

    def scan_hardware(self):
        info = hardware_report()
        ram = info["ram"]
        self.ram_label.setText(f"{ram:.1f} GB" if ram else "No disponible")
        self.cpu_label.setText(info["cpu"])
        self.core_label.setText(str(info["cores"]))
        self.gpu_label.setText(info["gpu"])
        if ram <= 0:
            recommendation = "No pude leer la RAM. Revisa los requisitos del modelo antes de descargarlo."
        elif ram <= 8:
            recommendation = (f"Tu PC tiene {ram:.1f} GB de RAM. Empieza por modelos pequeños (0.5B–3B) "
                              "y revisa el tamaño de cada variante. Deja memoria libre para Windows y A.V.I.")
        elif ram <= 16:
            recommendation = (f"Tu PC tiene {ram:.1f} GB de RAM. Puedes probar modelos pequeños y medianos "
                              "(3B–8B), dependiendo de la cuantización y del contexto que uses.")
        else:
            recommendation = (f"Tu PC tiene {ram:.1f} GB de RAM. Hay más margen para modelos medianos y grandes, "
                              "pero también debes considerar GPU/VRAM y la cuantización.")
        self.recommendation.setText(recommendation + "\n\nSon orientaciones, no una garantía de velocidad ni compatibilidad.")

    def refresh_installed(self):
        try:
            servers = providers.discover_local_servers()
            if servers:
                lines = []
                for server in servers:
                    lines.append(f"{server['type']} ({server['host']}): " + ", ".join(server["models"]))
                self.installed_label.setText("Servidores y modelos detectados:\n" + "\n".join(lines))
            else:
                self.installed_label.setText("No detecté servidores/modelos locales activos.")
        except Exception as exc:
            self.installed_label.setText(f"No se pudo consultar el servidor local: {exc}")

    def download_selected(self):
        if not self._selected_model:
            return
        model_name = self._selected_model.get("name", "")
        tag = self.tag_box.currentData() or "latest"
        pull_name = model_name if tag == "latest" else f"{model_name}:{tag}"
        answer = QMessageBox.question(
            self, "Confirmar descarga",
            f"¿Quieres descargar {pull_name} en este PC?\n\n"
            "La descarga puede ocupar varios GB y depende de tu conexión.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        executable = shutil.which("ollama")
        if not executable:
            candidates = [
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
                os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Ollama", "ollama.exe")
            ]
            executable = next((path for path in candidates if path and os.path.isfile(path)), None)
        if not executable:
            QMessageBox.warning(self, "Ollama no encontrado", "Instala Ollama desde https://ollama.com/download y vuelve a intentarlo.")
            return
        if self.process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Descarga en curso", "Espera a que termine la descarga actual.")
            return
        ok, message = providers.start_ollama_background()
        if not ok:
            QMessageBox.warning(self, "No se pudo iniciar Ollama", message)
            return
        self.tabs.setCurrentIndex(2)
        self.terminal.appendPlainText(f"\n> ollama pull {pull_name}\n")
        self.download_status.setText(f"Descargando {pull_name}…")
        self.progress.show()
        self.stop_button.setEnabled(True)
        self.process.start(executable, ["pull", pull_name])

    def _read_output(self):
        data = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        data += bytes(self.process.readAllStandardError()).decode(errors="replace")
        if data:
            self.terminal.insertPlainText(data)
            self.terminal.ensureCursorVisible()

    def _download_finished(self, code, status):
        self._read_output()
        self.progress.hide()
        self.stop_button.setEnabled(False)
        if code == 0:
            self.download_status.setText("Descarga completada correctamente.")
            self.terminal.appendPlainText("\n[A.V.I.] Descarga completada.\n")
            self.refresh_installed()
        else:
            self.download_status.setText(f"La descarga terminó con código {code}. Revisa la terminal.")
            self.terminal.appendPlainText(f"\n[A.V.I.] Proceso terminado: código {code}\n")

    def stop_download(self):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()
            self.download_status.setText("Descarga detenida por el usuario.")
