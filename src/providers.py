"""Los "cerebros" de AVI: Groq, ChatGPT (OpenAI), Gemini, Claude y Ollama.

Todo se hace con httpx (que ya viene instalado), sin librerías extra.
Groq, OpenAI, Gemini y Ollama hablan el mismo idioma (formato OpenAI);
Claude tiene el suyo, así que aquí se traducen los mensajes de ida y vuelta.
"""
import json
import os
import shutil
import subprocess
import time
import threading
from pathlib import Path

import httpx

import config

PROVIDERS = {
    "groq": {
        "label": "Groq",
        "kind": "openai",
        "base": "https://api.groq.com/openai/v1",
        "needs_key": True,
        "token_param": "max_completion_tokens",
        "max_tokens": 1000,
        "default_model": "openai/gpt-oss-120b",
        "vision_model": "qwen/qwen3.8-27b",
        "key_url": "https://console.groq.com/keys",
        "hints": ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile"],
        "skip": ("whisper", "guard", "tts", "playai", "orpheus", "safeguard"),
    },
    "openai": {
        "label": "ChatGPT (OpenAI)",
        "kind": "openai",
        "base": "https://api.openai.com/v1",
        "needs_key": True,
        "token_param": "max_completion_tokens",
        "max_tokens": 2500,
        "default_model": "gpt-5.6-terra",
        "vision_model": "",  # "" = el mismo modelo de chat (ya ve imágenes)
        "key_url": "https://platform.openai.com/api-keys",
        "hints": ["gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.6-sol"],
        "skip": ("embedding", "whisper", "tts", "dall-e", "moderation", "transcribe",
                 "realtime", "audio", "image", "search", "davinci", "babbage", "codex"),
    },
    "gemini": {
        "label": "Gemini (Google)",
        "kind": "openai",
        "base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "needs_key": True,
        "token_param": "max_tokens",
        "max_tokens": 2500,
        "default_model": "gemini-flash-latest",
        "vision_model": "",
        "key_url": "https://aistudio.google.com/apikey",
        "hints": ["gemini-flash-latest", "gemini-pro-latest"],
        "skip": ("embedding", "imagen", "veo", "tts", "aqa", "learnlm", "robotics",
                 "audio", "image", "live"),
    },
    "anthropic": {
        "label": "Claude (Anthropic)",
        "kind": "anthropic",
        "base": "https://api.anthropic.com/v1",
        "needs_key": True,
        "max_tokens": 1500,
        "default_model": "claude-haiku-5-5",
        "vision_model": "",
        "key_url": "https://console.anthropic.com/settings/keys",
        "hints": ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
        "skip": (),
    },
    "local": {
        "label": "Servidor local detectado (automático)",
        "kind": "openai",
        "needs_key": False,
        "token_param": "max_tokens",
        "max_tokens": 1200,
        "default_model": "",
        "vision_model": "",
        "key_url": "https://ollama.com/download",
        "hints": [],
        "skip": ("embed", "embedding", "whisper", "tts"),
    },
    "ollama": {
        "label": "IA local (USB o disco)",
        "kind": "openai",
        "needs_key": False,
        "token_param": "max_tokens",
        "max_tokens": 1000,
        "default_model": "llama3.1",
        "vision_model": "llama3.2-vision",
        "key_url": "https://ollama.com/download",
        "hints": ["llama3.1", "qwen2.5", "llama3.2-vision"],
        "skip": ("embed",),
    },
}

ORDER = ["groq", "openai", "gemini", "anthropic", "ollama", "local"]
KEY_PROVIDERS = [p for p in ORDER if PROVIDERS[p]["needs_key"]]

ANTHROPIC_VERSION = "2023-06-01"

# Proceso que AVI inició. Nunca terminamos procesos ajenos.
_ollama_process = None
_ollama_process_lock = threading.RLock()
_ollama_models_active = ""


class ProviderError(Exception):
    def __init__(self, message, status=None, detail=""):
        super().__init__(message)
        self.status = status
        self.detail = detail


# ---------- Datos básicos ----------

def label(provider):
    return PROVIDERS[provider]["label"]


