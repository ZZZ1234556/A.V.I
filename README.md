<p align="center">
  <img src="assets/AVI_banner.png" width="100%" alt="A.V.I.">
</p># A.V.I. — Asistente Virtual Independiente

A.V.I. (Asistente Virtual Independiente) es un asistente personal desarrollado en Python para Windows. Su objetivo es permitir que el usuario interactúe con su computadora mediante comandos de voz o texto, utilizando inteligencia artificial para responder preguntas, analizar información y ejecutar acciones en el sistema.

El proyecto combina inteligencia artificial en la nube y modelos locales, ofreciendo diferentes proveedores y opciones para adaptar el funcionamiento del asistente a cada equipo.

## 1. ¿Qué puede hacer A.V.I.?

### Inteligencia artificial

A.V.I. permite seleccionar diferentes proveedores de inteligencia artificial:

- Groq.
- OpenAI.
- Google Gemini.
- Anthropic Claude.
- Ollama y otros servidores locales compatibles.

El usuario puede seleccionar el proveedor y el modelo que desea utilizar desde Configuración.

### Control de la computadora

A.V.I. incorpora herramientas para interactuar con Windows. Entre sus funciones se encuentran:

- Abrir aplicaciones.
- Abrir páginas web.
- Realizar búsquedas en Internet.
- Controlar el volumen.
- Silenciar el sonido.
- Tomar capturas de pantalla.
- Ejecutar acciones mediante herramientas integradas.

Las acciones sensibles, como apagar o reiniciar el equipo, requieren confirmación del usuario.

### Reconocimiento de pantalla

A.V.I. dispone de una función de visión que permite analizar lo que aparece en la pantalla.

Puede utilizarse para:
- Consultar qué aparece en pantalla.
- Obtener ayuda con errores.
- Leer o interpretar información visible.
- Analizar elementos que el usuario está observando.

La función requiere un proveedor y un modelo compatibles con visión.

### Sistema de voz

A.V.I. incorpora funciones de voz y micrófono para interactuar con el asistente sin depender exclusivamente del teclado.

La configuración permite seleccionar la voz, activar o desactivar la voz y elegir dispositivos de entrada y salida de audio.

El reconocimiento de voz utiliza servicios compatibles de Whisper de Groq u OpenAI, por lo que necesita una de esas configuraciones.

## 2. Centro de Inteligencia Artificial

El Centro de Inteligencia está integrado en la misma ventana de Configuración.

Su finalidad es facilitar la administración de modelos de inteligencia artificial locales mediante Ollama.

### Mi PC

Permite consultar información del equipo:

- Memoria RAM.
- Procesador.
- Número de núcleos o hilos lógicos.
- Gráficos detectados.

También ofrece recomendaciones orientativas sobre el tamaño de los modelos que podrían funcionar en el equipo.

Estas recomendaciones no garantizan el rendimiento, ya que también influyen la cuantización, la memoria gráfica y el contexto utilizado.

### Todos los modelos

Permite explorar la biblioteca pública de modelos de Ollama.

Incluye:

- Búsqueda de modelos por nombre o descripción.
- Filtro por capacidades.
- Modelos con herramientas.
- Modelos con visión.
- Modelos de razonamiento.
- Modelos de embeddings.
- Información y descripción de cada modelo.
- Variantes y tamaños disponibles.
- Acceso a la ficha del modelo en la página de Ollama.

El catálogo se obtiene mediante un índice comunitario de la biblioteca de Ollama, por lo que puede tardar en reflejar modelos recién publicados.

### Descargas

Permite descargar modelos directamente desde A.V.I.

Funcionamiento:

1. Buscar el modelo deseado.
2. Seleccionar el modelo.
3. Elegir la variante o tamaño.
4. Pulsar el botón de descarga.
5. Confirmar la operación.
6. Consultar el progreso en la terminal integrada.

Las descargas se realizan mediante el comando oficial `ollama pull`.

También se puede detener una descarga y limpiar la terminal.

## 3. Cómo instalar A.V.I.

### Requisitos

- Windows de 64 bits.
- Python 3.12 recomendado para el entorno de desarrollo.
- Conexión a Internet para instalar dependencias y utilizar servicios en la nube.
- Una API key de un proveedor compatible si se utilizará IA en la nube.
- Ollama instalado si se utilizarán modelos locales.

