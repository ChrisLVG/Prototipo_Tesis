# Spec 002 — Migracion inicial de PostgreSQL
Estado: implementada

## Contexto y objetivo

Preparar la base de datos PostgreSQL del prototipo con el esquema persistente
que ya está definido y datos iniciales de roles para permitir su uso posterior.
La migración debe proteger la bitácora frente a modificaciones concedidas a
`PUBLIC` y aplicarse solo después de comprobar el destino.

## Usuarios

- Mantenedor del prototipo.
- Aplicación CUPET y sus usuarios operativos.

## Historias de usuario

- HU-1. Como mantenedor, quiero crear en PostgreSQL el esquema persistente
  definido por el proyecto para inicializar el entorno sin `create_all`.
- HU-2. Como aplicación, quiero contar con los cinco roles iniciales con
  identificadores estables para asociar usuarios a sus funciones.
- HU-3. Como responsable de auditoría, quiero impedir que `PUBLIC` tenga
  permisos de actualización o eliminación sobre la bitácora para proteger la
  trazabilidad.

## Principios de constitucion aplicables

- Principio 1: denegar por defecto y limitar los permisos de la bitácora.
- Principio 3: el backend controla los datos persistentes.
- Principio 5: migrar solo el esquema existente y las decisiones aprobadas.
- Principio 6: preservar integridad y trazabilidad; fallar explícitamente si
  el destino no es el esperado.
- Principio 8: revisar y validar la migración antes de considerarla aplicada.

## Requisitos funcionales

- RF-1: CUANDO se aplica la migración inicial a una base compatible, EL SISTEMA
  crea las tablas persistentes que están definidas en el modelo vigente,
  incluidas sus claves, restricciones CHECK e índices declarados.
- RF-2: CUANDO se crea la tabla de roles, EL SISTEMA inserta los siguientes
  registros:
  - ID 1: `Experto`
  - ID 2: `Centro de direccion`
  - ID 3: `directivo`
  - ID 4: `Administrador`
  - ID 5: `Encargado de enviar documentos`
- RF-3: CUANDO se aplica la migración, EL SISTEMA revoca los privilegios
  `UPDATE` y `DELETE` de `PUBLIC` sobre la tabla `bitacora_auditoria`.
- RF-4: EL SISTEMA conserva los privilegios del propietario PostgreSQL sobre la
  bitácora; esta migración no promete impedir modificaciones ejecutadas por el
  propietario.
- RF-5: SI el destino PostgreSQL no corresponde a la base y esquema esperados,
  o ya contiene objetos o una versión de Alembic incompatibles con una
  instalación inicial, ENTONCES EL SISTEMA detiene la aplicación sin borrar ni
  sobrescribir datos.
- RF-6: CUANDO se revierte la migración, EL SISTEMA elimina únicamente los
  objetos que creó esta migración y los registros iniciales de roles asociados.

## Requisitos no funcionales

- RNF-1: No se almacenan credenciales en archivos versionados ni en la
  migración.
- RNF-2: La migración debe poder revisarse como SQL/operaciones antes de
  ejecutarse contra el destino.
- RNF-3: La aplicación de la migración no utiliza `create_all`.

## Casos límite

- El quinto rol debe usar el nombre confirmado `Encargado de enviar documentos`.
- La tabla `rol` tiene una restricción de nombre único; los datos iniciales no
  deben duplicarse.
- El usuario de conexión actual es `postgres`, propietario de la base; revocar
  a `PUBLIC` no revoca los privilegios del propietario.
- Una base con tablas de aplicación o con una revisión registrada incompatible
  no debe recibir esta migración inicial automáticamente. Se permite que
  Alembic cree `alembic_version` vacía para ejecutar la primera revisión.
- Las restricciones CHECK generadas para tablas nuevas deben aparecer en la
  migración revisada.

## Fuera de alcance

- Crear una cuenta PostgreSQL de aplicación distinta del propietario.
- Impedir que el propietario o un superusuario modifique la bitácora.
- Incorporar tablas todavía no definidas en los modelos, como histórico de
  estado o límites operacionales.
- Añadir autenticación, permisos RBAC en la aplicación o funciones de API.

## Criterios de finalización

- La migración inicial contiene todas las tablas y restricciones del modelo
  vigente y ningún objeto ajeno al alcance.
- Los cinco roles se insertan con IDs 1–5 y nombres aprobados.
- `PUBLIC` no tiene permisos `UPDATE` ni `DELETE` sobre `bitacora_auditoria`;
  el propietario mantiene sus privilegios.
- El destino se comprueba antes de aplicar; si no está vacío o no coincide, la
  migración no se aplica.
- La migración se aplica correctamente a la base PostgreSQL `cupet`, esquema
  `public`, previamente verificados como vacíos.
- El estado final de Alembic corresponde a la nueva revisión y las pruebas
  disponibles pasan.

## Dudas abiertas

- Ninguna. Se aprobó revocar a `PUBLIC`; el propietario `postgres` conserva
  privilegios y las tablas históricas pendientes quedan fuera de alcance.
