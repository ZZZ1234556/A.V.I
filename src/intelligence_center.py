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
import re
import socket
import time
import json
from pathlib import Path

import httpx
from PySide6.QtCore import Qt, QProcess, QProcessEnvironment, QStorageInfo, QThread, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QPlainTextEdit, QMessageBox, QTabWidget, QGroupBox,
    QFormLayout, QProgressBar, QLineEdit, QComboBox, QSplitter, QFileDialog,
    QScrollArea, QFrame
)

import config
import ollama_runtime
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


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
_HW_CACHE = None


def _run_quiet(cmd, timeout=6):
    """Ejecuta un comando de Windows sin que parpadee una ventana negra."""
    return subprocess.check_output(
        cmd, stderr=subprocess.DEVNULL, text=True, timeout=timeout, creationflags=_NO_WINDOW
    )


def _powershell(script):
    return _run_quiet(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=8)


def hardware_report(force=False):
    """Lee RAM, CPU y GPU; los requisitos de modelos se tratan como estimaciones.

    El resultado se guarda: la segunda vez que abres Configuración es instantáneo.
    """
    global _HW_CACHE
    if _HW_CACHE and not force:
        return _HW_CACHE
    ram_gb = 0.0
    try:
        import psutil
        ram_gb = psutil.virtual_memory().total / (1024 ** 3)
    except Exception:
        if os.name == "nt":
            try:
                out = _powershell("(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory")
                ram_gb = int(out.strip()) / (1024 ** 3)
            except Exception:
                try:
                    out = _run_quiet(["wmic", "computersystem", "get", "TotalPhysicalMemory", "/value"], 5)
                    value = next((x.split("=", 1)[1] for x in out.splitlines()
                                  if x.startswith("TotalPhysicalMemory=")), "")
                    ram_gb = int(value) / (1024 ** 3) if value else 0
                except Exception:
                    pass
    cpu = platform.processor() or platform.machine() or "No identificado"
    cores = os.cpu_count() or 0
    gpu = "No identificada automáticamente"
    if os.name == "nt":
        names = []
        try:
            out = _powershell("(Get-CimInstance Win32_VideoController).Name")
            names = [x.strip() for x in out.splitlines() if x.strip()]
        except Exception:
            try:
                out = _run_quiet(["wmic", "path", "win32_VideoController", "get", "name"], 6)
                names = [x.strip() for x in out.splitlines()[1:] if x.strip()]
            except Exception:
                pass
        if names:
            gpu = ", ".join(names)
    _HW_CACHE = {"ram": ram_gb, "cpu": cpu, "cores": cores, "gpu": gpu}
    return _HW_CACHE


# ---------- Hilos de fondo: nada pesado se hace en la ventana ----------
_ACTIVE_JOBS = set()


class _Job(QThread):
    """Ejecuta una función en segundo plano y avisa con el resultado (o la excepción)."""
    done = Signal(object)

    def __init__(self, fn):
        super().__init__(None)  # sin padre: si cierras Configuración a mitad, no se rompe
        self._fn = fn
        _ACTIVE_JOBS.add(self)
        self.finished.connect(lambda: _ACTIVE_JOBS.discard(self))

    def run(self):
        try:
            self.done.emit(self._fn())
        except Exception as exc:  # noqa: BLE001
            self.done.emit(exc)


# ---------- Dispositivos de almacenamiento (disco del PC, USB, discos externos) ----------
def _drive_kind(root):
    if os.name != "nt":
        return "Disco"
    try:
        import ctypes
        kind = ctypes.windll.kernel32.GetDriveTypeW(root)
    except Exception:
        return "Dispositivo"
    return {2: "USB / extraíble", 3: "Disco del PC", 4: "Unidad de red", 5: "CD/DVD"}.get(kind, "Dispositivo")


def list_destinations():
    """Unidades donde se pueden guardar modelos, con espacio libre."""
    found = []
    for vol in QStorageInfo.mountedVolumes():
        try:
            if not (vol.isValid() and vol.isReady()) or vol.isReadOnly():
                continue
            root = vol.rootPath()
            if os.name != "nt" and not bytes(vol.device()).startswith(b"/dev/"):
                continue  # fuera de Windows se ignoran los sistemas virtuales
            kind = _drive_kind(root)
            if kind == "CD/DVD":
                continue
            found.append({
                "root": root, "name": vol.name() or "", "kind": kind,
                "free": vol.bytesAvailable(), "total": vol.bytesTotal(),
            })
        except Exception:
            continue
    return found


