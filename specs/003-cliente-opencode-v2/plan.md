# Plan — Cliente OpenCode V2

## Principios de constitucion aplicables

- Principio 1: mantener la contraseña en configuración secreta y no exponerla.
- Principio 4: usar el adaptador como único acceso a OpenCode y devolver datos
  estructurados.
- Principio 5: implementar solo el cliente y la configuración requeridos.
- Principio 6: propagar fallos y no aceptar una salida incompleta o dudosa.
- Principio 8: cubrir el flujo y sus fallos con pruebas automatizadas.

## Cambios de código previstos

### T1 — Configurar y probar el cliente OpenCode V2

- `servidor/app/config.py`: añadir `opencode_url` y `opencode_password`
  opcionales; representar la contraseña como `SecretStr` y ocultarla de
  `repr`. La configuración opcional permite importar el backend sin estas
  variables; el cliente debe fallar explícitamente si se usa sin ellas.
- `servidor/app/agentes/cliente_opencode.py`: crear `ClienteOpenCode` con una
  operación asíncrona que crea sesión, envía el prompt, consulta mensajes y
  devuelve un `SalidaAgente` validado.
- `servidor/pruebas/unidad/test_cliente_opencode.py`: cubrir el protocolo,
  identificación del consolidado, marcador, esquema, autenticación y errores
  con `httpx.MockTransport`, sin servidor real.
- `servidor/pruebas/unidad/test_config_y_estados.py`: añadir pruebas de lectura
  de la URL y contraseña, ausencia de valores y protección de la contraseña.
- `agents.md`: documentar los nombres de las variables de configuración y que
  `.env` permanece local e ignorado por Git.
- `memory.md`: registrar el resultado y decisiones al completar T1.

No se modifica `.env`: ya contiene la URL y la contraseña locales y está
ignorado por Git. `httpx` y Pydantic ya están declarados; no se instalan
dependencias. No se modifica `servidor/app/agentes/esquemas.py`: el consolidado
se valida con `SalidaAgente`, cuyo esquema el usuario confirmó.

## Dependencias

- T1 no tiene dependencias previas.
- La implementación usa `httpx.AsyncClient`, `httpx.MockTransport`,
  `SecretStr` y `SalidaAgente`, ya disponibles en el proyecto.

## Lógica, interfaces y validaciones

- Interfaz prevista:
  `async def ClienteOpenCode.ejecutar_agente(nombre_agente: str, entrada: str) -> SalidaAgente`.
- Antes de abrir conexiones, comprobar que URL y contraseña están presentes y
  que la URL puede usarse como URL HTTP. No incluir la contraseña en errores ni
  registros.
- Crear la sesión con `POST /api/session` y cuerpo JSON vacío; exigir un
  identificador no vacío en `data.id`. El agente se selecciona al crear la
  sesión con el campo `agent`.
- Enviar la entrada como `{"text": entrada}` con
  `POST /api/session/{id}/prompt`.
- Consultar `GET /api/session/{id}/message` cada 0.5 segundos, filtrando
  mensajes `assistant` y recorriendo `cursor.next` hasta leer todas las
  páginas. El límite global de espera empieza al terminar el POST del prompt
  y es de 300 segundos.
- Leer de `data` los mensajes `assistant` y sus elementos de texto en
  `content`. Decodificar los JSON recibidos; ignorar los JSON por hoja para el
  resultado y reconocer el consolidado por la clave raíz
  `pendientes_confirmar` cuando `documento` no contiene `hoja` ni `modulo`.
- Terminar solo cuando exista exactamente un candidato consolidado y se haya
  recibido, en un mensaje separado posterior, el marcador literal
  `informacion extraida`. Validar únicamente el consolidado con
  `SalidaAgente.model_validate` y devolver ese modelo.
- Propagar explícitamente fallos HTTP y de conexión. Informar como errores
  explícitos una respuesta de sesión inválida, JSON consolidado inválido,
  consolidado ausente o duplicado, error de validación y timeout. No aplicar
  reintentos automáticos ni devolver valores alternativos.
- El cliente no escribe JSON a disco. El backend conserva el nombre base del
  Excel y guarda el consolidado como `<documento>.json` y cada hoja como
  `<documento>(<hoja>).json`.

## Algoritmo en pseudocódigo

```text
validar configuración de URL y contraseña
abrir AsyncClient con auth=("opencode", contraseña)
crear sesión con POST /api/session y {"agent": nombre_agente}
validar y guardar data.id de la respuesta
enviar {"text": entrada} con POST /api/session/{id}/prompt
establecer deadline = ahora + 300 segundos

mientras no se haya recibido el marcador y no venza el deadline:
    leer todas las páginas de GET /api/session/{id}/message
        filtrar type=assistant y leer data[].content[] de tipo text
        si el texto es el marcador exacto:
            registrar que terminó
        si el texto es JSON:
            decodificarlo
            si contiene pendientes_confirmar en la raíz:
                registrar el candidato consolidado
    si no terminó:
        esperar hasta 0.5 segundos, sin superar el deadline

exigir un único consolidado y el marcador
validar el consolidado con SalidaAgente
devolver el modelo validado
```

## Casos límite y riesgos

- Los JSON por hoja también pueden contener `pendientes_confirmar`; se
  distinguen del consolidado por los campos `documento.hoja` y
  `documento.modulo`.
- Un marcador sin consolidado, varios consolidados o un consolidado que no
  valida son errores, no resultados parciales.
- El timeout limita el flujo completo de espera, no cada sondeo por separado.
- Las pruebas deben simular el tiempo para verificar el timeout sin esperar
  cinco minutos reales.
- Los errores HTTP de autenticación no deben exponer encabezados ni contraseña.
- No se llama al servidor opencode ni a modelos durante las pruebas.

## Estrategia de pruebas

- Primero crear pruebas enfocadas con `httpx.MockTransport` y ejecutarlas para
  confirmar que fallan antes de implementar.
- Probar en configuración: lectura de URL y secreto desde un archivo temporal,
  ausencia de valores y que `repr` no revele la contraseña (RF-1, RNF-1).
- Probar el orden de creación de sesión, envío de prompt y consultas GET,
  incluyendo credenciales Basic con usuario `opencode` (RF-1–RF-4, RNF-2).
- Probar varios JSON por hoja que incluyen `pendientes_confirmar`, un único
  consolidado, selección por ausencia de `documento.hoja` y
  `documento.modulo`, recepción del marcador y validación Pydantic (RF-4,
  RF-5).
- Probar identificador faltante, HTTP 401/errores de transporte, JSON
  consolidado inválido, cero o varios consolidados, esquema inválido y timeout
  simulado (RF-6).
- Ejecutar las pruebas enfocadas:
  `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "opencode"`.
- Ejecutar la suite completa:
  `uv run --no-sync python -m pytest`.
- Revisar `git diff --check` y confirmar que `.env` sigue ignorado y no
  versionado (RNF-1).

## Riesgos y decisiones técnicas

- El contrato OpenAPI local confirma que la creación y la lectura de mensajes
  usan un envoltorio `data`; las pruebas fijarán esa forma sin depender del
  servidor real.
- Se conserva la salida de `SalidaAgente` para mantener sus campos extra y no
  introducir un segundo esquema.
- El cliente devuelve el modelo Pydantic validado; el backend decide su
  persistencia y el nombre de los archivos.
- No se cambia el flujo aprobado, los agentes, el esquema Pydantic, el entorno
  virtual ni las dependencias.
