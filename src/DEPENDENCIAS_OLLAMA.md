# Dependencias locales de AVI

AVI puede instalar Ollama bajo demanda cuando el usuario intenta descargar un modelo local.

- El instalador consulta la última publicación oficial de `ollama/ollama` en GitHub.
- En Windows descarga el paquete ZIP oficial correspondiente a la arquitectura AMD64 o ARM64.
- Verifica SHA-256 cuando GitHub publica el digest del archivo.
- Extrae el motor en `runtime/ollama` (modo portable) o en `%APPDATA%\AVI\runtime\ollama` (instalación normal).
- Comprueba `ollama.exe --version` antes de continuar con la descarga del modelo.
- El modelo se descarga luego al almacén que el usuario haya seleccionado.
- No ejecuta instaladores MSI ni requiere permisos de administrador.
- No detiene ni modifica procesos de Ollama ajenos.

El ZIP oficial de Windows puede ser grande (más de 1 GB). El paquete base incluye el CLI y dependencias GPU de NVIDIA; AMD ROCm y otros backends pueden requerir paquetes oficiales adicionales según el hardware. Consulta la documentación oficial de Ollama para conocer los requisitos actuales:
https://github.com/ollama/ollama/blob/main/docs/windows.mdx