def is_ready(provider):
    if provider in ("local", "ollama"):
        if discover_local_servers():
            return True
        # Solo inicia Ollama automáticamente si el usuario lo autorizó.
        if config.local_consent():
            ok, _message = start_ollama_background()
            return ok and bool(discover_local_servers())
        return False
    return (not PROVIDERS[provider]["needs_key"]) or bool(config.get_key(provider))


def model_for(provider):
    saved = config.get_model(provider)
    if saved:
        return saved
    if provider == "local":
        try:
            models = list_models("local")
            return models[0] if models else ""
        except ProviderError:
            return ""
    return PROVIDERS[provider]["default_model"]


def vision_model_for(provider):
    return PROVIDERS[provider]["vision_model"] or model_for(provider)


def _base(provider, host=None):
    if provider == "ollama":
        return (host or config.get_ollama_host()).rstrip("/") + "/v1"
    if provider == "local":
        base = (host or config.get_local_host()).rstrip("/")
        return base if base.endswith("/v1") else base + "/v1"
    return PROVIDERS[provider]["base"]


# ---------- HTTP ----------

def _request(method, url, provider, timeout=60.0, **kwargs):
    try:
        response = httpx.request(method, url, timeout=timeout, **kwargs)
    except httpx.ConnectError:
        if provider in ("ollama", "local"):
            raise ProviderError(
                f"No puedo conectar con el servidor de IA local en {config.get_local_host()}. "
                "Actívalo desde Configuración y vuelve a intentarlo."
            )
        raise ProviderError(f"No pude conectar con {label(provider)}. Revisa tu internet.")
    except httpx.TimeoutException:
        raise ProviderError(f"{label(provider)} tardó demasiado en responder.")
    except httpx.HTTPError as error:
        raise ProviderError(f"Error de red con {label(provider)}: {error}")

    if response.status_code >= 400:
        raise _http_error(provider, response)
    return response


def _http_error(provider, response):
    detail = ""
    try:
        data = response.json()
        if isinstance(data, list) and data:
            data = data[0]
        error = data.get("error", data) if isinstance(data, dict) else data
        detail = error.get("message", "") if isinstance(error, dict) else str(error)
    except Exception:
        detail = response.text
    detail = (detail or "")[:200]

    status = response.status_code
    name = label(provider)
    if status in (401, 403):
        message = f"La API key de {name} no es válida o no tiene permiso."
    elif status == 404:
        if provider == "ollama":
            message = "Ollama no tiene ese modelo. Descárgalo con: ollama pull NOMBRE"
        else:
            message = f"{name} no encontró ese modelo. Revisa su nombre en la configuración."
    elif status == 429:
        message = f"Llegaste al límite de uso de {name}. Espera un momento o cambia de proveedor."
    elif status >= 500:
        message = f"{name} tiene problemas ahora mismo. Inténtalo en un rato."
    else:
        message = f"{name} respondió con un error: {detail}"
    return ProviderError(message, status=status, detail=detail)


# ---------- Chat ----------

def complete(provider, model, messages, tools=None, max_tokens=None):
    """Una vuelta de chat, normalizada a contenido + llamadas a herramientas."""
    max_tokens = max_tokens or PROVIDERS[provider]["max_tokens"]
    if PROVIDERS[provider]["kind"] == "anthropic":
        return _complete_anthropic(provider, model, messages, tools, max_tokens)
    # Ollama tiene API nativa para herramientas. Usarla evita diferencias del
    # endpoint OpenAI-compatible y permite fijar num_ctx/num_predict.
    if provider == "local" and config.get_local_server_type() == "ollama":
        return _complete_ollama_native(model, messages, tools, max_tokens)
    try:
        return _complete_openai(provider, model, messages, tools, max_tokens)
    except ProviderError as error:
        # No quitar tools silenciosamente: eso hacía que AVI respondiera texto
        # pero nunca ejecutara la acción solicitada.
        if provider in ("ollama", "local") and tools and error.status == 400 and "tool" in error.detail.lower():
            raise ProviderError(
                "Este modelo/servidor no admite llamadas a herramientas correctamente. "
                "Prueba un modelo instruct que soporte tool calling, por ejemplo Qwen2.5, "
                "o selecciona otro servidor local.", status=error.status, detail=error.detail
            )
        raise


