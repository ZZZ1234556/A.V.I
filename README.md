# I.V.I. — Inteligencia Virtual Independiente

Asistente de escritorio para Windows con avatar animado que entiende lenguaje natural
y controla tu PC: abre programas, busca en Google, sube el volumen, toma capturas,
escribe por ti y más. Funciona con la API de [Groq](https://console.groq.com/keys).

## Uso rápido (sin instalar Python)

1. Descarga `IVI-windows.zip` desde [Releases](../../releases).
2. Descomprime y ejecuta `IVI.exe`.
3. En el primer arranque pega tu API key de Groq (o más tarde con el engranaje ⚙).

## Ejecutar desde el código

```bash
git clone https://github.com/TU_USUARIO/AVI.git
cd AVI
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src/main.py
```

## Qué puede hacer

| Pídele...                         | IVI hace...                         |
|-----------------------------------|-------------------------------------|
| "Abre la calculadora"             | Abre el programa                    |
| "Busca recetas de pasta"          | Busca en Google                     |
| "Sube el volumen"                 | Cambia el volumen del sistema       |
| "Toma una captura"                | Guarda un PNG en Imágenes           |
| "¿Cómo está mi batería?"          | Muestra CPU, RAM, disco y batería   |
| "Apaga la PC"                     | Pide confirmación antes de actuar   |

Las acciones peligrosas (apagar, reiniciar, cerrar programas, ejecutar comandos)
**siempre piden confirmación**.

## Seguridad y privacidad

- Tu API key se guarda en `%APPDATA%\IVI\config.json`, en tu usuario de Windows.
  Nunca va dentro del programa ni del repositorio.
- Tus mensajes se envían a Groq para generar la respuesta.
- IVI puede controlar tu teclado, mouse y comandos del sistema: úsalo en tu propia PC.

## Compilar el .exe

Ejecuta `build_exe.bat` (resultado en `dist\IVI\IVI.exe`) o crea un tag
`vX.Y.Z` y GitHub Actions publicará el `.zip` en Releases.
Recomendado Python 3.12 o 3.13 para compilar.

## Estructura

```
src/
├── main.py             # punto de entrada
├── interface.py        # ventana principal
├── avatar.py           # avatar animado
├── assistant.py        # conexión con Groq + tool calling
├── pc_control.py       # herramientas para controlar la PC
├── config.py           # configuración del usuario
├── settings_dialog.py  # pantalla de ajustes
└── wakeword.py         # (pendiente) activación por voz
```

## Licencia

MIT
