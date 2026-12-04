
import pyttsx3

VOZ_HELENA = (
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech"
    r"\Voices\Tokens\TTS_MS_ES-ES_HELENA_11.0"
)


def hablar(texto):
    motor = pyttsx3.init()

    motor.setProperty("voice", VOZ_HELENA)
    motor.setProperty("rate", 175)
    motor.setProperty("volume", 1.0)

    motor.say(texto)
    motor.runAndWait()

    motor.stop()


if __name__ == "__main__":
    hablar(
        "Hola, soy A.V.I. Tu asistente virtual inteligente. "
        "Estoy lista para ayudarte."
    )
