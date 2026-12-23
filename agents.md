# Sistema de Flujo de Información Operacional para CUPET (prototipo)

Plataforma web que recibe los partes diarios de producción en Excel, los procesa con agentes de IA (extractor, procesador y generador de informes), registra el análisis en PostgreSQL y permite al Experto validarlo y al Centro de dirección generar el informe al Consejillo de Producción. Este repositorio es un prototipo local del diseño del trabajo de curso de Ingeniería de Software II.

Principio de diseño: el backend (FastAPI) controla el flujo y la base de datos; los agentes de opencode solo reciben una entrada y devuelven una salida estructurada.

## Stack Tecnológico y Entorno

- **Lenguaje:** Python 3.12, dentro del entorno virtual `.venv` del proyecto.
- **Backend:** FastAPI y Uvicorn, con Pydantic v2 y `pydantic-settings` para la configuración.
- **Archivos recibidos:** `python-multipart` (carga de archivos) y `openpyxl` (lectura de Excel `.xlsx`).
- **Base de datos:** PostgreSQL, con SQLAlchemy 2 (ORM), Alembic (migraciones) y `psycopg2-binary` (controlador, URL `postgresql+psycopg2://`).
- **Cliente HTTP hacia opencode:** `httpx`.
- **Configuración de opencode:** `OPENCODE_URL` y `OPENCODE_PASSWORD` se leen
  desde `.env`, que permanece local e ignorado por Git.
- **Pruebas:** `pytest`.
- **Agentes:** opencode en modo servidor (`opencode serve`), con los agentes definidos en `.opencode/agents/` y las skills del proyecto en `.agents/skills/<nombre>/SKILL.md`. Los modelos son los configurados en opencode; no se alojan modelos en esta máquina.
- **Fuera de esta fase:** autenticación JWT y RBAC, cola de tareas (Celery y Redis), generación de `.pptx` y `.docx`, y el cliente React. No se instalan hasta que se pida.

## Estructura del Proyecto

- `agents.md`: este archivo.
- `docs/constitution.md`: principios innegociables del proyecto; se lee antes de planificar o redactar especificaciones.
- `memory.md`: memoria persistente del proyecto entre sesiones.
- `servidor/app/main.py`: crea la aplicación FastAPI y registra las rutas.
- `servidor/app/config.py`: configuración leída de variables de entorno.
- `servidor/app/api/`: rutas HTTP (`sp_`). Solo validan la petición y delegan en los servicios.
- `servidor/app/servicios/`: lógica de negocio (`orquestador_agentes.py`, `parte_service.py`).
- `servidor/app/agentes/`: adaptador hacia opencode (`cliente_opencode.py`), cliente simulado (`cliente_simulado.py`) y esquemas Pydantic de entrada y salida de cada agente.
- `servidor/app/models.py`: clases persistentes de SQLAlchemy.
- `servidor/app/database.py`: motor y sesión de base de datos.
- `servidor/migraciones/`: migraciones de Alembic.
- `servidor/pruebas/`: `unidad/` e `integracion/`.
- `almacen/partes/`: archivos Excel originales, tal como se recibieron (no se versionan en Git).
- `.opencode/agents/` y `.agents/skills/`: definición de los agentes y sus skills.

## Comandos

```bash
# Activar el entorno virtual
source .venv/bin/activate          # Linux/macOS
.venv\Scripts\activate             # Windows

# Servidor de la API (desde la carpeta servidor/)
uvicorn app.main:app --reload

# Servidor de opencode con los agentes
opencode serve

# Migraciones
cd servidor
alembic revision --autogenerate -m "descripcion"
alembic upgrade head

# Pruebas (desde la raíz; --no-sync evita modificar el entorno)
uv run --no-sync python -m pytest
uv run --no-sync python -m pytest servidor/pruebas/unidad -q
```

## Convenciones

