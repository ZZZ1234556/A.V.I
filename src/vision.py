"""Visión de AVI: toma una captura de la pantalla y se la manda al modelo para que la vea."""
import base64
import io

import config
import providers

MAX_SIDE = 1600  # la captura se achica a esto para que viaje rápido


def capture_b64():
    """Captura todas las pantallas y la devuelve como JPEG en base64."""
    from PIL import ImageGrab

    try:
        image = ImageGrab.grab(all_screens=True)
    except Exception:
        import pyautogui
        image = pyautogui.screenshot()

    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def resolve():
    """(proveedor, modelo) que se usan para mirar la pantalla."""
    provider = config.get_vision_provider()
    if provider in providers.PROVIDERS:
        model = config.get_vision_model() or providers.vision_model_for(provider)
    else:
        provider = config.get_provider()
        model = providers.vision_model_for(provider)
    return provider, model


def look(question=""):
    """Herramienta look_at_screen: devuelve en texto lo que se ve (o por qué no se pudo)."""
    if not config.vision_enabled():
        return "La visión está desactivada en la configuración de AVI."

    provider, model = resolve()
    if not providers.is_ready(provider):
        return (
            f"Para ver la pantalla necesito la API key de {providers.label(provider)} "
            "(doble clic en la barra)."
        )

    try:
        image = capture_b64()
    except Exception as error:
        return f"No pude tomar la captura de pantalla: {error}"

    prompt = "Esta es una captura de la pantalla del usuario. "
    if question:
        prompt += f"Él quiere saber: {question}. "
    prompt += (
        "Responde en español, claro y breve, según lo que se ve. "
        "Si hay texto importante (errores, títulos, números), léelo."
    )

    try:
        return providers.describe_image(provider, model, prompt, image) or \
            "No pude distinguir nada claro en la pantalla."
    except providers.ProviderError as error:
        return f"No pude analizar la captura: {error}"
