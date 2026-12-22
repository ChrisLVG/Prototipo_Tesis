# Tareas — Migracion inicial de PostgreSQL

## T1 — Generar y revisar la migración
Estado: completada

### Descripción

Generar la revisión inicial de Alembic desde el metadata actual, agregar los
roles confirmados y el `REVOKE` a `PUBLIC`, y protegerla para que solo se
aplique a `cupet.public` vacío.

### Archivos y cambios

- Crear una revisión nueva bajo `servidor/migraciones/versions/`.
- Crear una prueba enfocada bajo `servidor/pruebas/unidad/` que genere SQL
  offline con Alembic y compruebe las tablas, CHECK, cinco roles y revocación.
- No modificar las migraciones ya existentes ni los modelos.
- Incluir las cinco tablas modeladas, claves foráneas, índices, CHECK, seed de
  roles con IDs 1–5, revocación de privilegios y downgrade correspondiente.

### Validaciones y casos borde

- El guard corre antes de crear tablas, exige base `cupet` y esquema `public`,
  y solo tolera una `alembic_version` vacía.
- Los roles son:
  `1 Experto`, `2 Centro de direccion`, `3 directivo`,
  `4 Administrador`, `5 Encargado de enviar documentos`.
- La revocación afecta a `PUBLIC`, no al propietario `postgres`.
- Si el destino no coincide o contiene tablas de aplicación, la migración
  genera un error explícito antes de cualquier DDL.
- El downgrade elimina tablas en orden válido y no se aplicará a la base real.

### Criterios de aceptación

- La revisión autogenerada está inspeccionada y contiene todos los CHECK
  definidos en el metadata, claves e índices esperados.
- La prueba offline se ejecutó primero en rojo y pasa tras completar la
  revisión.
- La revisión usa SQLAlchemy/Alembic para insertar los roles, no SQL
  concatenado.
- La revisión contiene la revocación exacta y un downgrade válido.
- El archivo de migración no contiene credenciales.
- `git diff --check` pasa.
- `alembic_version` puede existir vacía tras autogenerate; no hay tablas de
  aplicación creadas hasta la tarea T2.

## T2 — Aplicar y comprobar la migración
Estado: completada

### Descripción

Tras la aprobación de T1, aplicar la migración inicial a la base local
`cupet.public` y verificar el estado persistido y la revisión Alembic.

### Archivos y cambios

- No crear archivos adicionales; registrar el resultado en `memory.md`.
- Aplicar la nueva revisión con Alembic usando la configuración local ignorada
  por Git.

### Validaciones y casos borde

- Confirmar de nuevo el nombre de base y esquema y que no existan tablas
  inesperadas antes de ejecutar `upgrade`.
- No imprimir ni copiar la contraseña en logs, comandos o archivos versionados.
- Verificar tablas, restricciones CHECK, roles, ACL y revisión Alembic después
  de la aplicación.
- Si la comprobación previa falla, detenerse sin aplicar.
- No ejecutar downgrade ni borrar datos.

### Criterios de aceptación

- `alembic upgrade head` finaliza correctamente.
- La base contiene las cinco tablas definidas y los cinco roles con IDs/nombres
  aprobados.
- `PUBLIC` no tiene privilegios UPDATE/DELETE en `bitacora_auditoria`.
- El propietario conserva privilegios; la limitación queda documentada.
- `uv run --no-sync python -m pytest` y `git diff --check` pasan.