### Instalación desde el código fuente

Clonar el repositorio:

```cmd
git clone URL_DE_TU_REPOSITORIO
```

Entrar en la carpeta:

```cmd
cd A.V.I
```

Crear un entorno virtual:

```cmd
python -m venv .venv
```

Activar el entorno:

```cmd
.venv\Scripts\activate
```

Instalar las dependencias:

```cmd
pip install -r requirements.txt
```

Iniciar A.V.I.:

```cmd
python main.py
```

Nota: el repositorio debe incluir un archivo `requirements.txt` actualizado con todas las dependencias del proyecto.

## 4. Cómo configurar A.V.I.

### Configurar inteligencia artificial en la nube

1. Abrir A.V.I.
2. Entrar en Configuración.
3. Abrir la sección de proveedores.
4. Seleccionar Groq, OpenAI, Gemini o Claude.
5. Introducir la API key correspondiente.
6. Pulsar el botón de actualizar modelos.
7. Seleccionar el modelo que se desea utilizar.
8. Guardar la configuración.

Las API keys se guardan en el equipo, dentro de la carpeta:

```text
%APPDATA%\AVI\config.json
```

No deben compartirse ni publicarse en GitHub.

### Configurar inteligencia artificial local

1. Instalar Ollama desde:

   https://ollama.com/download

2. Abrir A.V.I.
3. Entrar en Configuración.
4. Seleccionar el proveedor de IA local.
5. Aceptar o rechazar el permiso para iniciar Ollama automáticamente en segundo plano.
6. Actualizar la lista de modelos locales.
7. Seleccionar el modelo instalado.
8. Guardar los cambios.

A.V.I. también puede detectar servidores compatibles de LM Studio y otros servicios locales.

Para utilizar un modelo que todavía no está instalado, se puede abrir el Centro de Inteligencia, buscarlo y descargarlo desde la sección correspondiente.

## 5. Cómo utilizar A.V.I.

Una vez configurado, puedes comunicarte con el asistente mediante texto o voz.

Algunos ejemplos de instrucciones:

```text
Abre Google.
```

```text
Abre la calculadora.
```

```text
Busca información sobre inteligencia artificial.
```

```text
Sube el volumen.
```

```text
Baja el volumen.
```

```text
Silencia el sonido.
```

```text
Toma una captura de pantalla.
```

También puedes realizar preguntas generales, solicitar explicaciones o pedir ayuda con lo que aparece en tu pantalla.

Las acciones disponibles dependen de las herramientas integradas, del proveedor seleccionado y de las capacidades del modelo.

## 6. Personalización

Desde Configuración puedes ajustar diferentes aspectos:

- Nombre del usuario.
- Instrucciones de personalidad del asistente.
- Proveedor de inteligencia artificial.
- Modelo utilizado.
- API keys.
- Dirección del servidor local.
- Voz del asistente.
- Activación de voz.
- Dispositivo de micrófono.
- Dispositivo de salida de audio.
- Función de visión.
- Tema visual.

## 7. Privacidad y funcionamiento local

A.V.I. permite utilizar modelos locales mediante Ollama y servidores compatibles.

Cuando se utiliza un modelo local, las solicitudes de conversación se envían al servidor local configurado, en lugar de utilizar necesariamente un proveedor de IA en la nube.

Sin embargo, algunas funciones, como las búsquedas web o el reconocimiento de voz mediante servicios externos, pueden necesitar conexión a Internet.

El uso de modelos locales depende de los recursos disponibles en el equipo.

## 8. Tecnologías utilizadas

- Python.
- PySide6 para la interfaz gráfica.
- Ollama para ejecutar modelos locales.
- HTTPX para las comunicaciones HTTP.
- Integración con proveedores de inteligencia artificial.
- Herramientas de control del sistema operativo Windows.

## 9. Objetivo del proyecto

A.V.I. busca convertirse en un asistente virtual independiente, personalizable y capaz de trabajar tanto con inteligencia artificial local como con servicios en la nube.

El proyecto continúa evolucionando con el objetivo de mejorar la interacción por voz, el control de la computadora, la administración de modelos y la experiencia del usuario.

---

**A.V.I. — Asistente Virtual Independiente**

Proyecto en desarrollo.