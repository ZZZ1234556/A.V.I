"""Configuracion de IVI: se guarda en %APPDATA%\\IVI\\config.json (por usuario)."""
import json
import os
from pathlib import Path

DEFAULT_MODEL = "openai/gpt-oss-120b"


def config_path():
    base = Path(os.getenv("APPDATA") or Path.home())
    folder = base / "IVI"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "config.json"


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