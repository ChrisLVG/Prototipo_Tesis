# Plan — Alineacion de instrucciones y configuracion

## Principios de constitucion aplicables

- Principio 4: conservar agentes minimos, alineados con su responsabilidad y
  con permisos operativos correctos.
- Principio 5: limitar el cambio a las discrepancias aprobadas y no instalar
  dependencias.
- Principio 6: conservar los errores visibles y el comportamiento actual.
- Principio 8: cubrir con pruebas los cambios de comportamiento y ejecutar la
  suite disponible.

## Cambios previstos

### T1 — Configuracion y transiciones

- `servidor/app/config.py`: usar el esquema de URL `postgresql+psycopg2://`
  que corresponde a la dependencia ya declarada.
- `servidor/app/database.py`: retirar la importacion no utilizada de `Depends`.
- `servidor/app/models.py`: mover la tabla de transiciones a una constante del
  modulo, manteniendo exactamente las transiciones descritas en RF-6.
- `servidor/pruebas/unidad/`: añadir pruebas unitarias para el controlador
  predeterminado y los cambios de estado permitidos y rechazados.

No se cambia `pyproject.toml`: `psycopg2-binary` ya está declarado. No se
requieren nuevas dependencias.

### T2 — Instrucciones y descubrimiento de la skill

- `agents.md`: documentar el controlador existente, las rutas reales de
  constitucion y memoria, y la ubicación real de la skill SDD.
- `.opencode/agents/planificador.md`, `coordinador.md`, `implementador.md` y
  `revisor.md`: reemplazar referencias a plantillas y rutas inexistentes por
  el contexto CUPET y las rutas reales; indicar la estructura de pruebas
  establecida; corregir el archivo de tareas a `tasks.md` donde corresponda.
- `.opencode/agents/revisor.md`: retirar el permiso explícito para iniciar un
  servidor que aún no tiene punto de entrada y documentar que la validación en
  ejecución queda pendiente hasta que exista.
- `.agents/skills/sdd/SKILL.md`: asegurar que el archivo de la skill anidada
  use el nombre requerido para su descubrimiento por OpenCode.
- `memory.md`: conservar la memoria bajo el límite de 50 líneas y reflejar el
  estado de esta tarea.

## Dependencias

- T1 y T2 son independientes entre sí; ambas dependen de la aprobación de este
  plan y sus tareas.
- T2 se implementa en una tarea separada de T1 para limitar cada cambio y
  facilitar su aprobación.
- No se crea una migración ni se insertan roles. La siembra de roles queda
  pendiente hasta la migración inicial.

## Lógica, validaciones e interfaces

- La configuración predeterminada debe seleccionar el dialecto/controlador
  disponible en las dependencias, sin modificar la URL que aporte el usuario
  mediante `DATABASE_URL`.
- La constante de transiciones sustituye la tabla local dentro del método; el
  método sigue rechazando transiciones no permitidas con la excepción actual.
- Las instrucciones de agentes deben usar `docs/constitution.md`,
  `agents.md` y `memory.md`, respetando su capitalización real.
- Como no existe un punto de entrada de API, el revisor no debe tener permiso
  explícito para iniciar Uvicorn y debe declarar la validación en ejecución
  como pendiente.
- La skill se renombra sin alterar su contenido funcional ni su directorio.

## Algoritmo en pseudocódigo

```text
crear Settings con la URL predeterminada PostgreSQL basada en psycopg2
crear el motor usando la URL configurada

para cada cambio de estado:
    transiciones = constante del modulo
    si el nuevo estado no pertenece a transiciones[estado_actual]:
        lanzar TransicionNoValida
    si el nuevo estado es con_error:
        guardar la observacion como detalle_error
    guardar el nuevo estado

actualizar instrucciones y nombre de archivo de la skill
verificar rutas, ausencia de permisos para un servidor inexistente,
ausencia de plantillas y suite de pruebas
```

## Casos limite y riesgos

- Windows puede ocultar diferencias de mayúsculas; validar textualmente cada
  referencia contra el nombre real en el repositorio.
- No existe `servidor/app/main.py`; no se debe crear ni intentar ejecutar ese
  entrypoint como parte de esta corrección.
- Las pruebas de estados deben confirmar también que los estados terminales no
  adquieren transiciones nuevas.
- No ejecutar conexión real a PostgreSQL ni instalar paquetes para esta
  corrección.
- Una base de datos vacía seguirá necesitando una migración inicial y la
  siembra de roles; eso no bloquea esta tarea.

## Estrategia de pruebas

- T1: ejecutar `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "database_url or cambiar_estado"`
  para comprobar la URL y transiciones (RF-1, RF-6 y RF-7).
- T1: ejecutar `uv run --no-sync python -m pytest` para validar la suite
  completa y evitar que `uv` sincronice o instale dependencias (RNF-1).
- T2: buscar referencias con capitalización incorrecta, rutas de constitución
  equivocadas, plantillas ajenas y permisos explícitos para iniciar un servidor
  inexistente; verificar la limitación del revisor y el nombre exacto
  `SKILL.md`. Corresponde a RF-2, RF-3, RF-4 y RF-5.
- Revisar el diff final para confirmar que no se alteraron transiciones, CHECK
  ni migraciones (RF-6 y RNF-3).

## Riesgos y decisiones técnicas

- El cambio de URL apunta al controlador ya declarado; no se modifica ni se
  sincroniza el entorno virtual.
- La constante expone el conjunto de transiciones sin cambiar la máquina de
  estados.
- No se siembran los cinco roles porque aún no existe la migración inicial y
  la autenticación/RBAC está fuera del alcance aprobado.
- La documentación oficial consultada de OpenCode indica que las skills en
  directorios anidados se descubren mediante `SKILL.md`.
