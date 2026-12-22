# Tareas — Alineacion de instrucciones y configuracion

## T1 — Alinear controlador PostgreSQL y transiciones
Estado: completada

### Descripción

Usar el controlador PostgreSQL ya presente en las dependencias, retirar el
import no utilizado del módulo de base de datos y extraer las transiciones
actuales a una constante de módulo sin alterar su comportamiento.

### Archivos y cambios

- Modificar `servidor/app/config.py`, `servidor/app/database.py` y
  `servidor/app/models.py`.
- Crear pruebas unitarias bajo `servidor/pruebas/unidad/` para la URL por
  defecto y las transiciones.

### Validaciones y casos borde

- La URL predeterminada usa `postgresql+psycopg2://`.
- Una URL suministrada mediante `DATABASE_URL` sigue teniendo prioridad.
- Cada transición permitida sigue funcionando y cada transición inválida
  lanza `TransicionNoValida`.
- Los estados finales no adquieren transiciones nuevas.
- No se instala ningún paquete ni se conecta a PostgreSQL.

### Criterios de aceptación

- Las pruebas enfocadas pasan con `uv run --no-sync python -m pytest servidor/pruebas/unidad -k "database_url or cambiar_estado"`.
- La suite pasa con `uv run --no-sync python -m pytest`.
- La tabla de transiciones conserva exactamente el conjunto aprobado.

## T2 — Corregir instrucciones de agentes y skill SDD
Estado: completada

### Descripción

Eliminar referencias a plantillas ajenas, alinear los nombres y rutas con el
repositorio CUPET, retirar el permiso para iniciar un servidor inexistente,
documentar que su validación queda pendiente y habilitar el descubrimiento de
la skill SDD por OpenCode.

### Archivos y cambios

- Actualizar `agents.md` y `memory.md`.
- Actualizar los agentes planificador, coordinador, implementador y revisor en
  `.opencode/agents/`.
- Asegurar que la skill anidada esté en `.agents/skills/sdd/SKILL.md`.

### Validaciones y casos borde

- Usar exactamente `docs/constitution.md`, `agents.md` y `memory.md`.
- Usar el contexto CUPET y la estructura de pruebas del proyecto.
- Indicar la ejecución de pytest como módulo desde la raíz y sin sincronizar
  dependencias.
- No existe un permiso explícito para iniciar Uvicorn ni se instruye a ejecutar
  el entrypoint ausente.
- El revisor indica que la comprobación de ejecución de la API queda pendiente
  hasta que el repositorio incorpore un punto de entrada ejecutable.
- No quedan referencias a contextos de plantilla ajenos en los agentes
  afectados.
- El archivo de la skill conserva su contenido y se llama exactamente
  `SKILL.md`.
- `memory.md` no supera 50 líneas.

### Criterios de aceptación

- Las búsquedas de rutas incorrectas, nombres de plantillas, permisos para el
  servidor ausente y comandos Uvicorn obsoletos no encuentran resultados en los
  archivos corregidos.
- El nombre de la skill coincide con el requisito de descubrimiento de
  OpenCode documentado.
- La revisión del diff confirma que no se añadieron funcionalidades ni se
  modificó la lógica de estados o migraciones.
