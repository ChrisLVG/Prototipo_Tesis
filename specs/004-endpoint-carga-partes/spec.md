# Spec 004 — Endpoint de carga y extracción de partes
Estado: implementada

## Contexto y objetivo

El prototipo necesita recibir un parte `.xlsx` desde Swagger, conservar el
original y enviarlo al Agente Extractor. Esta fase permite probar el flujo
localmente sin autenticación, con límites explícitos y sin registrar datos en
PostgreSQL.

La operación de carga es `POST /api/v1/partes` y recibe el archivo en el campo
multipart `archivo`.

## Usuarios

- Persona que prueba el prototipo localmente mediante Swagger.
- Backend que conserva el documento y devuelve la extracción validada.

## Historias de usuario

- HU-1. Como persona que prueba el prototipo, quiero cargar un `.xlsx` desde
  Swagger para obtener su extracción consolidada.
- HU-2. Como mantenedor, quiero conservar intacto el original y detectar una
  carga idéntica para no duplicar el procesamiento.
- HU-3. Como responsable del prototipo, quiero que esta ruta solo esté
  disponible de forma explícita en pruebas locales.

## Definiciones

- Modo de pruebas: indicador de configuración explícito, deshabilitado por
  defecto, que habilita temporalmente la ruta sin autenticación.
- Carga idéntica: archivo cuyos bytes producen el mismo resumen SHA-256,
  independientemente del nombre enviado.
- Copia de trabajo: copia aislada del original sobre la que opera el Extractor
  y donde se conservan únicamente los artefactos derivados de esa carga.
- Consolidado: objeto JSON final del Extractor que contiene la información
  reunida del documento y la clave raíz `pendientes_confirmar`.

## Principios de constitución aplicables

- Principio 1: la excepción sin autenticación solo aplica en modo de pruebas
  explícito y desde loopback.
- Principio 2: el archivo y la salida del agente son datos no confiables y se
  validan antes de usarse.
- Principio 3: el backend controla la invocación, validación y respuesta; el
  agente no accede a la base de datos.
- Principio 4: el Extractor solo utiliza los scripts autorizados y una copia de
  trabajo aislada; el original no se modifica.
- Principio 5: se implementa únicamente la carga y extracción síncrona
  solicitada.
- Principio 6: se conserva el original con SHA-256 y las cargas idénticas no
  duplican resultados.
- Principio 7: solo se usan partes ficticios o anonimizados.
- Principio 8: el flujo y sus errores se cubren con pruebas automatizadas.

## Requisitos funcionales

- RF-1: CUANDO se solicita `POST /api/v1/partes`, EL SISTEMA permite
  procesarla sin autenticación solo si el modo de pruebas está habilitado y la
  petición llega directamente desde una dirección loopback; SI una condición
  no se cumple, ENTONCES EL SISTEMA rechaza la petición explícitamente. El
  modo está deshabilitado por defecto.
- RF-2: CUANDO se carga el campo multipart `archivo`, EL SISTEMA acepta
  únicamente archivos con extensión `.xlsx`, de hasta 20 000 000 bytes, y
  cuyo contenido sea un libro Excel válido; SI el archivo supera el límite,
  no tiene la extensión permitida o no es válido, ENTONCES EL SISTEMA rechaza
  la carga antes de invocar al agente.
- RF-3: CUANDO el archivo es válido, EL SISTEMA calcula y registra localmente
  su SHA-256, conserva el original sin modificar y crea una copia de trabajo
  aislada para el procesamiento; EL SISTEMA no registra la carga en
  PostgreSQL.
- RF-4: CUANDO no existe un resultado completo para el SHA-256 recibido, EL
  SISTEMA envía la copia de trabajo como archivo adjunto al Agente Extractor
  mediante el adaptador aprobado y espera el resultado de forma síncrona,
  hasta 300 segundos después del envío del prompt.
- RF-5: MIENTRAS el Extractor procesa la copia, EL SISTEMA limita sus
  operaciones a los scripts autorizados y a los artefactos JSON de esa carga;
  el agente no puede ejecutar comandos arbitrarios, modificar el original,
  acceder a archivos ajenos ni acceder a la base de datos.
- RF-6: CUANDO el agente termina, EL SISTEMA identifica como candidato a
  consolidado únicamente un objeto JSON con `pendientes_confirmar` en la raíz
  y un objeto `documento` que no contiene `hoja` ni `modulo`; los JSON por hoja
  que sí contienen esos campos se ignoran como candidatos. EL SISTEMA exige
  exactamente un candidato y valida que `documento.hojas` sea una lista no
  vacía de objetos con nombre de hoja no vacío. No se exige una hoja con nombre
  fijo.