def models_folder_for(root):
    """Dentro de cada unidad, AVI propone la carpeta A.V.I\\models."""
    return os.path.join(root, "A.V.I", "models")


def _verify_downloaded_model(folder, model):
    """Verifica manifiesto y todos los blobs en el almacén elegido."""
    if not folder or not model:
        return "No se pudo identificar el destino o el modelo descargado."
    model_name, separator, tag = model.rpartition(":")
    if not separator:
        model_name, tag = model, "latest"
    parts = [p for p in model_name.split("/") if p]
    if len(parts) == 1:
        relative = Path("registry.ollama.ai") / "library" / parts[0]
    elif len(parts) == 2:
        relative = Path("registry.ollama.ai") / parts[0] / parts[1]
    else:
        relative = Path(*parts)  # p. ej. hf.co/usuario/modelo
    manifest = Path(folder) / "manifests" / relative / tag
    if not manifest.is_file():
        return f"No encontré el manifiesto de {model} en {folder}."
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        digests = [data.get("config", {}).get("digest", "")]
        digests.extend(layer.get("digest", "") for layer in data.get("layers", []))
        missing = [digest for digest in digests if digest and not
                   (Path(folder) / "blobs" / digest.replace(":", "-")).is_file()]
    except (OSError, ValueError, AttributeError) as error:
        return f"No pude validar los archivos del modelo: {error}"
    if missing:
        return "Faltan archivos del modelo en el destino: " + ", ".join(missing[:3])
    return ""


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
    status_signal = Signal(str)  # progreso que llega desde hilos de fondo

    """Panel QWidget: se incrusta en la ventana principal de Configuración."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("intelligenceCenter")
        self._models = []
        self._selected_model = None
        self._worker = None
        self._pending_detail = ""
        self.process = QProcess(self)
        self._download_server = None
        self._download_host = ""
        self._download_destination = ""
        self._download_model_name = ""
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.readyReadStandardError.connect(self._read_output)
        self.process.finished.connect(self._download_finished)
        self.status_signal.connect(lambda text: self.download_status.setText(text))
        self._tag_bytes = {}
        self._dest_ready = False
        self._jobs_busy = set()
        self._build_ui()
        # La ventana aparece primero; lo pesado (PC, servidores, catálogo, unidades) va después, en segundo plano
        QTimer.singleShot(0, self._startup)
        self._drive_timer = QTimer(self)
        self._drive_timer.timeout.connect(self._tick_destinations)
        self._drive_timer.start(4000)  # detecta una USB recién conectada

    def _startup(self):
        self.scan_hardware()
        self.refresh_installed()
        self.refresh_destinations()
        self.load_catalog()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 10, 4, 4)
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title = QLabel("BIBLIOTECA DE MODELOS OLLAMA")
        title.setStyleSheet("font-size:15px;font-weight:700;color:#67D9FF;")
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
        self.model_info.setMinimumHeight(110)
        right.addWidget(self.model_info, 1)
        right.addWidget(QLabel("Versión / tamaño para descargar"))
        self.tag_box = QComboBox()
        self.tag_box.setEnabled(False)
        right.addWidget(self.tag_box)
        right.addWidget(QLabel("Guardar el modelo en"))
        dest_row = QHBoxLayout()
        dest_row.addWidget(QLabel("Dispositivo"))
        self.device_box = QComboBox()
        self.device_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.device_box.setMinimumContentsLength(18)
        self.device_box.currentIndexChanged.connect(self._device_changed)
        dest_row.addWidget(self.device_box, 1)
        rescan = QPushButton("↻")
        rescan.setFixedWidth(40)
        rescan.setToolTip("Volver a buscar USB y discos")
        rescan.clicked.connect(self.refresh_destinations)
        dest_row.addWidget(rescan)
        right.addLayout(dest_row)
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("Carpeta"))
        self.dest_path_input = QLineEdit()
        self.dest_path_input.setPlaceholderText(r"Ej. D:\A.V.I\models")
        folder_row.addWidget(self.dest_path_input, 1)
        other = QPushButton("Explorar…")
        other.clicked.connect(self.choose_folder)
        folder_row.addWidget(other)
        right.addLayout(folder_row)
        self.dest_note = QLabel("Si guardas el modelo en una USB, AVI solo podrá usarlo mientras esa USB esté conectada.")
        self.dest_note.setWordWrap(True)
        self.dest_note.setStyleSheet("color:#8FB4C8;font-size:11px;")
        right.addWidget(self.dest_note)
        self.download_button = QPushButton("Descargar modelo seleccionado")
        self.download_button.clicked.connect(self.download_selected)
        self.download_button.setEnabled(False)
        right.addWidget(self.download_button)
        self.open_library_button = QPushButton("Abrir ficha oficial en Ollama")
        self.open_library_button.clicked.connect(self.open_model_page)
        self.open_library_button.setEnabled(False)
        right.addWidget(self.open_library_button)
        scroll = QScrollArea()  # si la ventana es chica, el panel se desplaza en vez de apretarse
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)
        detail_panel.setObjectName("detailPanel")
        detail_panel.setStyleSheet("#detailPanel { background: transparent; }")
        scroll.setWidget(detail_panel)
        splitter.addWidget(scroll)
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
        self._worker = CatalogWorker("list", query)
        _ACTIVE_JOBS.add(self._worker)
        self._worker.finished.connect(lambda w=self._worker: _ACTIVE_JOBS.discard(w))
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
        self._worker = CatalogWorker("detail", name)
        _ACTIVE_JOBS.add(self._worker)
        self._worker.finished.connect(lambda w=self._worker: _ACTIVE_JOBS.discard(w))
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
        self._tag_bytes = {}
        if tags:
            for tag in tags:
                tag_name = tag.get("tag", "latest")
                self._tag_bytes[tag_name] = tag.get("size_bytes") or tag.get("size_bytes_max") or 0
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
        self.ram_label.setText("Analizando…")
        self._run_job("hw", lambda: hardware_report(force=False), self._apply_hardware)

    def _run_job(self, key, fn, callback):
        if key in self._jobs_busy:
            return
        self._jobs_busy.add(key)
        job = _Job(fn)

        def finished(result, key=key, callback=callback):
            try:
                self._jobs_busy.discard(key)
                callback(result)
            except RuntimeError:
                pass  # se cerró Configuración antes de que terminara

        job.done.connect(finished)
        job.start()

    def _apply_hardware(self, info):
        if isinstance(info, Exception):
            self.ram_label.setText("No disponible")
            self.recommendation.setText(f"No pude analizar el equipo: {info}")
            return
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
        self.installed_label.setText("Buscando servidores locales…")
        self._run_job("installed", providers.discover_local_servers, self._apply_installed)

    def _apply_installed(self, servers):
        if isinstance(servers, Exception):
            self.installed_label.setText(f"No se pudo consultar el servidor local: {servers}")
        elif servers:
            lines = [f"{x['type']} ({x['host']}): " + (", ".join(x["models"]) or "sin modelos") for x in servers]
            self.installed_label.setText("Servidores y modelos detectados:\n" + "\n".join(lines))
        else:
            self.installed_label.setText("No detecté servidores/modelos locales activos.")

    # ---------- Dónde guardar el modelo ----------
    def _tick_destinations(self):
        if self.isVisible():  # solo busca mientras miras esta pestaña
            self.refresh_destinations()

    def refresh_destinations(self):
        self._run_job("drives", list_destinations, self._apply_destinations)

    def _apply_destinations(self, drives):
        if isinstance(drives, Exception):
            drives = []
        keep = self.dest_path_input.text().strip() if self._dest_ready else config.get_models_dir()
        self._dest_ready = True
        self.device_box.blockSignals(True)
        self.device_box.clear()
        for d in drives:
            root = d["root"]
            label = f"{root}  {d['name'] + ' · ' if d['name'] else ''}{d['kind']}  · " \
                    f"{_human_size(d['free'])} libres de {_human_size(d['total'])}"
            self.device_box.addItem(label, root)
        if self.device_box.count() == 0:
            self.device_box.addItem("No hay unidades disponibles", "")
        wanted_drive = os.path.splitdrive(keep)[0].lower() if keep else ""
        selected = -1
        for i in range(self.device_box.count()):
            root = str(self.device_box.itemData(i) or "")
            if wanted_drive and os.path.splitdrive(root)[0].lower() == wanted_drive:
                selected = i
                break
        if selected < 0 and self.device_box.count():
            selected = 0
        if selected >= 0:
            self.device_box.setCurrentIndex(selected)
        self.device_box.blockSignals(False)
        if keep:
            self.dest_path_input.setText(keep)
        elif selected >= 0:
            self.dest_path_input.setText(models_folder_for(self.device_box.currentData()))

    def _device_changed(self, index):
        root = str(self.device_box.itemData(index) or "")
        if root:
            current = self.dest_path_input.text().strip()
            if not current or os.path.splitdrive(current)[0].lower() != os.path.splitdrive(root)[0].lower():
                self.dest_path_input.setText(models_folder_for(root))

    def choose_folder(self):
        root = str(self.device_box.currentData() or "")
        current = self.dest_path_input.text().strip()
        start = current if current and os.path.isdir(current) else (root or os.path.expanduser("~"))
        folder = QFileDialog.getExistingDirectory(self, "Explora las carpetas del dispositivo", start,
                                                   QFileDialog.Option.ShowDirsOnly)
        if not folder:
            return
        folder = os.path.normpath(folder)
        self.dest_path_input.setText(folder)
        selected_drive = os.path.splitdrive(folder)[0].lower()
        for index in range(self.device_box.count()):
            drive = str(self.device_box.itemData(index) or "")
            if selected_drive and os.path.splitdrive(drive)[0].lower() == selected_drive:
                self.device_box.blockSignals(True)
                self.device_box.setCurrentIndex(index)
                self.device_box.blockSignals(False)
                break

    def _free_bytes(self, folder):
        try:
            probe = folder or os.path.expanduser("~")
            while probe and not os.path.exists(probe):
                parent = os.path.dirname(probe)
                if parent == probe:
                    break
                probe = parent
            return shutil.disk_usage(probe).free
        except Exception:
            return None

    def download_selected(self):
        if not self._selected_model:
            return
        model_name = self._selected_model.get("name", "")
        tag = self.tag_box.currentData() or "latest"
        pull_name = model_name if tag == "latest" else f"{model_name}:{tag}"
        dest = os.path.expandvars(os.path.expanduser(self.dest_path_input.text().strip().strip('"')))
        if not dest:
            QMessageBox.warning(self, "Destino del modelo", "Selecciona un dispositivo y una carpeta de destino.")
            return
        dest = os.path.abspath(dest)
        drive = os.path.splitdrive(dest)[0]
        if drive and not os.path.exists(drive + os.sep):
            QMessageBox.warning(self, "Unidad no disponible", f"La unidad {drive} no está conectada.")
            return
        need = self._tag_bytes.get(tag, 0)

        free = self._free_bytes(dest)
        if need and free is not None and free < need * 1.1:
            QMessageBox.warning(
                self, "No hay espacio suficiente",
                f"{pull_name} necesita unos {_human_size(need)} y ahí solo hay {_human_size(free)} libres.\n"
                "Elige otro dispositivo o una versión más pequeña del modelo."
            )
            return
        place = dest
        extra = "\n\nAVI iniciará un servidor temporal aislado para guardar el modelo exactamente en esa carpeta, sin cambiar el Ollama de Windows."
        answer = QMessageBox.question(
            self, "Confirmar descarga",
            f"¿Quieres descargar {pull_name}?\n\nSe guardará en: {place}\n"
            "La descarga puede ocupar varios GB y depende de tu conexión." + extra,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.process.state() != QProcess.ProcessState.NotRunning or "prepare" in self._jobs_busy:
            QMessageBox.information(self, "Descarga en curso", "Espera a que termine la descarga actual.")
            return

        self.tabs.setCurrentIndex(2)
        self.download_button.setEnabled(False)
        self.progress.show()
        self.download_status.setText("Preparando Ollama…")
        self.terminal.appendPlainText(f"\n[A.V.I.] Destino: {place}")

        def prepare(install_runtime=False):
            executable = providers.find_ollama()
            # Se comprueba aquí (en segundo plano): en una USB lenta tardaría y congelaría la ventana
            if not ollama_runtime.is_usable(executable):
                if not install_runtime:
                    return "need_runtime"
                executable = ollama_runtime.install_latest(self.status_signal.emit)
            folder = providers.usable_models_dir(dest)
            if not folder:
                return False, "No pude usar esa carpeta. ¿La unidad sigue conectada?"
            config.update(ollama_models_dir=folder)
            # Cada descarga usa un servidor Ollama aislado, con OLLAMA_MODELS
            # y OLLAMA_HOST propios. No depende del servicio de Windows en 11434.
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            host = f"http://127.0.0.1:{port}"
            env = os.environ.copy()
            env["OLLAMA_MODELS"] = folder
            env["OLLAMA_HOST"] = f"127.0.0.1:{port}"
            server = subprocess.Popen(
                [executable, "serve"], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=_NO_WINDOW, close_fds=True, env=env,
            )
            ready_server = False
            for _ in range(60):
                if server.poll() is not None:
                    return False, f"El servidor temporal de Ollama terminó (código {server.returncode})."
                try:
                    response = httpx.get(host + "/api/tags", timeout=1.0)
                    if response.status_code == 200:
                        ready_server = True
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
            if not ready_server:
                try:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"],
                                       creationflags=_NO_WINDOW, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, timeout=8)
                    else:
                        server.terminate()
                except Exception:
                    pass
                return False, "Ollama no respondió en el puerto temporal de descarga."
            return True, "Servidor temporal listo.", server, host, folder, executable

        def ready(result, pull_name=pull_name):
            if result == "need_runtime":
                answer = QMessageBox.question(
                    self, "Faltan componentes de Ollama",
                    "AVI necesita Ollama y sus bibliotecas para descargar y ejecutar modelos locales.\n\n"
                    "¿Quieres descargar e instalar ahora el paquete oficial de Ollama desde GitHub?\n"
                    "Puede ocupar más de 1 GB. Se instalará dentro de AVI y no modificará otras instalaciones de Ollama.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes
                )
                if answer == QMessageBox.StandardButton.Yes:
                    self.download_status.setText("Preparando la instalación de Ollama…")
                    self._run_job("prepare", lambda: prepare(True), ready)
                else:
                    self.download_button.setEnabled(True)
                    self.progress.hide()
                    self.download_status.setText("Instalación cancelada. No se descargó el modelo.")
                return
            if isinstance(result, Exception):
                result = (False, str(result))
            if not result or not result[0]:
                self.download_button.setEnabled(True)
                self.progress.hide()
                self.download_status.setText("No se pudo preparar Ollama.")
                QMessageBox.warning(self, "No se pudo iniciar Ollama", result[1] if result else "Error desconocido")
                return
            _ok, message, server, host, folder, executable = result
            self._download_server = server
            self._download_host = host
            self._download_destination = folder
            self._download_model_name = pull_name
            self.terminal.appendPlainText(f"\n[A.V.I.] {message}\n> ollama pull {pull_name}\n")
            self.download_status.setText(f"Descargando {pull_name} en {folder}…")
            self.stop_button.setEnabled(True)
            process_env = QProcessEnvironment.systemEnvironment()
            process_env.insert("OLLAMA_HOST", host.replace("http://", ""))
            process_env.insert("OLLAMA_MODELS", folder)
            self.process.setProcessEnvironment(process_env)
            self.process.start(executable, ["pull", pull_name])

        self._run_job("prepare", prepare, ready)

    def _read_output(self):
        data = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        data += bytes(self.process.readAllStandardError()).decode(errors="replace")
        data = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", data)
        if data:
            self.terminal.insertPlainText(data)
            self.terminal.ensureCursorVisible()

    def _stop_temporary_server(self):
        server = self._download_server
        self._download_server = None
        self._download_host = ""
        if server is not None and server.poll() is None:
            try:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"],
                                   creationflags=_NO_WINDOW, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=10)
                else:
                    server.terminate()
                server.wait(timeout=5)
            except Exception:
                try:
                    server.kill()
                except Exception:
                    pass

    def _download_finished(self, code, status):
        self._read_output()
        self.progress.hide()
        self.stop_button.setEnabled(False)
        destination = self._download_destination
        self._stop_temporary_server()
        self.download_button.setEnabled(True)
        if code == 0:
            # No confiar solo en el código de salida: validar manifiesto y blobs
            # dentro de la carpeta seleccionada antes de confirmar al usuario.
            requested = self._download_model_name
            verification_error = _verify_downloaded_model(destination, requested)
            if verification_error:
                self.download_status.setText("La descarga no quedó verificada en el destino seleccionado.")
                self.terminal.appendPlainText("\n[A.V.I.] ERROR: " + verification_error + "\n")
                QMessageBox.warning(self, "Descarga no verificada", verification_error)
            else:
                self.download_status.setText("Descarga completada y verificada en el dispositivo seleccionado.")
                self.terminal.appendPlainText(f"\n[A.V.I.] Descarga completada y verificada en: {destination}\n")
                self.refresh_installed()
        else:
            self.download_status.setText(f"La descarga terminó con código {code}. Revisa la terminal.")
            self.terminal.appendPlainText(f"\n[A.V.I.] Proceso terminado: código {code}\n")


    def busy_state(self):
        """'prepare' (instalando/arrancando), 'download' (bajando) o None."""
        if "prepare" in self._jobs_busy:
            return "prepare"
        if self.process.state() != QProcess.ProcessState.NotRunning:
            return "download"
        return None

    def stop_download(self):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()
            self._stop_temporary_server()
            self.download_status.setText("Descarga detenida por el usuario.")
