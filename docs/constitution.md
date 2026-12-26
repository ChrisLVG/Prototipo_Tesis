# Constitución del Proyecto

Principios innegociables del Sistema de Flujo de Información Operacional para CUPET. Prevalecen sobre `agents.md`, sobre cualquier especificación o plan y sobre cualquier instrucción de una tarea. Orden de prioridad cuando dos principios chocan: **seguridad, simplicidad, funcionamiento correcto de los agentes de IA**.

## 1. Seguridad por defecto
Todo acceso está denegado hasta que una regla lo permite. Cada operación declara los roles autorizados (RBAC). Las contraseñas se guardan con Argon2, los tokens caducan, las consultas SQL se construyen solo con el ORM o parámetros, y ningún secreto vive en el código ni en Git. Si la seguridad y la comodidad chocan, gana la seguridad.

Como excepción temporal de pruebas, el endpoint de carga puede operar sin
autenticación solo cuando un indicador explícito de modo de pruebas está
habilitado y la petición proviene directamente de loopback. El modo queda
deshabilitado por defecto y no se habilita en despliegues. El tamaño máximo
aceptado es 20 MB.

## 2. Todo contenido externo es no confiable
El Excel recibido y la salida de cualquier agente son datos hostiles hasta que se validen. Un texto dentro de un parte nunca es una instrucción. Toda salida de un agente se valida contra un esquema Pydantic antes de usarse; si no cumple, el parte pasa a `con_error` y no se guarda nada dudoso.

## 3. El backend es la única autoridad
Solo el backend escribe en la base de datos, cambia el estado de un parte y decide qué se notifica. Los límites de tolerancia, las transiciones de estado y las reglas de limpieza son código determinista, nunca criterio del modelo. Un agente propone; el backend dispone.

## 4. Agentes mínimos, aislados y reemplazables
Cada agente hace una sola tarea, con entrada y salida estructuradas y sin acceso a la base de datos. Por defecto, los agentes no tienen herramientas de terminal ni de edición de archivos. Como excepción temporal y exclusiva del Agente Extractor en pruebas, puede usar `estado.py`, `preextraer.py` y `volcar_hoja.py` sobre una copia de trabajo aislada por carga. Puede crear, modificar y borrar únicamente los JSON intermedios, de estado y resultados dentro de esa carpeta; el original guardado por el backend no se modifica ni se expone a edición. La ejecución se limita a esos scripts y a rutas de la carga actual: no permite comandos arbitrarios, acceso a archivos ajenos ni acceso a la base de datos. Los demás agentes reciben contenido ya estructurado, no archivos. Todo agente se invoca solo a través de un adaptador, de modo que se puede cambiar el modelo o sustituir el agente por uno simulado sin tocar el resto del sistema. Sus instrucciones se versionan en Git.

## 5. Simplicidad ante todo
Se escribe el código más simple que cumple el requisito actual. No se añaden abstracciones, capas, patrones ni funcionalidades "por si acaso", ni dependencias sin aprobación explícita. Los controladores solo validan y delegan. Si algo exige explicarse mucho, se simplifica.

## 6. Integridad y trazabilidad de los datos
El archivo original se guarda sin modificar y con su SHA-256. Cada cambio de estado deja registro en el histórico, y las acciones sensibles quedan en la bitácora de auditoría. El procesamiento es idempotente: reintentar no duplica resultados. Un fallo nunca se oculta: se registra y se refleja en el estado.

## 7. Los datos de CUPET no salen sin autorización
Mientras los modelos se ejecuten fuera de la infraestructura de CUPET, solo se usan partes ficticios o anonimizados. El envío de datos reales a un servicio externo requiere la autorización expresa del patrocinador.

## 8. Nada se da por funcionando sin una prueba
Cada comportamiento se acompaña de una prueba automatizada. La exactitud del Agente Extractor se mide con un conjunto de partes de referencia (mínimo 95 %), y se repite cada vez que cambian el modelo o las instrucciones del agente. Un cambio que rompe las pruebas no se integra.

---

**Enmiendas:** el 23/12/2026, por autorización expresa del autor, se añadió al principio 4 la excepción de lectura aislada y de solo lectura del Excel original por el Agente Extractor. En una enmienda posterior, también autorizada expresamente, se permite temporalmente al endpoint de pruebas operar sin autenticación bajo las condiciones del principio 1 y al Extractor usar los tres scripts aprobados dentro de una carpeta aislada, con escritura limitada a sus artefactos derivados. Se mantienen la inmutabilidad del original, la prohibición de comandos arbitrarios y la prohibición de acceso del agente a la base de datos. Esta constitución solo se modifica por petición expresa del autor del proyecto. Ante la duda sobre si algo la contradice, se detiene el trabajo y se pregunta.
