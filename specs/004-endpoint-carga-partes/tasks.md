# Tareas — Endpoint de carga y extracción de partes

## Dependencias

- T1 no tiene dependencias.
- T2 depende de T1 porque reutiliza el flujo de sesión, polling y validación
  del cliente OpenCode.
- T3 no tiene dependencias; prepara y prueba el almacenamiento de forma
  independiente.
- T4 depende de T1, T2 y T3 para integrar el cliente con la persistencia.
- T5 depende de T4 para exponer el flujo completo mediante FastAPI.

## T1 — Distinguiendo el consolidado de los JSON por hoja
Estado: completada
Duración objetivo: 20–30 minutos
Requisitos: RF-6, RF-10

### Descripción

Actualizar la selección del resultado y el esquema mínimo para aceptar las
hojas reales del Extractor. Los JSON por hoja también tienen
`pendientes_confirmar`, por lo que deben excluirse mediante
`documento.hoja` y `documento.modulo`.

### Archivos y cambios

- Modificar `servidor/app/agentes/cliente_opencode.py` para aceptar como
  consolidado únicamente el candidato sin `documento.hoja` ni
  `documento.modulo`, exigiendo exactamente uno.
- Modificar `servidor/app/agentes/esquemas.py` para exigir una lista no vacía
  de hojas con nombres no vacíos y `pendientes_confirmar` en la raíz, sin
  exigir una hoja llamada `Produccion`.
- Modificar `servidor/pruebas/unidad/test_cliente_opencode.py` y las pruebas
  existentes del esquema.

### Validaciones y casos límite

- Probar primero los casos de JSON por hoja con `pendientes_confirmar` y
  confirmar que fallan antes de implementar el cambio.
- Ignorar JSON por hoja con ambos campos y devolver solo el consolidado.
- Rechazar cero o varios candidatos, JSON malformado, lista de hojas vacía,
  nombre vacío y `pendientes_confirmar` ausente o inválido.
- Aceptar hojas con nombres distintos de `Produccion`.

### Criterios de aceptación

- La prueba enfocada pasa con
  `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "cliente_opencode or esquemas"`.
- La suite completa pasa con `uv run --no-sync python -m pytest`.
- No se cambia el contrato de autenticación ni el timeout existentes.

## T2 — Enviando el archivo con permisos de sesión restringidos
Estado: completada
Duración objetivo: 20–30 minutos
Requisitos: RF-4, RF-5
Dependencias: T1

### Descripción

Extender el adaptador OpenCode V2 para adjuntar la copia de trabajo del Excel y
crear una sesión ubicada en su carpeta, con reglas que limiten las operaciones
del Extractor.

### Archivos y cambios

- Modificar `servidor/app/agentes/cliente_opencode.py` para añadir la operación
  de ejecución con archivo, ubicación de sesión y reglas de permisos.
- Modificar `servidor/pruebas/unidad/test_cliente_opencode.py` para verificar
  la creación de sesión, el adjunto y la restricción de permisos.

### Validaciones y casos límite

- Crear una sesión V2 con agente `extractor`, ubicación del directorio de
  trabajo y permisos de sesión aplicados después de las reglas globales.
- Adjuntar el archivo mediante un URI `file:` local y conservar Basic Auth
  `("opencode", password)`.
- Ejecutar los scripts con el intérprete activo del backend y citar sus rutas
  para que los espacios en la ruta no alteren el comando.
- Denegar acciones por defecto; permitir solo lectura necesaria, edición de
  borradores JSON bajo el directorio de trabajo y comandos de los tres scripts
  autorizados con argumentos confinados a esa carga.
- No habilitar shell arbitrario, edición del original, acceso a archivos ajenos
  ni acceso a PostgreSQL.
- Confirmar que el método textual existente sigue funcionando.

### Criterios de aceptación

- Las pruebas enfocadas usan `httpx.MockTransport` y verifican los cuerpos
  JSON exactos, sin contactar el servidor real.
- La prueba enfocada pasa con
  `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "cliente_opencode"`.
- La suite completa pasa con `uv run --no-sync python -m pytest`.

## T3 — Conservando cargas aisladas por SHA-256
Estado: completada
Duración objetivo: 20–30 minutos
Requisitos: RF-2, RF-3

### Descripción

Implementar el almacenamiento local del original y su copia de trabajo,
validando tamaño, extensión y estructura del libro antes de llamar al agente.

### Archivos y cambios

- Crear `servidor/app/servicios/parte_service.py` con funciones de recepción,
  validación y preparación de una carga.
- Crear `servidor/pruebas/unidad/test_sp_partes.py` con pruebas aisladas del
  almacenamiento y la validación.
- No importar `database.py` ni crear registros PostgreSQL.

### Validaciones y casos límite

- Leer la carga por bloques y contar bytes reales, sin confiar en
  `Content-Length`.
- Aceptar hasta 20 000 000 bytes inclusive y rechazar 20 000 001 bytes.
- Rechazar extensión distinta de `.xlsx` y contenido que `openpyxl` no pueda
  abrir como libro.