def _complete_ollama_native(model, messages, tools, max_tokens):
    host = config.get_local_host().rstrip("/")
    native_messages = []
    for message in messages:
        item = {"role": message.get("role", "user"), "content": message.get("content") or ""}
        if message.get("tool_calls"):
            item["tool_calls"] = []
            for call in message["tool_calls"]:
                fn = call.get("function", {})
                try:
                    args = fn.get("arguments") or {}
                    if isinstance(args, str):
                        args = json.loads(args)
                except (TypeError, ValueError):
                    args = {}
                item["tool_calls"].append({"function": {"name": fn.get("name", ""), "arguments": args}})
        if message.get("role") == "tool":
            item["name"] = message.get("name", "")
        native_messages.append(item)

    body = {
        "model": model,
        "messages": native_messages,
        "stream": False,
        "options": {"num_ctx": 4096, "num_predict": max_tokens, "temperature": 0.2},
    }
    if tools:
        body["tools"] = tools
    response = _request(
        "POST", host + "/api/chat", "local", timeout=240.0,
        headers={"Content-Type": "application/json"}, json=body,
    )
    try:
        message = response.json().get("message", {})
    except ValueError:
        raise ProviderError("Ollama devolvió una respuesta que no es JSON.")
    calls = []
    for index, call in enumerate(message.get("tool_calls") or []):
        fn = call.get("function", {})
        args = fn.get("arguments") or {}
        calls.append({
            "id": f"ollama_call_{index}_{int(time.time() * 1000)}",
            "type": "function",
            "function": {"name": fn.get("name", ""), "arguments": json.dumps(args, ensure_ascii=False)},
        })
    return {"content": message.get("content") or "", "tool_calls": calls}


def _complete_openai(provider, model, messages, tools, max_tokens):
    info = PROVIDERS[provider]
    headers = {"Content-Type": "application/json"}
    if info["needs_key"]:
        headers["Authorization"] = "Bearer " + config.get_key(provider)

    if provider == "gemini":
        # Gemini quiere el nombre de la herramienta también en la respuesta de la herramienta
        names = {}
        fixed = []
        for message in messages:
            for call in message.get("tool_calls") or []:
                names[call.get("id")] = call["function"]["name"]
            if message["role"] == "tool" and message.get("tool_call_id") in names:
                message = {**message, "name": names[message["tool_call_id"]]}
            fixed.append(message)
        messages = fixed

    body = {"model": model, "messages": messages, info["token_param"]: max_tokens}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"

    response = _request(
        "POST", _base(provider) + "/chat/completions", provider,
        timeout=180.0 if provider in ("ollama", "local") else 60.0,
        headers=headers, json=body,
    )
    try:
        message = response.json()["choices"][0]["message"]
    except (KeyError, IndexError, ValueError):
        raise ProviderError(f"{label(provider)} respondió algo que no entiendo.")

    calls = message.get("tool_calls") or []
    for index, call in enumerate(calls):
        call.setdefault("type", "function")
        if not call.get("id"):
            call["id"] = f"call_{index}"
    return {"content": message.get("content") or "", "tool_calls": calls}


# ---------- Claude (Anthropic) ----------

