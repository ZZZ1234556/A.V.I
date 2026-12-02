"""Configuracion de AVI: se guarda en %APPDATA%\\AVI\\config.json (por usuario)."""
import json
import os
import shutil
from pathlib import Path

DEFAULT_MODEL = "openai/gpt-oss-120b"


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


def get_api_key():
    # La clave guardada en la app tiene prioridad; la variable de entorno es un respaldo
    return load().get("groq_api_key") or os.getenv("GROQ_API_KEY") or ""


def get_model():
    return load().get("model") or DEFAULT_MODEL


def update(**values):
    data = load()
    data.update(values)
    save(data)


DEFAULT_VOICE = "es-MX-DaliaNeural"


def get_voice():
    return load().get("voice") or DEFAULT_VOICE


def voice_enabled():
    return bool(load().get("voice_enabled", True))


def get_mic():
    # "" = micrófono predeterminado de Windows
    return load().get("mic") or ""