- Calcular SHA-256 sobre los bytes recibidos; conservar exactamente esos bytes
  en el original y crear una copia de trabajo aislada.
- Reducir el nombre recibido a un nombre base seguro; ninguna ruta suministrada
  por el cliente puede salir del almacenamiento autorizado.
- Ante un fallo de validación, no invocar al agente ni dejar una carga parcial
  como resultado exitoso.

### Criterios de aceptación

- Las pruebas comprueban el límite exacto, hash, igualdad byte por byte y
  separación entre original y copia de trabajo.
- La prueba enfocada pasa con
  `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "recibir_archivo"`.
- La suite completa pasa con `uv run --no-sync python -m pytest`.

## T4 — Reanudando y deduplicando la extracción
Estado: completada
Duración objetivo: 20–30 minutos
Requisitos: RF-4, RF-7, RF-8, RF-9, RF-10
Dependencias: T1, T2 y T3

### Descripción

Integrar la preparación de la carga con el cliente OpenCode, guardar el
consolidado validado, reutilizar resultados completos y reanudar cargas
parciales sin duplicar hojas completadas.

### Archivos y cambios

- Modificar `servidor/app/servicios/parte_service.py` para orquestar la carga,
  el cliente y la persistencia de resultados.
- Modificar `servidor/pruebas/unidad/test_sp_partes.py` para cubrir éxito,
  deduplicación, reintento, concurrencia y fallos del agente.

### Validaciones y casos límite

- Guardar el original antes de la invocación; no sobrescribirlo al reintentar.
- Si existe un consolidado almacenado y válido para el SHA-256, devolverlo sin
  crear sesión; un nombre de carga nuevo no altera los metadatos existentes.
- Si solo existen artefactos parciales, reusar la copia de trabajo y no
  reiniciar ni duplicar resultados por hoja ya completados.
- Persistir el consolidado devuelto y conservar JSON por hoja generados en el
  directorio de trabajo.
- Serializar cargas simultáneas del mismo SHA-256 dentro del proceso para
  iniciar como máximo una sesión.
- Traducir errores de OpenCode, timeout o validación en fallos explícitos; el
  original permanece disponible.

### Criterios de aceptación

- Pruebas demuestran que un hash repetido exitoso no invoca al cliente y que
  una carga parcial se reanuda sin alterar el original.
- La prueba enfocada pasa con
  `uv run --no-sync python -m pytest servidor/pruebas/unidad/test_sp_partes.py`.
- La suite completa pasa con `uv run --no-sync python -m pytest`.

## T5 — Exponiendo la carga local en Swagger
Estado: completada
Duración objetivo: 20–30 minutos
Requisitos: RF-1, RF-2, RF-10, RNF-1, RNF-4
Dependencias: T4

### Descripción

Crear la aplicación FastAPI y publicar el endpoint de carga sin autenticación
solo en modo de pruebas explícito y desde loopback, documentando el contrato
multipart en Swagger.

### Archivos y cambios

- Modificar `servidor/app/config.py` para añadir el indicador booleano de
  pruebas, deshabilitado por defecto, y la ubicación del almacenamiento.
- Crear `servidor/app/main.py` para construir la aplicación e incluir el
  router, sin importar la capa de PostgreSQL.
- Crear `servidor/app/api/sp_partes.py` para exponer
  `POST /api/v1/partes` con el campo multipart `archivo`.
- Crear middleware que rechace modo desactivado o cliente no loopback antes de
  que FastAPI parsee la carga; limitar también el tamaño total del cuerpo con
  margen acotado para multipart.
- Modificar `agents.md` para documentar el modo y la prueba local. No editar
  `.env`.
- Actualizar `memory.md` al completar la tarea.

### Validaciones y casos límite

- Por defecto, la ruta rechaza la petición; habilitada, acepta solo loopback.
- No confiar en `X-Forwarded-For` ni otros encabezados del cliente.
- Verificar que Swagger publica el campo `archivo` y la respuesta consolidada.
- Responder con JSON común `codigo`/`mensaje` para rechazos; usar 403 para
  modo/origen, 400 para archivo inválido, 413 para tamaño y 502 para errores
  del agente.
- El middleware debe rechazar antes de consumir el cuerpo cuando el modo está
  apagado o el cliente es remoto.
- Nunca conectar a PostgreSQL ni invocar un modelo en las pruebas.

### Criterios de aceptación

- Pruebas ASGI confirman la ruta multipart, el rechazo temprano y el resultado
  simulado sin servidor real.
- Las pruebas enfocadas pasan con:

  ```bash
  uv run --no-sync python -m pytest servidor/pruebas/unidad/test_sp_partes.py servidor/pruebas/unidad/test_config_y_estados.py
  ```
- La suite completa pasa con `uv run --no-sync python -m pytest`.
- `git diff --check` pasa y `.env` continúa ignorado y sin versionar.
