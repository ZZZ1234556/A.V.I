import json
import re

import config
import providers
import vision
from pc_control import TOOLS, run_tool

MAX_HISTORY = 8
MAX_TOOL_ROUNDS = 8
MAX_LOCAL_HISTORY_CHARS = 4200

BASE_PROMPT = (
    "Tu nombre es AVI, Asistente Virtual Independiente. Eres un asistente "
    "amable, inteligente y directo que controla la PC con Windows del usuario "
    "mediante herramientas. Responde siempre en español y de forma breve. "
    "Cuando el usuario pida una acción en la PC (abrir algo, buscar, volumen, etc.) "
    "usa la herramienta de inmediato, sin preguntar ni decir que no puedes. "
    "No afirmes que hiciste algo si no ejecutaste una herramienta y recibiste su resultado. "
    "Para acciones peligrosas (apagar, reiniciar, cerrar programas, ejecutar "
    "comandos) NUNCA uses confirmed=true sin que el usuario haya dicho "
    "explícitamente que sí: primero pregúntale."
)

VISION_PROMPT = (
    "Tienes la herramienta look_at_screen, que te deja ver la pantalla del usuario. "
    "Úsala tú solo, sin preguntar ni avisar antes, cuando el usuario se refiera a "
    "algo que está viendo o haciendo ('qué es esto', 'ayúdame con este error', "
    "'léeme lo que sale', 'qué opinas de esto', 'qué tengo abierto'). "
    "En 'question' pon lo que el usuario quiere saber."
)

SCREEN_TOOL = {
    "type": "function",
    "function": {
        "name": "look_at_screen",
        "description": (
            "Toma una captura de la pantalla del usuario y la analiza. Úsala cuando el "
            "usuario hable de algo que está viendo en su pantalla."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "Lo que el usuario quiere saber de lo que ve en pantalla.",
                }
            },
            "required": [],
        },
    },
}

history = []  # Solo mensajes de texto (usuario / asistente)


def reload_client():
    """Antes recreaba el cliente de Groq. Ahora cada mensaje lee la configuración."""


def is_configured():
    return providers.is_ready(config.get_provider())


def build_prompt():
    parts = [BASE_PROMPT]
    name = config.get_user_name()
    if name:
        parts.append(f"El usuario se llama {name}; úsalo de vez en cuando, sin exagerar.")
    if config.vision_enabled():
        parts.append(VISION_PROMPT)
    extra = config.get_extra_prompt()
    if extra:
        parts.append(
            "Instrucciones del usuario sobre tu personalidad y cómo responder "
            "(síguelas, pero sin romper las reglas de seguridad de arriba): " + extra
        )
    return " ".join(parts)


def _local_simple_action(message):
    """Controlador determinista para órdenes comunes: ayuda a modelos pequeños."""
    if config.get_provider() != "local":
        return None
    from pc_control import APP_ALIASES

    text = (message or "").strip().lower()
    text = re.sub(r"[¿?¡!.,;]", "", text)
    # Abrir aplicaciones conocidas sin depender de que el modelo genere JSON.
    match = re.match(r"^(?:por favor )?(?:abre|abrir|inicia|iniciar|ejecuta|ejecutar)\s+(?:la |el |los |las )?(.+)$", text)
    if match:
        target = match.group(1).strip()
        websites = {
            "youtube": "https://www.youtube.com",
            "google": "https://www.google.com",
            "facebook": "https://www.facebook.com",
            "whatsapp": "https://web.whatsapp.com",
            "gmail": "https://mail.google.com",
            "tiktok": "https://www.tiktok.com",
        }
        if target in websites:
            return run_tool("open_url", {"url": websites[target]})
        if target in APP_ALIASES or target in ("navegador", "navegador web", "internet"):
            return run_tool("open_app", {"name": target})
    match = re.match(r"^(?:busca|buscar|búscame|buscame)\s+(.+)$", text)
    if match:
        return run_tool("web_search", {"query": match.group(1).strip()})
    if any(x in text for x in ("sube el volumen", "aumenta el volumen", "más volumen", "mas volumen")):
        return run_tool("volume", {"action": "up"})
    if any(x in text for x in ("baja el volumen", "disminuye el volumen", "menos volumen")):
        return run_tool("volume", {"action": "down"})
    if "silencia" in text or "quita el sonido" in text:
        return run_tool("volume", {"action": "mute"})
    if text in ("captura de pantalla", "toma una captura", "haz una captura", "screenshot"):
        return run_tool("screenshot", {})
    return None


