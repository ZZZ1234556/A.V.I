import json
import os

from groq import Groq

import config
from pc_control import TOOLS, run_tool

client = None


def reload_client():
    """Crea (o borra) el cliente de Groq segun la configuracion guardada."""
    global client
    key = config.get_api_key()
    client = Groq(api_key=key, timeout=30) if key else None


def is_configured():
    return client is not None


reload_client()

MAX_HISTORY = 20
MAX_TOOL_ROUNDS = 5

SYSTEM_PROMPT = (
    "Tu nombre es AVI, Asistente Virtual Independiente. Eres un asistente "
    "amable, inteligente y directo que controla la PC con Windows del usuario "
    "mediante herramientas. Responde siempre en español y de forma breve. "
    "Cuando el usuario pida una acción en la PC (abrir algo, buscar, volumen, etc.) "
    "usa la herramienta de inmediato, sin preguntar ni decir que no puedes. "
    "Para acciones peligrosas (apagar, reiniciar, cerrar programas, ejecutar "
    "comandos) NUNCA uses confirmed=true sin que el usuario haya dicho "
    "explícitamente que sí: primero pregúntale."
)

history = []  # Solo mensajes de texto (usuario / asistente)

STT_MODEL = "whisper-large-v3-turbo"


def transcribe(path):
    """Pasa un audio (.wav) a texto con Whisper de Groq."""
    if client is None:
        raise RuntimeError("Falta tu API key de Groq (doble clic en la barra).")
    with open(path, "rb") as audio:
        result = client.audio.transcriptions.create(
            file=(os.path.basename(path), audio.read()),
            model=STT_MODEL,
            language="es",
        )
    return (getattr(result, "text", "") or "").strip()


def ask_avi(message):
    if client is None:
        return "Falta tu API key de Groq. Dale doble clic a la barra para configurarla."

    history.append({"role": "user", "content": message})
    del history[:-MAX_HISTORY]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history

    answer = ""
    for _ in range(MAX_TOOL_ROUNDS):
        response = client.chat.completions.create(
            model=config.get_model(),
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            max_completion_tokens=700,
        )
        msg = response.choices[0].message

        if not msg.tool_calls:
            answer = msg.content or "Hecho."
            break

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    },
                }
                for call in msg.tool_calls
            ],
        })

        for call in msg.tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            print("[AVI] herramienta:", call.function.name, args, flush=True)
            result = run_tool(call.function.name, args)
            print("[AVI] resultado:", result, flush=True)
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": result,
            })
    else:
        answer = "Hice varias acciones pero no pude terminar. ¿Puedes repetirlo?"

    history.append({"role": "assistant", "content": answer})
    return answer