- Seguir PEP 8 con línea máxima de 88 caracteres (formato Black). Anotaciones de tipo en todas las funciones y cadenas de documentación (PEP 257) en las públicas.
- Los identificadores del dominio, los comentarios y los mensajes al usuario van en español, sin tildes ni eñes en los identificadores.
- Clases en `PascalCase`; funciones, métodos y variables en `snake_case`; constantes en `MAYUSCULAS`. Cada módulo se nombra como su clase principal en `snake_case`. Las operaciones del diseño en camelCase se traducen: `cambiarEstado()` se implementa como `cambiar_estado()`.
- Direcciones de la API con sustantivos en plural y versión: `/api/v1/partes`. Los errores usan un JSON común con `codigo` y `mensaje` en español.
- Controladores delgados: las rutas no contienen lógica de negocio.
- Validar con Pydantic toda salida de un agente antes de guardarla. Si el JSON es incompleto o inválido, el parte pasa a `con_error` con el detalle; nunca se guardan datos dudosos.
- Estados del parte: `recibido`, `en_procesamiento`, `con_error`, `pendiente_validacion`, `finalizado`. Transiciones permitidas: recibido → en_procesamiento; en_procesamiento → con_error o pendiente_validacion; pendiente_validacion → finalizado o con_error. Todo cambio pasa por `ParteOperacional.cambiar_estado()` y queda en el histórico.
- Guardar el Excel original sin modificarlo, con su resumen SHA-256.
- El procesamiento debe ser idempotente: reintentar un parte no duplica el análisis ni las incidencias.
- Un cambio, un commit, con el mensaje en español: `tipo: descripcion (RFx)`.

## Contrato con los agentes

- El backend es el único que escribe en la base de datos; los agentes no acceden a ella.
- Los agentes no ejecutan comandos ni editan archivos. El backend les entrega el contenido ya leído del Excel y ellos devuelven solo JSON.
- Todo acceso a opencode pasa por `cliente_opencode.py`, y el backend se puede probar con `cliente_simulado.py`, que devuelve un JSON fijo.
- Las instrucciones de cada agente viven en `.opencode/` y se versionan en Git.
- Esquema del JSON del Agente Extractor: `servidor/app/agentes/esquemas.py` (fuente de verdad).

## Límites y Prohibiciones

- NUNCA instales paquetes ni modifiques el entorno virtual sin confirmación previa. Si falta una dependencia, indícalo y espera.
- NUNCA uses datos reales de CUPET: solo partes ficticios o anonimizados, porque los modelos se ejecutan fuera de esta máquina.
- NUNCA escribas credenciales, claves ni contraseñas en el código ni en archivos versionados; usa variables de entorno y `.env` (ignorado por Git).
- NUNCA modifiques la tabla de transiciones de estado del parte, ni los límites de tolerancia, sin confirmación previa.
- NUNCA construyas consultas SQL a mano con texto concatenado; usa SQLAlchemy.
- NUNCA llames a opencode directamente desde las rutas; usa el cliente de `agentes/`.
- NUNCA edites una migración ya aplicada; crea una nueva.
- Preguntar siempre antes de crear un archivo o carpeta que no esté en la estructura, o de cambiar el diseño descrito en el documento de tesis.
- No implementes funcionalidades de las fases posteriores sin que se pidan.

## Flujo de Trabajo y Memoria

- OBLIGATORIO: antes de planificar, redactar una especificación o escribir código, lee `docs/constitution.md`. Sus principios prevalecen sobre este archivo y sobre cualquier plan, especificación o instrucción. Todo plan y toda especificación deben indicar qué principios aplican y cumplirlos; si una tarea los contradice, detente y avisa en lugar de continuar.
- Antes de iniciar una tarea, lee `memory.md` para conocer el estado actual y las decisiones previas.
- Trabaja en pasos pequeños: indica el plan en pocas líneas, implementa, ejecuta `pytest` y corrige antes de continuar.
- Al finalizar cada tarea, actualiza `memory.md` con lo realizado, las decisiones tomadas, los problemas abiertos y los próximos pasos. Conserva lo anterior que siga vigente.
- Si una decisión contradice el diseño del documento de tesis, regístrala en `memory.md` como diferencia entre lo diseñado y lo implementado.
