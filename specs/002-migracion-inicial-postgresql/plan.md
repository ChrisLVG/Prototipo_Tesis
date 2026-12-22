# Plan — Migracion inicial de PostgreSQL

## Principios de constitucion aplicables

- Principio 1: revocar permisos de escritura concedidos a `PUBLIC` sobre la
  bitácora; explicitar que el propietario conserva sus privilegios.
- Principio 3: el esquema y los datos iniciales se establecen mediante una
  migración versionada.
- Principio 5: limitar la revisión a los modelos existentes y a los roles
  aprobados.
- Principio 6: verificar destino y estado antes de modificar PostgreSQL; no
  sobrescribir objetos existentes.
- Principio 8: revisar operaciones y restricciones, aplicar la migración y
  comprobar el resultado en PostgreSQL.

## Cambios previstos

### T1 — Generar y revisar la migración inicial

- Crear una revisión bajo `servidor/migraciones/versions/` a partir de
  `Base.metadata`.
- Tener en cuenta que `alembic revision --autogenerate` puede crear la tabla
  vacía `alembic_version`; no crea tablas de aplicación ni aplica la revisión.
- Crear una prueba en `servidor/pruebas/unidad/` que renderice la revisión en
  modo SQL offline y compruebe el esquema, los roles y el `REVOKE` sin
  conectarse ni aplicar cambios a la base.
- Revisar manualmente las cinco tablas (`rol`, `usuario`, `parte`,
  `comentario` y `bitacora_auditoria`), sus claves foráneas, índices y CHECK.
- Añadir a `upgrade()` una comprobación previa que exija base `cupet`, esquema
  `public` vacío (excepto `alembic_version` sin revisiones registradas) y que
  detenga la migración antes de crear objetos si el destino no coincide.
- Insertar con `op.bulk_insert` los cinco roles con IDs y nombres aprobados.
- Revocar con una operación SQL explícita `UPDATE` y `DELETE` a `PUBLIC` en
  `public.bitacora_auditoria`.
- Asegurar que `downgrade()` elimine los objetos creados en orden inverso.
- No modificar `servidor/app/models.py`, añadir tablas o instalar paquetes.

### T2 — Aplicar y verificar en PostgreSQL

- Reconfirmar el destino desde la configuración, sin imprimir credenciales.
- Confirmar que no hay tablas de aplicación ni una revisión previa incompatible.
- Aplicar `alembic upgrade head` en la base local `cupet`, esquema `public`.
- Consultar tablas, restricciones, versión, filas de rol y ACL de la bitácora.
- Ejecutar la suite completa con `uv run --no-sync python -m pytest`.

## Dependencias

- T2 depende de que T1 esté generada y revisada y de su aprobación.
- T1 y T2 no se combinan: no se altera la base hasta verificar el archivo
  autogenerado, aparte de la tabla de control vacía que Alembic puede crear al
  comparar metadata.

## Lógica, validaciones e interfaces

- Alembic genera DDL desde el metadata vigente; la revisión manual confirma
  que las restricciones CHECK de tablas nuevas estén presentes.
- Antes de crear tablas, la migración consulta base/esquema actuales y enumera
  tablas existentes; excluye únicamente `alembic_version` de la comprobación
  de tablas de aplicación y exige que esa tabla de control no tenga revisiones
  registradas.
- En modo SQL offline se omite la precondición conectada; ese modo solo genera
  SQL y no modifica la base.
- Los IDs 1–5 se insertan como datos iniciales estáticos con `op.bulk_insert`,
  no concatenando SQL.
- El `REVOKE` afecta solo a `PUBLIC`. No crea roles PostgreSQL y no limita al
  usuario propietario `postgres`.
- El downgrade elimina las tablas creadas; al eliminar `rol`, elimina también
  las filas iniciales insertadas por la misma revisión.

## Algoritmo en pseudocódigo

```text
al generar revisión:
    autogenerar desde Base.metadata contra cupet.public vacío
    revisar tablas, claves, índices y CHECK
    añadir precondición de destino vacío y correcto
    insertar los cinco roles confirmados
    revocar UPDATE y DELETE a PUBLIC sobre bitacora_auditoria
    revisar downgrade y orden de eliminación

al aplicar:
    confirmar destino cupet.public sin objetos de aplicación
    ejecutar alembic upgrade head
    comprobar tablas, CHECK, roles, ACL y versión actual
    ejecutar suite pytest sin sincronizar dependencias
```

## Casos límite y riesgos

- Si aparece una tabla inesperada antes de la aplicación, la migración aborta
  sin intentar adoptar o borrar el esquema.
- Alembic puede crear `alembic_version` vacía antes de llamar a la revisión;
  se permite solo sin revisiones registradas y se excluye esa tabla de la
  comprobación de tablas de aplicación.
- El `REVOKE` no retira privilegios inherentes al propietario ni al
  superusuario; el usuario PostgreSQL actual es `postgres`.
- El downgrade elimina las tablas y datos que contienen. No se ejecutará como
  parte de esta tarea sobre la base de destino.
- El entorno local no se sincroniza y no se instalan dependencias.

## Estrategia de validación

- T1: generar la revisión desde `servidor/` con:
  ```powershell
  uv run --no-sync alembic revision --autogenerate -m "migracion inicial"
  ```
  Inspeccionar el diff y confirmar tablas, CHECK, roles, `REVOKE`,
  precondición y downgrade (RF-1–RF-6, RNF-2).
- T1: primero ejecutar la prueba enfocada de renderizado SQL offline para
  confirmar que falla sin revisión; después generar la migración y repetirla
  hasta que pase (RF-1–RF-4, RNF-2).
- T2: verificar estado pre-migración; aplicar con
  `uv run --no-sync --directory servidor alembic upgrade head`.
- T2: verificar desde PostgreSQL exactamente las cinco tablas, restricciones
  esperadas, los cinco pares ID/nombre, ausencia de `UPDATE`/`DELETE` para
  `PUBLIC` en la ACL y revisión actual `alembic_version` (RF-1–RF-5).
- T2: ejecutar `uv run --no-sync python -m pytest` y `git diff --check`.
- No probar downgrade sobre la base persistente porque elimina el esquema.

## Riesgos y decisiones técnicas

- La comprobación de destino restringe la revisión inicial a `cupet.public`,
  según el entorno local confirmado y el criterio de la spec.
- Alembic autogenerate es punto de partida, no sustituto de revisar CHECK,
  permisos y datos iniciales.
- Se revoca a `PUBLIC` como pidió el usuario; no se crea una identidad
  PostgreSQL adicional ni se afirma que la bitácora sea inmutable para su
  propietario.
