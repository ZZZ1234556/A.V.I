"""Configuracion de AVI: se guarda en %APPDATA%\\AVI\\config.json (por usuario)."""
import json
import os
import shutil
import sys
from pathlib import Path

DEFAULT_VOICE = "es-MX-DaliaNeural"
DEFAULT_OLLAMA_HOST = "http://localhost:11434"

# Variables de entorno que sirven de respaldo para cada API key
ENV_KEYS = {
    "groq": "GROQ_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


def app_dir():
    """Carpeta donde vive AVI (el .exe empaquetado o el código fuente)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_path(name):
    """Ruta de un recurso incluido con AVI (icono, etc.), tanto en código fuente como en el .exe."""
    base = Path(getattr(sys, "_MEIPASS", "")) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    return base / name


def is_portable():
    """Modo USB: si junto a AVI existe el archivo 'portable.flag', todo se guarda ahí."""
    return (app_dir() / "portable.flag").exists()


def data_dir():
    if is_portable():
        folder = app_dir() / "AVI_datos"
    else:
        folder = Path(os.getenv("APPDATA") or Path.home()) / "AVI"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def config_path():
    base = Path(os.getenv("APPDATA") or Path.home())
    folder = data_dir()
    path = folder / "config.json"
    # Versiones anteriores guardaban todo en la carpeta "IVI": se copia una sola vez
    old = base / "IVI" / "config.json"
    if not is_portable() and not path.exists() and old.exists():
        try:
            shutil.copy2(old, path)
        except OSError:
            pass
    return path


def load():
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save(data):
    config_path().write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def update(**values):
    data = load()
    # Al guardar las claves/modelos nuevos se descartan los campos de versiones viejas
    if "keys" in values:
        data.pop("groq_api_key", None)
    if "models" in values:
        data.pop("model", None)
    data.update(values)
    save(data)


# ---------- Cerebro (proveedor de IA) ----------

def get_provider():
    return load().get("provider") or "groq"


def get_key(provider):
    data = load()
    key = (data.get("keys") or {}).get(provider)
    if not key and provider == "groq":
        key = data.get("groq_api_key")  # versiones anteriores
    return (key or os.getenv(ENV_KEYS.get(provider, ""), "") or "").strip()


def get_model(provider):
    """Modelo elegido para ese proveedor ('' si no eligió ninguno)."""
    data = load()
    model = (data.get("models") or {}).get(provider)
    if not model and provider == "groq":
        model = data.get("model")  # versiones anteriores
    return (model or "").strip()


def get_local_host():
    # Si el proveedor local es Ollama, comparte el host del motor portátil.
    host = (load().get("local_host") or get_ollama_host()).strip()
    if "://" not in host:
        host = "http://" + host
    return host.rstrip("/")


def get_local_server_type():
    return (load().get("local_server_type") or "ollama").strip().lower()


def _portable_ollama_paths():
    """Rutas del motor y modelos junto a AVI, pensadas para la carpeta USB."""
    base = app_dir()
    return base / "ollama" / "ollama.exe", base / "models"


def has_portable_ollama():
    executable, models = _portable_ollama_paths()
    return executable.is_file() and (models / "blobs").is_dir() and (models / "manifests").is_dir()


def local_consent():
    # La presencia del motor y modelos portátiles junto a AVI equivale a la
    # autorización para usarlos; no se inicia nada hasta elegir IA local.
    return has_portable_ollama() or bool(load().get("local_consent", False))


def get_ollama_executable():
    """Ejecutable configurado o el que acompaña al almacén de modelos seleccionado."""
    data = load()
    saved = (data.get("ollama_executable") or "").strip()
    if saved and os.path.isfile(saved):
        return saved
    models = Path(get_models_dir()) if get_models_dir() else None
    if models:
        # Para D:\\A.V.I\\models, busca D:\\A.V.I\\ollama\\ollama.exe.
        root = models.parent
        candidate = root / "ollama" / "ollama.exe"
        if candidate.is_file():
            return str(candidate)
    executable, _models = _portable_ollama_paths()
    return str(executable) if executable.is_file() else ""


def get_ollama_host():
    selected_models = get_models_dir()
    external_store = False
    if selected_models:
        try:
            external_store = Path(selected_models).resolve().drive.lower() != app_dir().resolve().drive.lower()
        except OSError:
            external_store = False
    external_engine = bool(get_ollama_executable()) and not has_portable_ollama()
    default_host = "http://127.0.0.1:11435" if (has_portable_ollama() or external_store or external_engine) else DEFAULT_OLLAMA_HOST
    host = (load().get("ollama_host") or default_host).strip()
    if "://" not in host:
        host = "http://" + host
    return host.rstrip("/")


# ---------- Personalizar ----------

def get_user_name():
    return (load().get("user_name") or "").strip()


def get_extra_prompt():
    return (load().get("extra_prompt") or "").strip()


def get_theme():
    return load().get("theme") or "clasico"


def get_avatar_style():
    # Por defecto "pill" (más parecido a Cocou). "orb" disponible en Configuración.
    style = load().get("avatar_style") or "pill"
    return "pill" if style == "pill" else "orb"


# ---------- Visión ----------

def vision_enabled():
    return bool(load().get("vision_enabled", True))


def get_vision_provider():
    """'' = automático (el mismo proveedor activo)."""
    return load().get("vision_provider") or ""


def get_vision_model():
    return (load().get("vision_model") or "").strip()


# ---------- Voz y micrófono ----------

def get_voice():
    return load().get("voice") or DEFAULT_VOICE


def voice_enabled():
    return bool(load().get("voice_enabled", True))


def get_mic():
    # "" = micrófono predeterminado de Windows
    return load().get("mic") or ""


def get_audio_output():
    # "" = salida predeterminada de Windows
    return load().get("audio_output") or ""


def island_autohide():
    """La isla se esconde sola cuando no hay actividad."""
    return bool(load().get("island_autohide", True))


# ---------- Dónde se guardan los modelos locales (Ollama) ----------

def get_models_dir():
    """Carpeta elegida; en modo USB usa models junto a AVI."""
    saved = (load().get("ollama_models_dir") or "").strip()
    if saved and os.path.isdir(saved):
        return saved
    if has_portable_ollama():
        return str(_portable_ollama_paths()[1])
    return saved
