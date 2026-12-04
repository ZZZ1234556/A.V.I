"""Configuracion de AVI: se guarda en %APPDATA%\\AVI\\config.json (por usuario)."""
import json
import os
import shutil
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


def config_path():
    base = Path(os.getenv("APPDATA") or Path.home())
    folder = base / "AVI"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "config.json"
    # Versiones anteriores guardaban todo en la carpeta "IVI": se copia una sola vez
    old = base / "IVI" / "config.json"
    if not path.exists() and old.exists():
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
    host = (load().get("local_host") or DEFAULT_OLLAMA_HOST).strip()
    if "://" not in host:
        host = "http://" + host
    return host.rstrip("/")


def get_local_server_type():
    return (load().get("local_server_type") or "ollama").strip().lower()


def local_consent():
    return bool(load().get("local_consent", False))


def get_ollama_host():
    host = (load().get("ollama_host") or DEFAULT_OLLAMA_HOST).strip()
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
