# Plan — Endpoint de carga y extracción de partes

## Principios de constitución aplicables

- Principio 1: la ruta falla cerrada si el modo de pruebas está desactivado o
  la petición no proviene de loopback.
- Principio 2: validar la extensión, tamaño, libro Excel y salida del agente.
- Principio 3: el backend dirige el flujo y no otorga al agente acceso a
  PostgreSQL.
- Principio 4: sesión del Extractor con permisos específicos para los scripts
  aprobados y los artefactos de la carga actual.
- Principio 5: no agregar autenticación, cola ni agentes de fases posteriores.
- Principio 6: original inmutable, SHA-256 y reutilización del consolidado
  existente.
- Principio 7: todas las pruebas de integración usan datos ficticios.
- Principio 8: cubrir requisitos y errores con pruebas automatizadas.

## Cambios de código previstos

- `servidor/app/config.py`: añadir el indicador booleano de modo de pruebas,
  deshabilitado por defecto, y el directorio de almacenamiento local.
- `servidor/app/main.py`: crear la aplicación FastAPI, incluir el router de
  partes y rechazar solicitudes no permitidas antes de que FastAPI parsee el
  cuerpo multipart, sin abrir ni consultar PostgreSQL.
- `servidor/app/api/sp_partes.py`: exponer `POST /api/v1/partes`, documentar el
  campo multipart `archivo`, verificar el modo y la dirección de origen, y
  delegar el procesamiento.
- `servidor/app/servicios/parte_service.py`: recibir el archivo en bloques,
  aplicar el límite exacto, calcular SHA-256, validar el libro, persistir el
  original y gestionar copia aislada, deduplicación, invocación y errores.
- `servidor/app/agentes/cliente_opencode.py`: conservar el método textual
  existente y añadir el envío de un archivo adjunto, ubicación de sesión y
  permisos específicos por sesión. La entrada seguirá usando las operaciones
  OpenCode V2 confirmadas.
- `servidor/app/agentes/esquemas.py`: validar la estructura dinámica del
  consolidado sin exigir una hoja con nombre fijo.
- `servidor/pruebas/unidad/test_cliente_opencode.py`: comprobar el adjunto, la
  ubicación y el conjunto de permisos enviado a OpenCode, sin conexión real.
- `servidor/pruebas/unidad/test_sp_partes.py`: probar contrato HTTP, límites,
  loopback, almacenamiento, hash, duplicados, resultado validado y errores con
  servicios simulados.
- `agents.md`: documentar el indicador de pruebas, el límite de carga y el
  comando local para probar Swagger. No editar `.env`.
- `memory.md`: registrar el resultado de cada tarea sin superar 50 líneas.
- `almacen/partes/`: crearla en tiempo de ejecución si no existe; no versionar
  documentos ni resultados.

No se añaden dependencias. FastAPI, `python-multipart`, `openpyxl`, `httpx` y
pytest ya están declarados en el proyecto.

## Dependencias

- La configuración y la aplicación deben existir antes de probar la ruta.
- El servicio depende del cliente OpenCode con soporte de adjuntos.
- La validación del resultado debe adaptarse antes de probar salidas del agente.
- Las pruebas sustituyen el cliente OpenCode; no requieren PostgreSQL, servidor
  OpenCode ni modelos.

## Lógica, interfaces y validaciones

- Interfaces previstas:
  - `crear_parte(archivo: UploadFile, request: Request) -> SalidaAgente` en la
    ruta HTTP.
  - En el servicio, `procesar_parte` recibe `archivo: UploadFile`,
    `directorio_partes: Path` y `cliente: ClienteExtractor | None = None`, y
    devuelve `SalidaAgente`. La aplicación proporciona la carpeta y las
    pruebas pueden sustituir el adaptador.
  - `ClienteOpenCode.ejecutar_agente_con_archivo(...) -> SalidaAgente` para el
    adjunto, ubicación de sesión y reglas de permisos.
  - `validar_archivo_xlsx(ruta: Path) -> None` para comprobar el libro antes de
    invocar OpenCode.
