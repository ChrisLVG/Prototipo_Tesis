# Spec 001 — Alineacion de instrucciones y configuracion
Estado: implementada

## Contexto y objetivo

Corregir inconsistencias en la configuracion PostgreSQL y en las instrucciones
de los agentes para que coincidan con el proyecto CUPET y funcionen en sistemas
de archivos sensibles a mayusculas. La correccion no debe instalar dependencias,
alterar el flujo de estados ni adelantar funcionalidades fuera de fase.

## Usuarios

- Mantenedor del prototipo.
- Desarrolladores que ejecutan y validan el backend y sus agentes.

## Historias de usuario

- HU-1. Como desarrollador, quiero que la configuracion predeterminada de la
  base de datos use el controlador declarado por el proyecto para poder
  inicializar la conexion sin agregar paquetes.
- HU-2. Como mantenedor, quiero que las instrucciones de los agentes reflejen
  las rutas, convenciones y contexto reales para evitar fallos por diferencias
  entre plataformas o por texto heredado de plantillas.

## Principios de constitucion aplicables

- Principio 4: las instrucciones de los agentes deben mantenerse versionadas y
  alineadas con su funcion en el proyecto.
- Principio 5: corregir solo las inconsistencias solicitadas, sin agregar
  dependencias ni funcionalidades.
- Principio 8: verificar los comportamientos modificados con pruebas.

## Requisitos funcionales

- RF-1: CUANDO el sistema usa la configuracion predeterminada de PostgreSQL,
  EL SISTEMA selecciona el controlador psycopg2 ya declarado como dependencia
  del proyecto.
- RF-2: CUANDO un agente necesita leer la constitucion, la memoria o las
  instrucciones del proyecto, EL SISTEMA referencia sus ubicaciones y nombres
  con las mayusculas y minusculas que existen en el repositorio.
- RF-3: CUANDO un agente describe el proyecto, EL SISTEMA presenta el prototipo
  CUPET y sus convenciones reales, incluida la estructura de pruebas definida
  por el proyecto, y no conserva contextos de plantillas ajenos.
- RF-4: SI el repositorio no define un punto de entrada ejecutable para la API,
  ENTONCES EL REVISOR informa que la comprobación de ejecución está pendiente y
  no intenta iniciar un servidor con un comando no disponible.
- RF-5: CUANDO OpenCode descubre la skill SDD anidada bajo el directorio
  compatible del proyecto, EL SISTEMA la presenta como una skill disponible.
- RF-6: EL SISTEMA conserva sin cambios el conjunto vigente de transiciones:
  `recibido` a `en_procesamiento`; `en_procesamiento` a `con_error` o
  `pendiente_validacion`; y `pendiente_validacion` a `finalizado` o `con_error`.
- RF-7: EL SISTEMA permite verificar mediante pruebas automatizadas que las
  transiciones vigentes se conservan.

## Requisitos no funcionales

- RNF-1: La correccion no instala paquetes ni modifica el entorno virtual.
- RNF-2: Las rutas y nombres de archivo deben ser correctos en sistemas de
  archivos sensibles a mayusculas y minusculas.
- RNF-3: La modificacion no crea ni aplica migraciones de base de datos.

## Casos limite

- Una ruta que funciona en Windows por ser insensible a mayusculas debe seguir
  resolviendo exactamente en Linux y macOS.
- La skill anidada debe usar el nombre de archivo que OpenCode requiere para
  este formato de descubrimiento.
- El revisor no debe tratar como ejecutable un comando cuyo punto de entrada no
  existe en el repositorio.
- Las pruebas deben detectar cualquier cambio accidental en las transiciones.

## Fuera de alcance

- Insertar o definir los cinco roles; se pospone hasta la migracion inicial.
- Crear o aplicar migraciones y modificar restricciones CHECK.
- Cambiar los estados o las transiciones del parte.
- Incorporar autenticacion, RBAC u otras funcionalidades de fases posteriores.
- Implementar el punto de entrada FastAPI que aún no existe.

## Criterios de finalizacion

- La configuracion predeterminada usa el controlador disponible en las
  dependencias actuales, sin instalar nada.
- Las instrucciones revisadas usan las rutas reales, el contexto CUPET y la
  estructura de pruebas definida por el proyecto.
- El revisor informa que la comprobación de ejecución está pendiente y no
  autoriza ni instruye un comando Uvicorn inexistente.
- OpenCode puede descubrir la skill con el nombre de archivo requerido.
- No queda el import `Depends` sin uso en el modulo de base de datos.
- Las pruebas automatizadas verifican que las transiciones existentes no
  cambiaron y pasan junto con la suite del proyecto.

## Dudas abiertas

- Ninguna para esta fase. La siembra de roles queda diferida.
