# Spec 003 — Cliente OpenCode V2
Estado: borrador

## Contexto y objetivo

El backend necesita enviar la entrada de un agente a OpenCode y recibir su
resultado estructurado para continuar el flujo de trabajo. La interacción debe
usar el protocolo V2 y distinguir el resultado JSON de la señal que indica que
el agente terminó.

## Usuarios

- Backend del prototipo, que entrega la entrada y consume el resultado del
  agente.

## Definiciones

- JSON por hoja: mensaje JSON con los datos de una hoja y una sola clave de
  módulo. Si el mismo módulo aparece en más de una hoja, la clave usa el
  formato `<modulo>__<hoja>`.
- JSON consolidado: mensaje que reúne todos los módulos del documento, incluye
  `version_skill` y la clave raíz global `pendientes_confirmar`, y cuyo objeto
  `documento` no contiene los campos `hoja` ni `modulo`.
- Marcador de fin: mensaje separado del agente cuyo contenido exacto es
  `informacion extraida`.

## Historias de usuario

- HU-1. Como backend, quiero enviar una entrada a un agente y recibir su
  resultado JSON consolidado para continuar el procesamiento del parte.
- HU-2. Como mantenedor, quiero que la integración indique claramente errores
  de conexión, autenticación, respuesta o espera para no procesar resultados
  incompletos.

## Principios de constitucion aplicables

- Principio 1: la contraseña se mantiene fuera del código y no se expone.
- Principio 4: el agente recibe una entrada y devuelve datos estructurados.
- Principio 5: la integración se limita al flujo solicitado.
- Principio 6: los fallos se hacen visibles; no se aceptan resultados dudosos.
- Principio 8: el comportamiento se cubre con pruebas automatizadas.

## Requisitos funcionales

- RF-1: CUANDO el backend solicite ejecutar un agente, EL SISTEMA se autentica
  con el servidor configurado usando la identidad `opencode` y la contraseña
  configurada, sin incluir la contraseña en mensajes de error.
- RF-2: CUANDO se inicia una ejecución, EL SISTEMA crea una sesión V2 y obtiene
  su identificador antes de enviar la entrada.
- RF-3: CUANDO existe una sesión, EL SISTEMA envía a ella el agente solicitado
  y la entrada del backend mediante la operación V2 de prompt.
- RF-4: CUANDO el prompt fue enviado, EL SISTEMA consulta los mensajes de esa
  sesión cada 0.5 segundos hasta recibir el marcador de fin en un mensaje
  separado, posterior a los mensajes JSON; la espera termina como máximo
  5 minutos (300 segundos) después del envío del prompt.
- RF-5: CUANDO recibe los mensajes JSON, EL SISTEMA identifica el consolidado
  por la presencia de la clave raíz `pendientes_confirmar` y la ausencia de
  `hoja` y `modulo` en `documento`; ignora como candidatos los JSON por hoja
  que contienen esos dos campos, valida únicamente el candidato consolidado
  con `SalidaAgente` y devuelve el objeto decodificado sin incluir los JSON
  por hoja ni el marcador.
- RF-6: SI la sesión no incluye identificador, la autenticación falla, ocurre
  un error HTTP o de conexión, falta el JSON consolidado, hay más de un
  candidato a consolidado, este no es JSON válido o no cumple el esquema, o no
  se recibe el marcador en 5 minutos, ENTONCES EL SISTEMA comunica el fallo
  explícitamente y no devuelve un resultado exitoso.

## Requisitos no funcionales

- RNF-1: La URL y la contraseña se obtienen de la configuración local; ningún
  secreto se añade a archivos versionados ni a registros.
- RNF-2: El cliente usa exclusivamente las operaciones del flujo V2 de
  creación de sesión, envío del prompt y lectura de mensajes.

## Casos límite

- El mensaje `informacion extraida` es una señal de control separada, no parte
  de ningún JSON.
- Los JSON por hoja pueden incluir `pendientes_confirmar`; no se devuelven ni
  se validan con `SalidaAgente` cuando contienen `documento.hoja` y
  `documento.modulo`. Solo se valida el único candidato consolidado.
- Si llega el marcador sin un JSON consolidado válido, o llegan varios
  candidatos a consolidado, la ejecución falla.
- Si el servidor no responde antes del límite de 5 minutos, la ejecución falla
  con un error de espera.

## Salidas fuera del cliente

- El agente produce la metadata del tipo de documento y fecha con su fuente
  (`celda`, `nombre_archivo` o `no adjuntada`), los resultados por hoja, el
  consolidado, las hojas omitidas o con error y sus motivos, y el total de
  pendientes.
- El backend, no el cliente ni el agente, guarda junto al Excel el JSON de cada
  hoja como `<documento>(<hoja>).json` y el consolidado como
  `<documento>.json`, usando el nombre base del Excel recibido.

## Fuera de alcance

- Crear agentes, cambiar sus instrucciones o implementar el resto del flujo de
  procesamiento.
- Reintentos automáticos, almacenamiento de sesiones o cambios al archivo
  local de configuración.

## Criterios de finalización

- El flujo crea una sesión, envía el prompt y lee sus mensajes usando V2.
- Solo devuelve el JSON consolidado validado con `SalidaAgente` tras recibir
  el marcador separado; ignora JSON por hoja aunque también incluyan
  `pendientes_confirmar`.
- Los errores HTTP, de conexión, autenticación, formato y timeout no se
  convierten en resultados exitosos.
- Las pruebas verifican el flujo correcto, autenticación, selección y
  validación del consolidado, JSON inválido, ausencia del marcador y timeout
  sin requerir un servidor real.
- Ninguna contraseña se añade al repositorio ni aparece en los resultados de
  pruebas.

## Dudas abiertas

- Ninguna para este borrador; pendiente de aprobación.