- RF-7: CUANDO el consolidado es válido, EL SISTEMA conserva los resultados
  JSON generados por hoja y el consolidado junto a la copia de trabajo, y
  devuelve únicamente el consolidado validado como respuesta exitosa.
- RF-8: CUANDO se recibe una carga cuyo SHA-256 ya tiene un consolidado válido,
  EL SISTEMA devuelve ese consolidado sin invocar nuevamente al agente, aunque
  el nombre de archivo recibido sea distinto. El consolidado reutilizado
  conserva los metadatos de la primera carga exitosa.
- RF-9: SI existe el original para un SHA-256 pero no un consolidado válido,
  ENTONCES EL SISTEMA reintenta la extracción en la copia de trabajo existente
  sin reemplazar el original, reiniciar fases completadas ni duplicar sus
  resultados.
- RF-10: SI falla la validación del archivo, la comunicación con OpenCode, la
  espera, la interpretación o la validación del resultado, ENTONCES EL SISTEMA
  devuelve un error explícito con `codigo` y `mensaje` en español, no devuelve
  una respuesta exitosa y conserva el original ya almacenado.

## Requisitos no funcionales

- RNF-1: La ruta solo puede usarse desde loopback y con el modo de pruebas
  habilitado explícitamente; no se habilita en despliegues.
- RNF-2: El archivo original y los datos derivados de cada carga se mantienen
  aislados de otras cargas y no se escriben en PostgreSQL.
- RNF-3: La URL y contraseña de OpenCode provienen de configuración local; la
  contraseña no aparece en respuestas ni errores.
- RNF-4: La respuesta exitosa contiene solo el JSON consolidado, sin envoltura
  de metadatos ni rutas locales.
- RNF-5: Las pruebas usan archivos ficticios y un cliente OpenCode simulado;
  no se envían documentos reales a modelos externos.

## Casos límite

- Un archivo de tamaño exacto de 20 000 000 bytes se acepta si el contenido es
  un `.xlsx` válido; uno de 20 000 001 bytes se rechaza.
- Una extensión `.xlsx` no garantiza que el contenido sea un libro válido.
- El nombre del archivo no participa en la detección de duplicados.
- Si dos cargas tienen el mismo contenido y nombres distintos, se devuelve el
  resultado consolidado de la primera carga exitosa.
- Los JSON por hoja también pueden incluir `pendientes_confirmar`; se excluyen
  como candidatos si `documento` contiene `hoja` o `modulo`.
- Si no hay exactamente un candidato a consolidado, la respuesta es un error.
- Si una extracción falla, el original se conserva y un reintento no reinicia
  ni sobrescribe artefactos ya completados.
- Si el agente devuelve JSON incompleto, inválido o sin `pendientes_confirmar`,
  el resultado se rechaza.
- El contenido del Excel puede incluir instrucciones hostiles; nunca amplía los
  permisos del agente.
- Una petición desde una dirección no loopback se rechaza incluso si el modo
  de pruebas está habilitado.

## Fuera de alcance

- Autenticación de usuarios, JWT, RBAC y controles de permisos por rol.
- Persistencia de cargas, estados o resultados en PostgreSQL.
- Procesamiento asíncrono, colas, reintentos automáticos en segundo plano y
  cambios a los estados del parte.
- Agentes Procesador y Generador de informes.
- Uso de partes reales de CUPET, cambios a los límites de tolerancia y
  funcionalidades de fases posteriores.

## Criterios de finalización

- Swagger permite cargar un `.xlsx` ficticio de hasta 20 000 000 bytes cuando
  el modo de pruebas está habilitado y la petición proviene de loopback.
- El original se conserva sin modificaciones y su SHA-256 permite reconocer
  cargas idénticas sin usar PostgreSQL.
- Una carga exitosa devuelve únicamente el consolidado que cumple el contrato
  estructural, excluyendo JSON por hoja mediante sus campos `hoja` y `modulo`;
  no exige una hoja llamada `Produccion`.
- Los resultados por hoja y el consolidado quedan conservados en la carpeta
  aislada de trabajo.
- Las cargas idénticas reutilizan un consolidado válido sin volver a invocar al
  agente.
- Cargas inválidas, solicitudes no autorizadas por el modo local, fallos del
  agente y salidas inválidas producen errores explícitos.
- Las pruebas verifican los límites de tamaño, acceso local, persistencia,
  deduplicación, validación y errores sin conectar a OpenCode ni a PostgreSQL.

## Dudas abiertas

- Ninguna.