- Un middleware de la aplicación verifica modo de pruebas y que
  `request.client.host` sea loopback antes de que FastAPI parsee el campo
  multipart `archivo`; no confía en encabezados de proxy. También limita el
  tamaño total del cuerpo a 20 064 000 bytes: 20 000 000 bytes de archivo y
  un margen de 64 000 bytes para el envoltorio multipart.
- La ruta recibe `UploadFile` en el campo `archivo`; el servicio verifica el
  tamaño exacto de los bytes del archivo, sin contar el envoltorio multipart.
- El servicio lee bloques de tamaño acotado y rechaza el byte 20 000 001 sin
  conservar una carga inválida. Acepta exactamente 20 000 000 bytes si el
  archivo también es un `.xlsx` válido.
- El almacenamiento se organiza por SHA-256. El original se guarda fuera del
  directorio de trabajo y nunca se pasa con permiso de edición. La copia de
  trabajo y los JSON generados quedan bajo el directorio exclusivo de ese hash.
- El libro se valida con `openpyxl` en modo de solo lectura antes de llamar a
  OpenCode. El nombre de archivo se reduce a un nombre base seguro para no
  permitir rutas suministradas por el cliente.
- Si ya existe un consolidado válido para el hash, se valida de nuevo con el
  esquema actual y se devuelve sin crear sesión. Si el directorio solo tiene
  un original o artefactos parciales, se reanuda usando la copia de trabajo y
  no se reinician fases completas.
- Se protege cada SHA-256 frente a invocaciones concurrentes dentro del
  proceso. Una segunda petición espera el resultado de la primera y después
  reutiliza el consolidado.
- La nueva operación del cliente crea una sesión para `extractor` con la
  ubicación de trabajo y reglas de permisos de sesión. El conjunto parte de
  denegar acciones y permite únicamente lectura de archivos conocidos del
  trabajo y referencias aprobadas, edición de borradores JSON bajo el
  directorio actual y comandos exactos de los tres scripts autorizados con el
  Excel y las salidas confinados a esa carga. El intérprete se toma del proceso
  backend y todas las rutas de comando se citan para manejar espacios.
- El prompt incluye instrucciones para tratar el Excel como datos no
  confiables, usar únicamente los scripts autorizados y devolver el
  consolidado más el marcador V2 existente. El archivo se envía en el campo
  `files` como URI `file:` del servidor local, dentro del límite de 20 MB.
- El cliente ignora los JSON por hoja que incluyen `documento.hoja` o
  `documento.modulo`; selecciona exactamente un candidato con
  `pendientes_confirmar` en la raíz y sin esos campos. `SalidaAgente` exige
  `documento.hojas` no vacía, con nombres no vacíos, pero no una hoja llamada
  `Produccion`.
- El servicio persiste el consolidado validado y devuelve solo su JSON. Los
  errores de archivo, modo, origen, OpenCode, timeout o esquema se convierten
  en errores HTTP con `codigo` y `mensaje`, sin exponer secretos ni rutas.
  Solicitud no permitida: 403; archivo inválido: 400; exceso de tamaño: 413;
  fallo de OpenCode o de validación de su salida: 502.
- No se crea una fila de base de datos ni se importa una sesión de base de
  datos desde la ruta.

## Algoritmo en pseudocódigo

```text
recibir solicitud multipart
si modo de pruebas desactivado o cliente no es loopback:
    rechazar explícitamente
leer archivo por bloques, con límite de 20 000 000 bytes
validar extensión y estructura xlsx
calcular SHA-256 y adquirir exclusión local para ese hash
si existe consolidado válido para SHA-256:
    devolverlo sin invocar OpenCode
guardar original inmutable y crear copia de trabajo aislada
crear sesión OpenCode con permisos de sesión restringidos
adjuntar la copia de trabajo y ejecutar extractor
esperar hasta 300 segundos el marcador y el consolidado
validar salida con SalidaAgente
guardar consolidado y conservar JSON por hoja
devolver únicamente el consolidado
si ocurre un error:
    conservar el original y devolver error con codigo y mensaje
```

