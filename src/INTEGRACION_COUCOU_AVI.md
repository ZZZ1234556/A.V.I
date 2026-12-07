# A.V.I. — Integración progresiva de funciones inspiradas en Coucou

Esta versión parte del A.V.I. ORIGINAL y conserva sus módulos y proveedores actuales.

## Incluido en esta primera etapa

- Panel superior rectangular y centrado, con modo compacto tras 5 segundos.
- Chat oculto hasta que el usuario lo abre; avatar compacto accesible.
- Centro de agentes accesible desde el icono `◈` o el menú contextual.
- Receptor local HTTP limitado a `127.0.0.1`, con token aleatorio por ejecución.
- Registro local de sesiones y eventos de Claude Code.
- Solicitudes de aprobación Allow / Deny con vista previa de la herramienta, proyecto, sesión y argumentos recibidos.
- Confirmación adicional antes de aplicar Allow o Deny desde el panel.
- Instalador opcional de hooks de Claude Code. Antes de modificar `%USERPROFILE%\.claude\settings.json`, solicita consentimiento y crea una copia de seguridad; conserva los hooks existentes.
- Los argumentos de la solicitud se muestran localmente para que puedas revisarlos; evita compartir capturas que contengan rutas o datos sensibles.
- Si A.V.I. se cierra, no responde o vence el tiempo, el hook no concede permiso ni fuerza un rechazo: Claude Code vuelve a mostrar su propia solicitud en el terminal.

## Activar el monitor de Claude Code

1. Abre A.V.I.
2. Abre el panel superior y pulsa el icono `◈`, o haz clic derecho y elige **Centro de agentes**.
3. Pulsa **Conectar Claude Code** y acepta la modificación de configuración.
4. Inicia o continúa una sesión de Claude Code. Los eventos aparecerán en el centro.

El hook requiere que Python esté disponible en Windows (`python` o `py`). El instalador conserva los hooks existentes y crea un archivo `settings.json.avi-backup-AAAAmmdd-HHMMSS` antes de guardar cambios.

## Privacidad y límites de esta etapa

- Los eventos se envían solo a un servidor local en `127.0.0.1`; no hay cuenta, nube ni telemetría.
- El historial resumido se guarda en `%APPDATA%\\AVI\\agent_sessions.json`.
- Esta primera etapa es de observación: todavía no aprueba ni rechaza permisos de agentes.
- La integración inicial instala hooks para Claude Code. Los adaptadores de Codex, Gemini CLI, Cursor, OpenCode y otros agentes se incorporarán por etapas y según sus APIs/hook systems reales.

## Próximas etapas previstas

1. Adaptadores de más agentes y visualización de actividad/cambios de archivos.
2. Memoria de proyectos y búsqueda local de sesiones.
4. Agentes especializados para tareas acotadas, aislados por proyecto y con revisión antes de aplicar cambios.
5. Integraciones externas opcionales y notificaciones.

Las funciones de Apple/iCloud y las funciones de Coucou Cloud no se trasladan literalmente a Windows; se diseñarán equivalentes locales cuando tenga sentido.


## Etapa 3 — revisión de aprobaciones

- Se añadió un panel de detalle para ver los argumentos de la solicitud seleccionada.
- Allow y Deny requieren una segunda confirmación y el valor predeterminado es No.
- Se ajustó el timeout/desconexión para que Claude Code vuelva a preguntar en su terminal, en vez de conceder o denegar silenciosamente.
- La vista previa se escapa como HTML para que texto enviado por el agente no se interprete como marcado.

La validación realizada en este paquete es de sintaxis Python. La ejecución gráfica y los hooks reales deben probarse en Windows con Claude Code instalado.
