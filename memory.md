# Memoria del Proyecto
> **Regla de diseño inviolable:** este archivo NUNCA supera las 50 líneas, contando las vacías. Verifica con `wc -l memory.md` antes de guardar.
> **Instrucciones para el agente:** léelo completo antes de iniciar una tarea, después de `docs/constitution.md`. Al terminar, actualízalo: reemplaza el estado, añade hallazgos y decisiones nuevos y marca los pasos hechos. Si te acercas al límite, resume o elimina lo ya integrado, lo obsoleto y lo redundante; conserva lo que evite repetir un error. No guardes código, credenciales ni datos de partes.

## Estado Actual
- Hecho: modelos SQLAlchemy 2, configuración PostgreSQL por `DATABASE_URL` y estructura Alembic con metadata de `Base`.
- Hecho: T1–T5 implementadas y validadas; Swagger responde y la carga falla cerrada por defecto.
- Hecho: esquema Pydantic dinámico en `servidor/app/agentes/esquemas.py`; valida hojas no vacías sin exigir un nombre fijo.
- Pendiente: agentes Procesador y Generador de informes, autenticación e interfaz.
- Autorizado endpoint de carga sin autenticación solo en modo de pruebas explícito, desde loopback y hasta 20 MB; guardar original intacto con SHA-256.
- Diseño de referencia: documento de tesis (Capítulos II y IV).

## Aprendizajes y Hallazgos
- La API de opencode tiene dos versiones de rutas (`/session/...` y `/api/session/...`). Comprobar con `opencode --version` y con el `openapi.json` del servidor antes de codificar el cliente.
- Enviar un mensaje a una sesión de opencode devuelve cuando queda en cola, no cuando el agente termina: hay que esperar y luego leer la respuesta.
- Las cifras del parte se leen mejor de forma determinista con `openpyxl`; el modelo se reserva para reconocer la estructura, las unidades y las anomalías.
- Revisión técnica del 17/11/2026, pendientes con efecto en el código: faltan las tablas `bitacora_auditoria` y `limite_operacional` (NC 2 y 3), el procesamiento debe ser asíncrono (NC 4) y el backend, no el servidor de IA, escribe en la base de datos (NC 6).

## Decisiones de Arquitectura
- El backend (FastAPI) orquesta el flujo y es el único que escribe en la base de datos; opencode solo ejecuta los agentes.
- Todo acceso a opencode pasa por `cliente_opencode.py`; las pruebas inyectan un adaptador simulado sin modelo.
- Los informes `.pptx` y `.docx` los construye el backend a partir del contenido que redacta el agente generador.
- PostgreSQL desde el inicio por el uso de JSONB. Sin Celery ni Redis en el prototipo: cola sencilla basada en el estado del parte.
- Modelos en la nube: solo datos ficticios o anonimizados (principio 7).

## Decisiones de Implementacion
- Alembic en `servidor/` usa `Base.metadata` y URL PostgreSQL desde settings; no había revisiones.
- Decisión: los permisos por rol viven en código, como diccionario, no en tablas `permiso` ni `rol_permiso`.
- Alineado: se usan nombres singulares en español, restricciones y índices declarativos.

## Próximos Pasos (Pendiente)
- [ ] Generar y revisar la primera migración Alembic; no se ejecutó `create_all`.
- [ ] Implementar `historico_estado_parte` y conservar `id_parte_original` para trazabilidad.
- [ ] Implementar métricas operacionales en fases posteriores.
- [ ] Probar el agente extractor a mano en opencode con un parte ficticio y fijar su esquema JSON.
- [x] Exponer el endpoint local de carga y validar Swagger con el modo desactivado.

## Trabajo en Curso
- Cliente V2: `.env` local ignorado contiene URL/clave (no conservar valores); SSE `/api/event` hasta `idle` (timeout 5 min), luego lee y valida el consolidado.
- Enmienda autorizada para pruebas: Extractor ejecuta solo `estado.py`, `preextraer.py` y `volcar_hoja.py` en copia aislada; JSON derivados limitados a esa carga, original inmutable y sin acceso a DB.
- Aclarado para el endpoint: adaptar `SalidaAgente` a las hojas reales con validación estructural; devolver solo el consolidado; usar SHA-256 internamente para reutilizar el resultado idéntico aunque cambie el nombre.
- T1–T5 de spec 004 completadas; suite: 62 aprobadas. Limpieza autorizada: cuatro carpetas SHA-256 eliminadas tras detener la API; archivo temporal externo preservado.

## Entorno
- `POSTGRES_PASSWORD` se carga desde `.env` local ignorado por Git; `DATABASE_URL` mantiene prioridad si se define.
- PostgreSQL local `cupet.public` se verificó vacío; usuario de conexión `postgres`.
- Migración `bd6684f47c47` creó cinco tablas, cuatro CHECK, índices y roles IDs 1–5; revocó UPDATE/DELETE a PUBLIC en bitácora.
- No se instalaron paquetes.
- Para ejecutar pytest desde la raíz sin errores de importación se usa `uv run --no-sync python -m pytest`.