def _trim_local_history(messages):
    """Limita contexto previo para no llenar la memoria/contexto de modelos pequeños."""
    if not messages:
        return messages
    kept = []
    total = 0
    for item in reversed(messages):
        size = len(str(item.get("content", "")))
        if kept and total + size > MAX_LOCAL_HISTORY_CHARS:
            break
        kept.append(item)
        total += size
    return list(reversed(kept))


def ask_avi(message, on_tool=None):
    provider = config.get_provider()
    if not providers.is_ready(provider):
        return (
            f"Falta la API key de {providers.label(provider)}. "
            "Dale doble clic a la barra para configurarla."
        )

    # Para órdenes simples, un controlador local ejecuta la acción directamente.
    # Así un modelo pequeño no necesita gastar tokens decidiendo qué JSON generar.
    direct_result = _local_simple_action(message)
    if direct_result is not None:
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": str(direct_result)})
        del history[:-MAX_HISTORY]
        return str(direct_result)

    history.append({"role": "user", "content": message})
    del history[:-MAX_HISTORY]

    model = providers.model_for(provider)
    tools = list(TOOLS)
    if config.vision_enabled():
        tools.append(SCREEN_TOOL)
    previous = history[:-1]
    if provider == "local":
        previous = _trim_local_history(previous)
    messages = [{"role": "system", "content": build_prompt()}] + previous + [history[-1]]

    answer = ""
    local_context_retry = False
    try:
        for round_index in range(MAX_TOOL_ROUNDS):
            try:
                reply = providers.complete(
                    provider, model, messages, tools,
                    max_tokens=650 if provider == "local" else None,
                )
            except providers.ProviderError as error:
                detail = (error.detail + " " + str(error)).lower()
                context_error = any(word in detail for word in (
                    "context length", "context window", "too many tokens",
                    "prompt is too long", "maximum context", "num_ctx",
                ))
                # Reinicia SOLO el contexto conversacional anterior; conserva el
                # mensaje actual y las acciones ya realizadas en esta tarea.
                if provider == "local" and context_error and not local_context_retry:
                    local_context_retry = True
                    current_user = next(
                        (m for m in reversed(messages) if m.get("role") == "user"),
                        {"role": "user", "content": message},
                    )
                    history[:] = [history[-1]]  # elimina el historial viejo de RAM
                    messages = [{"role": "system", "content": build_prompt()}, current_user]
                    continue
                raise

            calls = reply["tool_calls"]
            if not calls:
                answer = reply["content"] or "Hecho."
                break

            messages.append({
                "role": "assistant",
                "content": reply["content"],
                "tool_calls": calls,
            })

            for call in calls:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                    if not isinstance(args, dict):
                        args = {}
                except (json.JSONDecodeError, TypeError):
                    args = {}
                if on_tool:
                    on_tool(name)
                print("[AVI] herramienta:", name, args, flush=True)
                if name == "look_at_screen":
                    result = vision.look(str(args.get("question") or ""))
                else:
                    result = run_tool(name, args)
                result = str(result)
                print("[AVI] resultado:", result[:200], flush=True)
                messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "name": name,
                    "content": result[:1200],
                })
            # En tareas largas conserva el system, la petición actual y el
            # último ciclo de herramientas, no toda la conversación anterior.
            if provider == "local" and len(messages) > 9:
                system_message = messages[0]
                current_user = next(
                    (m for m in reversed(messages) if m.get("role") == "user"),
                    {"role": "user", "content": message},
                )
                last_assistant = next(
                    (m for m in reversed(messages) if m.get("role") == "assistant" and m.get("tool_calls")),
                    None,
                )
                last_tools = []
                if last_assistant:
                    try:
                        pos = messages.index(last_assistant)
                        last_tools = messages[pos + 1:]
                    except ValueError:
                        pass
                messages = [system_message, current_user] + ([last_assistant] + last_tools if last_assistant else [])
        else:
            answer = "He completado varias acciones, pero llegué al límite de pasos de esta tarea. Dime qué sigue y continúo."
    except providers.ProviderError as error:
        history.pop()  # no dejar una conversación a medias si el proveedor falló
        return str(error)

    history.append({"role": "assistant", "content": answer})
    del history[:-MAX_HISTORY]
    return answer


def transcribe(path):
    """Pasa un audio (.wav) a texto (Groq u OpenAI, el que tenga API key)."""
    return providers.transcribe_audio(path)