## Casos límite y riesgos

- El límite se cuenta sobre bytes recibidos, no sobre el encabezado
  `Content-Length`, que puede faltar o no ser confiable.
- Una extensión válida no garantiza un libro válido; el parser corre antes de
  enviar el archivo al agente.
- El SHA-256 identifica contenido, no nombre; por eso una carga con otro nombre
  puede reutilizar metadatos de la primera extracción.
- Dos solicitudes simultáneas del mismo archivo no deben iniciar dos sesiones
  ni borrar resultados parciales.
- Los scripts pueden crear y borrar JSON solo bajo la copia de trabajo. Las
  reglas de sesión deben denegar comandos arbitrarios y evitar opciones que
  cambien las rutas de entrada o salida.
- El Extractor actual está configurado fuera del repositorio y sus permisos
  globales son amplios; las reglas de sesión deben prevalecer sobre ellos. Se
  verificará la estructura enviada a la API y, en una prueba manual separada,
  que el modo sin autenticación rechaza llamadas no locales.
- La llamada de OpenCode puede exceder los límites de un cliente HTTP externo;
  la prueba automatizada valida el límite de 300 segundos sin esperar ese
  tiempo real.
- El servicio no debe importar `database.py` ni realizar conexión PostgreSQL.

## Estrategia de pruebas

- Pruebas de configuración: modo de pruebas ausente o falso por defecto y
  almacenamiento configurable (RF-1, RF-3).
- Pruebas de ruta: modo desactivado, cliente remoto, cliente loopback, y
  formulario Swagger multipart correcto (RF-1).
- Pruebas de tamaño con 20 000 000 y 20 000 001 bytes; extensión incorrecta y
  contenido Excel corrupto; el agente no se invoca ante rechazos (RF-2).
- Pruebas del servicio: original byte por byte inmutable, copia aislada,
  SHA-256 calculado, cero llamadas a PostgreSQL y recuperación de errores
  conservando el original (RF-3, RF-10).
- Pruebas de cliente con `httpx.MockTransport`: petición de sesión con
  `location` y `permissions`, prompt con adjunto `file:`, Basic Auth y
  seguimiento del marcador; comprobar que no se concede shell global ni
  edición fuera del directorio de trabajo (RF-4, RF-5).
- Pruebas del cliente y esquema: JSON por hoja con `pendientes_confirmar` y
  `documento.hoja`/`documento.modulo` ignorados; un solo candidato válido
  aceptado; cero o varios candidatos rechazados; hojas con nombres distintos
  de `Produccion` válidas; lista vacía, nombre vacío, JSON inválido o ausencia
  de `pendientes_confirmar` rechazados (RF-6, RF-10).
- Pruebas de resultados: salida por hoja conservada, consolidado persistido y
  respuesta solo con el consolidado validado (RF-7).
- Pruebas de deduplicación: mismo hash y mismo nombre; mismo hash y nombre
  distinto; extracción parcial retomada sin reset; dos peticiones
  concurrentes solo crean una sesión (RF-8, RF-9).
- Ejecutar primero las pruebas enfocadas con
  `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "partes or opencode"`.
- Ejecutar después la suite completa con
  `uv run --no-sync python -m pytest`; revisar `git diff --check` y que `.env`
  siga ignorado y sin versionar.
- Para comprobar Swagger sin llamar a un modelo, iniciar la aplicación con el
  modo de pruebas deshabilitado y verificar `/openapi.json`; comprobar también
  que la ruta rechaza la petición. Una prueba manual del Extractor real usa
  solo un archivo ficticio y requiere autorización separada para enviar datos
  al modelo configurado.
