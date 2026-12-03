# A.V.I. — Asistente Virtual Independiente

Asistente de escritorio para Windows con avatar animado que entiende lenguaje natural
y controla tu PC: abre programas, busca en Google, sube el volumen, toma capturas,
escribe por ti y más. Le puedes escribir o hablar con el micrófono, y te responde con voz.
Funciona con la API de [Groq](https://console.groq.com/keys).

## Uso rápido (sin instalar Python)

1. Descarga `AVI-windows.zip` desde [Releases](../../releases).
2. Descomprime y ejecuta `AVI.exe`.
3. En el primer arranque pega tu API key de Groq (o más tarde con doble clic en la barra).

## Ejecutar desde el código

```bash
git clone https://github.com/ZZZ1234556/A.V.I.git
cd A.V.I
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src/main.py
```

## Qué puede hacer

| Pídele...                         | AVI hace...                         |
|-----------------------------------|-------------------------------------|
| "Abre la calculadora"             | Abre el programa                    |
| "Busca recetas de pasta"          | Busca en Google                     |
| "Sube el volumen"                 | Cambia el volumen del sistema       |
| "Toma una captura"                | Guarda un PNG en Imágenes           |
| "¿Cómo está mi batería?"          | Muestra CPU, RAM, disco y batería   |
| "Apaga la PC"                     | Pide confirmación antes de actuar   |

Las acciones peligrosas (apagar, reiniciar, cerrar programas, ejecutar comandos)
**siempre piden confirmación**.

## Cómo se maneja

- AVI aparece como una onda de sonido con su barrita para escribir debajo ("Hablemos...").
- Quieta, la onda se ve como puntitos; se mueve cuando AVI habla o cuando le hablas.
- **Clic en la onda** (o la tecla `Esc`): oculta o muestra la barra.
- **Doble clic en la barra**: abre la configuración (API key, voz, micrófono).
- **Arrastrar**: mueve a AVI por la pantalla. **Clic derecho**: menú con *Salir*.

## Voz y micrófono

- AVI responde en voz alta (la voz se puede apagar o cambiar en la configuración).
- Pulsa el botón 🎤, habla y vuelve a pulsarlo (⏹): tu voz se convierte en texto y se envía sola.
- En la configuración puedes elegir qué micrófono usar; por defecto usa el predeterminado de Windows.

## Seguridad y privacidad

- Tu API key se guarda en `%APPDATA%\AVI\config.json`, en tu usuario de Windows.
  Nunca va dentro del programa ni del repositorio.
- Tus mensajes se envían a Groq para generar la respuesta. Si usas el micrófono,
  el audio también se envía a Groq para convertirlo en texto.
- AVI puede controlar tu teclado, mouse y comandos del sistema: úsalo en tu propia PC.

## Compilar el .exe

Ejecuta `build_exe.bat` (resultado en `dist\AVI\AVI.exe`).
Para publicarlo: comprime la carpeta `dist\AVI` como `AVI-windows.zip` y súbelo en
la sección Releases del repositorio.
Recomendado Python 3.12 o 3.13 para compilar.

## Estructura

```
src/
├── main.py             # punto de entrada
├── interface.py        # ventana: onda + barra para escribir
├── avatar.py           # avatar animado
├── assistant.py        # conexión con Groq + tool calling + transcripción
├── pc_control.py       # herramientas para controlar la PC
├── config.py           # configuración del usuario
├── settings_dialog.py  # pantalla de ajustes
├── voice.py            # voz de AVI (texto a voz)
├── mic.py              # micrófono (grabación)
└── wakeword.py         # (pendiente) activación por voz
```

## Licencia

MIT