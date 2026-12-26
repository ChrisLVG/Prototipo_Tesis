# Tareas — Cliente OpenCode V2

## T1 — Configurar y probar el cliente OpenCode V2
Estado: completada

### Descripción

Añadir la configuración segura del servidor y el adaptador asíncrono que
implementa el flujo V2 completo. El adaptador solo devuelve el JSON
consolidado validado y deja la escritura de archivos al backend.

### Archivos y cambios

- Modificar `servidor/app/config.py` para leer `OPENCODE_URL` y
  `OPENCODE_PASSWORD` sin hacerlas obligatorias al importar el backend.
- Crear `servidor/app/agentes/cliente_opencode.py` con
  `ClienteOpenCode.ejecutar_agente(nombre_agente, entrada)`.
- Añadir pruebas a `servidor/pruebas/unidad/test_config_y_estados.py` y crear
  `servidor/pruebas/unidad/test_cliente_opencode.py`.
- Actualizar `agents.md` con los nombres de configuración y la regla de no
  versionar `.env`.
- Actualizar `memory.md` al finalizar.

### Validaciones y casos borde

- Usar `httpx.AsyncClient` con `auth=("opencode", password)` y no registrar ni
  incluir la contraseña en errores.
- Comprobar sesión V2, prompt V2 y lectura repetida de mensajes, con intervalo
  de 0.5 segundos y timeout total de 300 segundos.
- Respetar el contrato local confirmado: crear la sesión con `agent`, leer
  `data.id`, enviar `{"text": entrada}` y recorrer `data`/`cursor.next` de los
  mensajes `assistant`.
- Reconocer el consolidado por `pendientes_confirmar` en la raíz y ausencia de
  `documento.hoja` y `documento.modulo`; ignorar los JSON por hoja como
  resultado y validar solo el consolidado con `SalidaAgente`.
- Exigir el marcador separado exacto `informacion extraida` y un único
  consolidado válido.
- Hacer visibles los errores de configuración, HTTP, conexión, identificador,
  JSON consolidado, validación y timeout; no devolver resultados parciales.
- Simular el transporte y el tiempo en pruebas; no conectar al servidor ni
  escribir archivos JSON.

### Criterios de aceptación

- Las pruebas enfocadas pasan con
  `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "opencode"`.
- La suite pasa con `uv run --no-sync python -m pytest`.
- `git diff --check` pasa y `.env` continúa ignorado y sin versionar.
- El cliente devuelve solo el `SalidaAgente` consolidado; el guardado con los
  nombres acordados queda en el backend.
- No se instalan paquetes ni se modifican valores del `.env`.
