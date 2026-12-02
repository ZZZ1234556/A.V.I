import ctypes
import json
import os
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import pyautogui

try:
    import psutil
except ImportError:
    psutil = None

pyautogui.PAUSE = 0.05  # Mover el mouse a una esquina de la pantalla aborta (FAILSAFE)

APP_ALIASES = {
    "bloc de notas": "notepad.exe",
    "notepad": "notepad.exe",
    "calculadora": "calc.exe",
    "paint": "mspaint.exe",
    "explorador": "explorer.exe",
    "explorador de archivos": "explorer.exe",
    "configuración": "ms-settings:",
    "ajustes": "ms-settings:",
    "administrador de tareas": "taskmgr.exe",
    "cmd": "cmd.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "chrome": "chrome.exe",
    "brave": "brave.exe",
    "edge": "msedge.exe",
    "firefox": "firefox.exe",
    "spotify": "spotify.exe",
    "discord": "discord.exe",
}

NEEDS_CONFIRM = "ACCIÓN BLOQUEADA: pide confirmación al usuario y repite la llamada con confirmed=true solo si dice que sí."


# ---------- Herramientas ----------

BROWSER_NAMES = ("navegador", "navegador web", "browser", "internet", "el navegador")


def open_app(name):
    if name.lower().strip() in BROWSER_NAMES:
        webbrowser.open("https://www.google.com")
        return "Navegador abierto."

    target = APP_ALIASES.get(name.lower().strip(), name)
    try:
        os.startfile(target)
    except OSError:
        # Intenta por el comando "start" (funciona con muchos programas instalados)
        result = subprocess.run(
            ["cmd", "/c", "start", "", target],
            capture_output=True, timeout=5,
        )
        if result.returncode != 0:
            return f"No pude abrir '{name}'."
    return f"Abierto: {name}"


def close_app(process_name, confirmed=False):
    if not confirmed:
        return NEEDS_CONFIRM
    if not process_name.lower().endswith(".exe"):
        process_name += ".exe"
    result = subprocess.run(
        ["taskkill", "/IM", process_name, "/F"], capture_output=True, text=True
    )
    return result.stdout.strip() or result.stderr.strip()


def open_url(url):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    webbrowser.open(url)
    return f"Abierto: {url}"


def web_search(query):
    webbrowser.open("https://www.google.com/search?q=" + quote_plus(query))
    return f"Buscando en Google: {query}"


def open_path(path):
    path = os.path.expandvars(os.path.expanduser(path))
    if not os.path.exists(path):
        return f"No existe: {path}"
    os.startfile(path)
    return f"Abierto: {path}"


def type_text(text):
    pyautogui.write(text, interval=0.02)  # write no soporta tildes/ñ en algunos casos
    return "Texto escrito."


def press_keys(keys):
    if len(keys) == 1:
        pyautogui.press(keys[0])
    else:
        pyautogui.hotkey(*keys)
    return f"Teclas presionadas: {'+'.join(keys)}"


def volume(action, steps=5):
    key = {"up": "volumeup", "down": "volumedown", "mute": "volumemute"}.get(action)
    if not key:
        return "Acción de volumen no válida."
    for _ in range(1 if action == "mute" else steps):
        pyautogui.press(key)
    return f"Volumen: {action}"


def screenshot():
    folder = Path.home() / "Pictures"
    folder.mkdir(exist_ok=True)
    path = folder / f"captura_{datetime.now():%Y%m%d_%H%M%S}.png"
    pyautogui.screenshot(str(path))
    return f"Captura guardada en {path}"


def system_info():
    if psutil is None:
        return "Instala psutil: pip install psutil"
    info = {
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "ram_percent": psutil.virtual_memory().percent,
        "disk_percent": psutil.disk_usage("C:\\").percent,
    }
    battery = psutil.sensors_battery()
    if battery:
        info["battery_percent"] = battery.percent
        info["charging"] = battery.power_plugged
    return json.dumps(info)


def lock_pc():
    ctypes.windll.user32.LockWorkStation()
    return "PC bloqueada."


def power(action, confirmed=False):
    if not confirmed:
        return NEEDS_CONFIRM
    flags = {"shutdown": "/s", "restart": "/r", "sleep": None}
    if action == "sleep":
        subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    elif action in flags:
        subprocess.run(["shutdown", flags[action], "/t", "10"])
    else:
        return "Acción no válida."
    return f"Ejecutando: {action}"


def run_command(command, confirmed=False):
    if not confirmed:
        return NEEDS_CONFIRM
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True, text=True, timeout=30,
    )
    return (result.stdout or result.stderr)[:1500] or "Comando ejecutado."


FUNCTIONS = {
    "open_app": open_app,
    "close_app": close_app,
    "open_url": open_url,
    "web_search": web_search,
    "open_path": open_path,
    "type_text": type_text,
    "press_keys": press_keys,
    "volume": volume,
    "screenshot": screenshot,
    "system_info": system_info,
    "lock_pc": lock_pc,
    "power": power,
    "run_command": run_command,
}


def run_tool(name, arguments):
    func = FUNCTIONS.get(name)
    if func is None:
        return f"Herramienta desconocida: {name}"
    try:
        return str(func(**arguments))
    except Exception as error:
        return f"Error en {name}: {error}"


# ---------- Esquema para el modelo ----------

def _tool(name, description, properties=None, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties or {},
                "required": required or [],
            },
        },
    }


_confirmed = {"confirmed": {"type": "boolean", "description": "true solo si el usuario ya confirmó explícitamente."}}

TOOLS = [
    _tool("open_app", "Abre un programa de Windows (calculadora, bloc de notas, spotify, etc.).",
          {"name": {"type": "string"}}, ["name"]),
    _tool("close_app", "Cierra un programa por nombre de proceso. Requiere confirmación.",
          {"process_name": {"type": "string"}, **_confirmed}, ["process_name"]),
    _tool("open_url", "Abre una página web en el navegador.",
          {"url": {"type": "string"}}, ["url"]),
    _tool("web_search", "Busca algo en Google.",
          {"query": {"type": "string"}}, ["query"]),
    _tool("open_path", "Abre un archivo o carpeta (acepta %USERPROFILE%, ~, etc.).",
          {"path": {"type": "string"}}, ["path"]),
    _tool("type_text", "Escribe texto con el teclado en la ventana activa.",
          {"text": {"type": "string"}}, ["text"]),
    _tool("press_keys", "Presiona una tecla o combinación, ej. ['ctrl','c'], ['win','d'], ['enter'].",
          {"keys": {"type": "array", "items": {"type": "string"}}}, ["keys"]),
    _tool("volume", "Cambia el volumen del sistema.",
          {"action": {"type": "string", "enum": ["up", "down", "mute"]},
           "steps": {"type": "integer", "description": "Pasos de 2% cada uno. Por defecto 5."}}, ["action"]),
    _tool("screenshot", "Toma una captura de pantalla y la guarda en Imágenes."),
    _tool("system_info", "Devuelve uso de CPU, RAM, disco y batería."),
    _tool("lock_pc", "Bloquea la sesión de Windows."),
    _tool("power", "Apaga, reinicia o suspende la PC. Requiere confirmación.",
          {"action": {"type": "string", "enum": ["shutdown", "restart", "sleep"]}, **_confirmed}, ["action"]),
    _tool("run_command", "Ejecuta un comando de PowerShell. Requiere confirmación.",
          {"command": {"type": "string"}, **_confirmed}, ["command"]),
]