def _anthropic_blocks(content):
    """Texto o lista de partes (texto/imagen) en formato OpenAI -> bloques de Claude."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content else []
    blocks = []
    for part in content or []:
        if part.get("type") == "text":
            blocks.append({"type": "text", "text": part.get("text", "")})
        elif part.get("type") == "image_url":
            url = part["image_url"]["url"]
            header, _, data = url.partition(",")
            media_type = header.split(";")[0].replace("data:", "") or "image/jpeg"
            blocks.append({
                "type": "image",
                "source": {"type": "base64", "media_type": media_type, "data": data},
            })
    return blocks


def _to_anthropic(messages, tools):
    system = []
    out = []

    def add(role, blocks):
        # Claude pide turnos que alternan: lo que sigue del mismo rol se junta
        if out and out[-1]["role"] == role:
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role": role, "content": list(blocks)})

    for message in messages:
        role = message["role"]
        if role == "system":
            system.append(message["content"])
        elif role == "user":
            add("user", _anthropic_blocks(message["content"]))
        elif role == "assistant":
            blocks = _anthropic_blocks(message.get("content") or "")
            for call in message.get("tool_calls") or []:
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                blocks.append({
                    "type": "tool_use",
                    "id": call["id"],
                    "name": call["function"]["name"],
                    "input": args,
                })
            add("assistant", blocks or [{"type": "text", "text": "..."}])
        elif role == "tool":
            add("user", [{
                "type": "tool_result",
                "tool_use_id": message["tool_call_id"],
                "content": message.get("content") or "",
            }])

    body = {"messages": out, "system": "\n\n".join(system)}
    if tools:
        body["tools"] = [
            {
                "name": tool["function"]["name"],
                "description": tool["function"].get("description", ""),
                "input_schema": tool["function"].get("parameters")
                or {"type": "object", "properties": {}},
            }
            for tool in tools
        ]
        body["tool_choice"] = {"type": "auto"}
    return body


def _anthropic_headers(key):
    return {
        "x-api-key": key,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json",
    }


def _complete_anthropic(provider, model, messages, tools, max_tokens):
    body = _to_anthropic(messages, tools)
    body["model"] = model
    body["max_tokens"] = max_tokens

    response = _request(
        "POST", PROVIDERS[provider]["base"] + "/messages", provider,
        headers=_anthropic_headers(config.get_key(provider)), json=body,
    )
    try:
        blocks = response.json()["content"]
    except (KeyError, ValueError):
        raise ProviderError(f"{label(provider)} respondió algo que no entiendo.")

    text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    calls = [
        {
            "id": b["id"],
            "type": "function",
            "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {})},
        }
        for b in blocks if b.get("type") == "tool_use"
    ]
    return {"content": text, "tool_calls": calls}


# ---------- Visión ----------

def describe_image(provider, model, prompt, jpeg_base64):
    """Le manda una imagen (JPEG en base64) al modelo y devuelve lo que ve."""
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + jpeg_base64}},
        ],
    }]
    return complete(provider, model, messages, None)["content"].strip()


# ---------- Lista de modelos ----------

def ollama_running(timeout=0.5):
    """True si Ollama responde, aunque todavía no tenga ningún modelo descargado."""
    try:
        httpx.get(config.get_ollama_host().rstrip("/") + "/api/tags", timeout=timeout).raise_for_status()
        return True
    except (httpx.HTTPError, ValueError):
        return False


def discover_local_servers(timeout=0.7):
    """Detecta servidores locales conocidos y devuelve {type, host, models}."""
    found = []
    candidates = [
        ("ollama", config.get_ollama_host()),
        ("lmstudio", "http://127.0.0.1:1234"),
        ("llamacpp", "http://127.0.0.1:8080"),
        ("localai", "http://127.0.0.1:8080"),
        ("localai", "http://127.0.0.1:8081"),
    ]
    seen = set()
    for kind, host in candidates:
        if host in seen:
            continue
        seen.add(host)
        try:
            if kind == "ollama":
                response = httpx.get(host.rstrip("/") + "/api/tags", timeout=timeout)
                response.raise_for_status()
                models = [m.get("name", "") for m in response.json().get("models", [])]
            else:
                response = httpx.get(host.rstrip("/") + "/v1/models", timeout=timeout)
                response.raise_for_status()
                models = [m.get("id", "") for m in response.json().get("data", [])]
            models = sorted({m for m in models if m})
            if models:
                found.append({"type": kind, "host": host, "models": models})
        except (httpx.HTTPError, ValueError, KeyError):
            continue
    return found


def find_ollama():
    """Busca primero el motor asociado al almacén de modelos seleccionado."""
    app = config.app_dir()
    configured = config.get_ollama_executable()
    bundled = [
        configured,
        str(app / "runtime" / "ollama" / "ollama.exe"),
        str(app / "ollama" / "ollama.exe"),
        str(app.parent / "ollama" / "ollama.exe"),
    ]
    try:
        import ollama_runtime
        bundled.insert(1, str(ollama_runtime.runtime_dir() / "ollama.exe"))
    except Exception:
        pass
    for path in bundled:
        if os.path.isfile(path):
            return path
    found = shutil.which("ollama")
    if found:
        return found
    possible = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
        os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Ollama", "ollama.exe"),
    ]
    return next((x for x in possible if x and os.path.isfile(x)), None)


def usable_models_dir(path):
    """Devuelve la carpeta de modelos solo si se puede usar (por ejemplo, si la USB está conectada)."""
    path = (path or "").strip()
    if not path:
        return ""
    drive = os.path.splitdrive(path)[0]
    if drive and not os.path.exists(drive + os.sep):
        return ""
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return ""
    return path


def scan_model_locations():
    """Busca almacenes Ollama conocidos en unidades locales/removibles sin copiar datos."""
    candidates = []
    app = config.app_dir()
    candidates.extend([app / "models", app / "ollama" / "models", app.parent / "models"])
    if os.name == "nt":
        import string
        for letter in string.ascii_uppercase:
            root = Path(f"{letter}:\\")
            if not root.exists():
                continue
            candidates.extend([
                root / ".ollama" / "models",
                root / "OllamaModels",
                root / "AVI" / "models",
                root / "A.V.I" / "models",
            ])
    else:
        candidates.extend([Path.home() / ".ollama" / "models", Path("/mnt")])
    found, seen = [], set()
    for folder in candidates:
        try:
            folder = folder.resolve()
            if folder in seen or not (folder / "manifests").is_dir() or not (folder / "blobs").is_dir():
                continue
            seen.add(folder)
            found.append({"path": str(folder), "models": _models_in_store(folder)})
        except OSError:
            continue
    return found


def _models_in_store(folder):
    names = []
    manifests = Path(folder) / "manifests"
    try:
        for path in manifests.rglob("*"):
            if path.is_file():
                # Estructura: manifests/registry.ollama.ai/library/qwen2.5/3b
                parts = path.relative_to(manifests).parts
                if len(parts) >= 3:
                    names.append(":".join((parts[-2], parts[-1])))
    except OSError:
        pass
    return sorted(set(names))


def stop_ollama():
    """Detiene únicamente el proceso ollama serve que inició esta instancia de AVI."""
    global _ollama_process, _ollama_models_active
    with _ollama_process_lock:
        process = _ollama_process
        if process is None:
            return False
        try:
            if process.poll() is None:
                if os.name == "nt":
                    # /T termina solo el árbol de este PID, no todos los ollama.exe del equipo.
                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   creationflags=flags, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=10)
                else:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
            try:
                process.wait(timeout=3)
            except Exception:
                pass
        finally:
            _ollama_process = None
            _ollama_models_active = ""
        return True


def start_ollama_background(models_dir=None, restart=False):
    """Inicia Ollama en segundo plano y registra el PID para detener solo lo propio."""
    global _ollama_process, _ollama_models_active
    try:
        with _ollama_process_lock:
            if restart and _ollama_process is not None:
                stop_ollama()
            if ollama_running():
                # No reclamamos ni detenemos servidores que AVI no haya iniciado.
                return True, "Ya hay un servidor Ollama activo; AVI no lo administrará ni lo cerrará."
            executable = find_ollama()
            if not executable:
                return False, "No encontré Ollama. Puedes instalarlo o usar el ejecutable portátil junto a AVI."
            chosen = config.get_models_dir() if models_dir is None else models_dir
            if not chosen:
                app = config.app_dir()
                for candidate in (app / "models", app.parent / "models"):
                    if (candidate / "blobs").is_dir() and (candidate / "manifests").is_dir():
                        chosen = str(candidate)
                        break
            usable = usable_models_dir(chosen)
            env = os.environ.copy()
            if usable:
                env["OLLAMA_MODELS"] = usable
                _ollama_models_active = usable
            else:
                env.pop("OLLAMA_MODELS", None)
                _ollama_models_active = ""
            # Servidor y cliente usan el mismo puerto. En USB se reserva 11435
            # para no apropiarse del Ollama instalado previamente en Windows.
            host = config.get_ollama_host()
            env["OLLAMA_HOST"] = host.replace("http://", "").replace("https://", "")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            _ollama_process = subprocess.Popen(
                [executable, "serve"], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=flags, close_fds=True, env=env,
            )
            for _ in range(30):
                time.sleep(0.3)
                if _ollama_process.poll() is not None:
                    code = _ollama_process.returncode
                    _ollama_process = None
                    return False, f"Ollama terminó durante el inicio (código {code})."
                if ollama_running():
                    return True, (
                        f"Ollama iniciado desde: {executable} | "
                        f"Modelos: {usable or 'ruta predeterminada de Ollama'}"
                    )
            stop_ollama()
            return False, f"Ollama no respondió a tiempo en {config.get_ollama_host()}. Comprueba si ese puerto está ocupado."
    except Exception as error:
        return False, f"No pude iniciar Ollama en segundo plano: {error}"


def list_models(provider, key=None, host=None):
    """Modelos disponibles en el proveedor elegido o en servidores locales detectados."""
    info = PROVIDERS[provider]
    key = (key if key is not None else config.get_key(provider)).strip()
    if info["needs_key"] and not key:
        raise ProviderError(f"Primero escribe tu API key de {label(provider)}.")

    if provider == "local":
        servers = discover_local_servers()
        if host:
            normalized = host.rstrip("/")
            servers = [x for x in servers if x["host"].rstrip("/") == normalized]
        if not servers:
            raise ProviderError("No detecté servidores locales activos. Acepta iniciar Ollama o inicia LM Studio/llama.cpp y pulsa actualizar.")
        # Prioridad: Ollama, luego LM Studio, después otros compatibles.
        priority = {"ollama": 0, "lmstudio": 1, "llamacpp": 2, "localai": 3}
        servers.sort(key=lambda x: priority.get(x["type"], 9))
        selected = servers[0]
        config.update(local_host=selected["host"], local_server_type=selected["type"])
        return selected["models"]

    if provider == "ollama":
        base = (host or config.get_ollama_host()).rstrip("/")
        data = _request("GET", base + "/api/tags", provider, timeout=8.0).json()
        names = [m.get("name", "") for m in data.get("models", [])]
    elif info["kind"] == "anthropic":
        data = _request(
            "GET", info["base"] + "/models?limit=100", provider, timeout=15.0,
            headers=_anthropic_headers(key),
        ).json()
        names = [m.get("id", "") for m in data.get("data", [])]
    else:
        data = _request(
            "GET", info["base"] + "/models", provider, timeout=15.0,
            headers={"Authorization": "Bearer " + key},
        ).json()
        names = [m.get("id", "") for m in data.get("data", [])]

    clean = []
    for name in names:
        name = name.replace("models/", "", 1)
        if name and not any(word in name.lower() for word in info["skip"]):
            clean.append(name)
    return sorted(set(clean))


# ---------- Voz a texto (micrófono) ----------

STT = [
    ("groq", "https://api.groq.com/openai/v1/audio/transcriptions",
     ["whisper-large-v3-turbo"]),
    ("openai", "https://api.openai.com/v1/audio/transcriptions",
     ["gpt-4o-mini-transcribe", "whisper-1"]),
]


def transcribe_audio(path):
    """Pasa un .wav a texto con el primer servicio que tenga API key (Groq u OpenAI)."""
    for provider, url, models in STT:
        key = config.get_key(provider)
        if not key:
            continue
        with open(path, "rb") as audio:
            data = audio.read()
        last_error = None
        for model in models:
            try:
                response = _request(
                    "POST", url, provider,
                    headers={"Authorization": "Bearer " + key},
                    data={"model": model, "language": "es"},
                    files={"file": ("voz.wav", data, "audio/wav")},
                )
                return (response.json().get("text") or "").strip()
            except ProviderError as error:
                last_error = error
                if error.status != 404:  # 404 = ese modelo ya no existe: probar el siguiente
                    raise
        raise last_error
    raise ProviderError(
        "Para usar el micrófono necesito una API key de Groq o de OpenAI "
        "(doble clic en la barra)."
    )
