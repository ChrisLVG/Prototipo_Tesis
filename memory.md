# Memoria del Proyecto
> **Regla de diseño inviolable:** este archivo NUNCA supera las 50 líneas, contando las vacías. Verifica con `wc -l memory.md` antes de guardar.
> **Instrucciones para el agente:** léelo completo antes de iniciar una tarea, después de `docs/constitution.md`. Al terminar, actualízalo: reemplaza el estado, añade hallazgos y decisiones nuevos y marca los pasos hechos. Si te acercas al límite, resume o elimina lo ya integrado, lo obsoleto y lo redundante; conserva lo que evite repetir un error. No guardes código, credenciales ni datos de partes.

## Estado Actual
- Hecho: modelos SQLAlchemy 2, configuración PostgreSQL por `DATABASE_URL` y estructura Alembic con metadata de `Base`.
- Hecho: T1 y T2 implementadas y validadas; la verificación de API en ejecución queda pendiente hasta que exista su punto de entrada.
- Hecho: migración inicial aplicada y verificada en `cupet.public`; T1/T2 completadas.
- Hecho: esquema Pydantic mínimo en `servidor/app/agentes/esquemas.py`; exige la hoja `Produccion` y conserva campos variables.
- Pendiente: endpoint FastAPI para invocar el cliente, procesador, generador de informes, autenticación e interfaz.
- Diseño de referencia: documento de tesis (Capítulos II y IV).

## Aprendizajes y Hallazgos
- La API de opencode tiene dos versiones de rutas (`/session/...` y `/api/session/...`). Comprobar con `opencode --version` y con el `openapi.json` del servidor antes de codificar el cliente.
- Enviar un mensaje a una sesión de opencode devuelve cuando queda en cola, no cuando el agente termina: hay que esperar y luego leer la respuesta.
- Las cifras del parte se leen mejor de forma determinista con `openpyxl`; el modelo se reserva para reconocer la estructura, las unidades y las anomalías.
- Revisión técnica del 17/11/2026, pendientes con efecto en el código: faltan las tablas `bitacora_auditoria` y `limite_operacional` (NC 2 y 3), el procesamiento debe ser asíncrono (NC 4) y el backend, no el servidor de IA, escribe en la base de datos (NC 6).

## Decisiones de Arquitectura
- El backend (FastAPI) orquesta el flujo y es el único que escribe en la base de datos; opencode solo ejecuta los agentes.
- Los agentes no tienen terminal ni edición de archivos: el backend les pasa el contenido ya leído y ellos devuelven solo JSON validado con Pydantic.
- Todo acceso a opencode pasa por `cliente_opencode.py`; `cliente_simulado.py` permite probar sin modelo.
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
- [ ] Endpoint para subir un parte: guarda el Excel con SHA-256 y registra `recibido`.

## Trabajo en Curso
- Cliente opencode V2: `.env` local ignorado por Git ya contiene URL y contraseña; no conservar sus valores.
- Aclarado: AsyncClient, polling 0.5 s/timeout 5 min; valida y devuelve solo el consolidado identificado por `pendientes_confirmar`; backend guarda archivos por hoja y consolidado.
- Cliente OpenCode V2 T1 completado; suite: 35 pasaron; `.env` intacto. Endpoint solicitado; faltan `main.py` y rutas, pendiente aclarar contrato y acceso.

## Entorno
- `POSTGRES_PASSWORD` se carga desde `.env` local ignorado por Git; `DATABASE_URL` mantiene prioridad si se define.
- PostgreSQL local `cupet.public` se verificó vacío; usuario de conexión `postgres`.
- Alembic autogenerate creó `alembic_version` vacía; no creó tablas de aplicación ni insertó filas.
- Migración `bd6684f47c47` creó cinco tablas, cuatro CHECK, índices y roles IDs 1–5; revocó UPDATE/DELETE a PUBLIC en bitácora.
- No se instalaron paquetes.
- Para ejecutar pytest desde la raíz sin errores de importación se usa `uv run --no-sync python -m pytest`.
