"""Cliente HTTP para ejecutar agentes mediante la API V2 de OpenCode."""

import json
import subprocess
import sys
import asyncio
from pathlib import Path
from time import monotonic
from typing import Any
from urllib.parse import quote

import httpx

from servidor.app.agentes.esquemas import SalidaAgente
from servidor.app.config import Settings, settings


TIEMPO_MAXIMO_ESPERA_SEGUNDOS = 300
CLAVE_CONSOLIDADO = "pendientes_confirmar"
MARCADOR_FIN = "informacion extraida"
DIRECTORIO_SCRIPTS_EXTRACTOR = (
    Path.home() / ".config" / "opencode" / "extractor" / "scripts"
)
SCRIPTS_EXTRACTOR = (
    "estado.py",
    "preextraer.py",
    "volcar_hoja.py",
)


class ClienteOpenCode:
    """Ejecuta un agente remoto y devuelve su resultado consolidado validado."""

    def __init__(
        self,
        configuracion: Settings | None = None,
        transporte: httpx.AsyncBaseTransport | None = None,
        directorio_scripts_extractor: Path | None = None,
    ) -> None:
        self._configuracion = configuracion or settings
        self._transporte = transporte
        self._directorio_scripts_extractor = (
            directorio_scripts_extractor or DIRECTORIO_SCRIPTS_EXTRACTOR
        )

    async def ejecutar_agente(
        self,
        nombre_agente: str,
        entrada: str,
    ) -> SalidaAgente:
        """Ejecuta el flujo V2 y devuelve el JSON consolidado validado."""

        return await self._ejecutar_agente(nombre_agente, entrada)

    async def ejecutar_agente_con_archivo(
        self,
        nombre_agente: str,
        entrada: str,
        ruta_archivo: Path,
        directorio_trabajo: Path,
    ) -> SalidaAgente:
        """Ejecuta el Extractor con un archivo en un directorio restringido."""

        if nombre_agente != "extractor":
            raise ValueError("Solo el agente extractor puede recibir archivos.")

        archivo, trabajo, scripts, referencias = self._validar_contexto_archivo(
            ruta_archivo,
            directorio_trabajo,
        )
        permisos = self._crear_permisos_sesion(
            archivo,
            trabajo,
            scripts,
            referencias,
        )
        entrada_con_contexto = self._agregar_contexto_archivo(
            entrada,
            archivo,
            scripts,
            referencias,
        )
        return await self._ejecutar_agente(
            nombre_agente,
            entrada_con_contexto,
            archivo,
            trabajo,
            permisos,
        )

    async def _ejecutar_agente(
        self,
        nombre_agente: str,
        entrada: str,
        ruta_archivo: Path | None = None,
        directorio_trabajo: Path | None = None,
        permisos: list[dict[str, str]] | None = None,
    ) -> SalidaAgente:
        """Ejecuta el flujo V2 con entrada textual y un adjunto opcional."""

        url, password = self._obtener_credenciales()
        async with httpx.AsyncClient(
            base_url=url,
            auth=("opencode", password),
            transport=self._transporte,
        ) as cliente_http:
            cuerpo_sesion: dict[str, Any] = {"agent": nombre_agente}
            cuerpo_prompt: dict[str, Any] = {"text": entrada}
            if ruta_archivo is not None:
                if directorio_trabajo is None or permisos is None:
                    raise ValueError(
                        "El adjunto requiere ubicación y permisos de sesión."
                    )
                cuerpo_sesion["location"] = {
                    "directory": str(directorio_trabajo)
                }
                cuerpo_sesion["permissions"] = permisos
                cuerpo_prompt["files"] = [
                    {
                        "uri": ruta_archivo.as_uri(),
                        "name": ruta_archivo.name,
                    }
                ]

            respuesta_sesion = await cliente_http.post(
                "/api/session",
                json=cuerpo_sesion,
            )
            respuesta_sesion.raise_for_status()
            datos_sesion = self._leer_objeto(respuesta_sesion)
            datos = datos_sesion.get("data")
            identificador_sesion = (
                datos.get("id") if isinstance(datos, dict) else None
            )
            if (
                not isinstance(identificador_sesion, str)
                or not identificador_sesion
            ):
                raise ValueError(
                    "La respuesta de OpenCode no contiene identificador de sesión."
                )

            ruta_sesion = quote(identificador_sesion, safe="")
            timeout_eventos = httpx.Timeout(
                connect=10.0,
                read=None,
                write=10.0,
                pool=10.0,
            )
            async with cliente_http.stream(
                "GET",
                "/api/event",
                timeout=timeout_eventos,
            ) as respuesta_eventos:
                respuesta_eventos.raise_for_status()
                respuesta_prompt = await cliente_http.post(
                    f"/api/session/{ruta_sesion}/prompt",
                    json=cuerpo_prompt,
                )
                respuesta_prompt.raise_for_status()

                plazo = monotonic() + TIEMPO_MAXIMO_ESPERA_SEGUNDOS
                await self._esperar_finalizacion_sesion(
                    respuesta_eventos,
                    identificador_sesion,
                    plazo,
                )

                mensajes = await self._leer_mensajes(
                    cliente_http,
                    ruta_sesion,
                    plazo,
                )

            candidatos: dict[str, dict[str, Any]] = {}
            marcador_recibido = False
            for mensaje in mensajes:
                texto = self._extraer_texto(mensaje)
                if texto is None:
                    continue
                if texto == MARCADOR_FIN:
                    marcador_recibido = True
                    break

                try:
                    contenido = json.loads(texto)
                except json.JSONDecodeError as error:
                    raise ValueError(
                        "OpenCode devolvió un mensaje que no es JSON válido."
                    ) from error

                if not isinstance(contenido, dict):
                    raise ValueError(
                        "Los mensajes JSON del agente deben ser objetos."
                    )
                if CLAVE_CONSOLIDADO not in contenido:
                    continue

                documento = contenido.get("documento")
                if isinstance(documento, dict) and (
                    "hoja" in documento or "modulo" in documento
                ):
                    continue

                identificador = mensaje.get("id")
                if not isinstance(identificador, str) or not identificador:
                    raise ValueError(
                        "El mensaje consolidado no tiene identificador."
                    )
                candidatos[identificador] = contenido

            if not marcador_recibido:
                raise ValueError(
                    "OpenCode finalizó sin devolver el marcador de fin."
                )
            if len(candidatos) != 1:
                raise ValueError(
                    "OpenCode debe devolver exactamente un JSON consolidado."
                )

            consolidado = next(iter(candidatos.values()))
            return SalidaAgente.model_validate(consolidado)

    async def _esperar_finalizacion_sesion(
        self,
        respuesta_eventos: httpx.Response,
        identificador_sesion: str,
        plazo: float,
    ) -> None:
        """Espera el evento SSE que indica que terminó la sesión solicitada."""

        tiempo_restante = plazo - monotonic()
        if tiempo_restante <= 0:
            raise TimeoutError(
                "OpenCode no devolvió el marcador de fin en 5 minutos."
            )

        sesion_ocupada = False
        try:
            async with asyncio.timeout(tiempo_restante):
                async for linea in respuesta_eventos.aiter_lines():
                    if not linea.startswith("data:"):
                        continue

                    try:
                        evento = json.loads(linea[5:].lstrip())
                    except json.JSONDecodeError as error:
                        raise ValueError(
                            "OpenCode envió un evento SSE que no es JSON válido."
                        ) from error

                    if not isinstance(evento, dict):
                        raise ValueError(
                            "El evento SSE de OpenCode debe ser un objeto."
                        )
                    datos = evento.get("data")
                    if (
                        not isinstance(datos, dict)
                        or datos.get("sessionID") != identificador_sesion
                    ):
                        continue

                    tipo_evento = evento.get("type")
                    if tipo_evento == "session.idle":
                        return
                    if tipo_evento != "session.status":
                        continue

                    estado = datos.get("status")
                    if not isinstance(estado, dict):
                        continue
                    tipo_estado = estado.get("type")
                    if tipo_estado in {"busy", "retry"}:
                        sesion_ocupada = True
                    elif tipo_estado == "idle" and sesion_ocupada:
                        return
        except TimeoutError as error:
            raise TimeoutError(
                "OpenCode no devolvió el marcador de fin en 5 minutos."
            ) from error

        raise ValueError(
            "OpenCode cerró el flujo de eventos sin finalizar la sesión."
        )

    def _validar_contexto_archivo(
        self,
        ruta_archivo: Path,
        directorio_trabajo: Path,
    ) -> tuple[Path, Path, Path, Path]:
        """Valida que el archivo y los scripts existan en rutas esperadas."""

        try:
            archivo = ruta_archivo.resolve(strict=True)
            trabajo = directorio_trabajo.resolve(strict=True)
            scripts = self._directorio_scripts_extractor.resolve(strict=True)
            referencias = (scripts.parent / "references").resolve(strict=True)
        except OSError as error:
            raise ValueError(
                "No existe el archivo o directorio requerido por el Extractor."
            ) from error

        if not archivo.is_file():
            raise ValueError("El archivo del Extractor no es un archivo regular.")
        if not trabajo.is_dir():
            raise ValueError("El directorio de trabajo del Extractor no es válido.")
        if not scripts.is_dir() or not referencias.is_dir():
            raise ValueError("No se encuentran los recursos locales del Extractor.")

        try:
            archivo.relative_to(trabajo)
        except ValueError:
            raise ValueError(
                "El archivo debe estar dentro del directorio de trabajo."
            ) from None

        faltantes = [
            nombre
            for nombre in SCRIPTS_EXTRACTOR
            if not (scripts / nombre).is_file()
        ]
        if faltantes:
            raise FileNotFoundError(
                "Faltan scripts autorizados del Extractor."
            )

        return archivo, trabajo, scripts, referencias

    @staticmethod
    def _agregar_contexto_archivo(
        entrada: str,
        archivo: Path,
        scripts: Path,
        referencias: Path,
    ) -> str:
        """Añade al prompt las rutas necesarias para ejecutar el flujo local."""

        rutas_scripts = ", ".join(
            str(scripts / nombre) for nombre in SCRIPTS_EXTRACTOR
        )
        return (
            f"{entrada}\n\n"
            "Contexto local autorizado para esta carga:\n"
            f"Archivo XLSX: {archivo}\n"
            f"Interprete Python: {sys.executable}\n"
            f"Scripts autorizados: {rutas_scripts}\n"
            f"Referencias permitidas: {referencias}\n"
            "Usa solo esos scripts. Sustituye el comando py que imprimen por "
            "el interprete indicado, invocalo con & y cita todas las rutas. "
            "No uses --reiniciar ni --salida, no modifiques el Excel y no "
            "ejecutes comandos distintos."
        )

    @classmethod
    def _crear_permisos_sesion(
        cls,
        archivo: Path,
        directorio_trabajo: Path,
        scripts: Path,
        referencias: Path,
    ) -> list[dict[str, str]]:
        """Construye una lista de permisos cerrada para una sesión Extractor."""

        scripts_ref = scripts.as_posix()
        referencias_ref = referencias.as_posix()
        comandos = cls._crear_comandos_autorizados(
            archivo,
            directorio_trabajo,
            scripts,
        )

        permisos = [
            {"action": "*", "resource": "*", "effect": "deny"},
            {
                "action": "external_directory",
                "resource": f"{scripts_ref}/*",
                "effect": "allow",
            },
            {
                "action": "external_directory",
                "resource": f"{referencias_ref}/*",
                "effect": "allow",
            },
            {
                "action": "read",
                "resource": f"{scripts_ref}/*.py",
                "effect": "allow",
            },
            {
                "action": "read",
                "resource": f"{referencias_ref}/*.md",
                "effect": "allow",
            },
            {
                "action": "read",
                "resource": archivo.name,
                "effect": "allow",
            },
            {
                "action": "read",
                "resource": archivo.as_posix(),
                "effect": "allow",
            },
            {
                "action": "read",
                "resource": f"{archivo.stem}.estado.json",
                "effect": "allow",
            },
            {
                "action": "read",
                "resource": f"{archivo.stem}.json",
                "effect": "allow",
            },
            {
                "action": "read",
                "resource": "borrador*.json",
                "effect": "allow",
            },
            {
                "action": "edit",
                "resource": "borrador*.json",
                "effect": "allow",
            },
        ]
        permisos.extend(
            {
                "action": "shell",
                "resource": comando,
                "effect": "allow",
            }
            for comando in comandos
        )
        return permisos

    @classmethod
    def _crear_comandos_autorizados(
        cls,
        archivo: Path,
        directorio_trabajo: Path,
        scripts: Path,
    ) -> list[str]:
        """Devuelve solo las invocaciones previstas por el flujo del Extractor."""

        interprete = cls._citar_argumento(sys.executable)
        archivo_comando = cls._citar_argumento(str(archivo))
        borrador_comando = cls._citar_argumento(
            str(directorio_trabajo / "borrador.json")
        )
        comodin_comando = '"*"'

        def prefijo(nombre_script: str) -> str:
            ruta_script = cls._citar_argumento(str(scripts / nombre_script))
            return f"& {interprete} {ruta_script}"

        estado = prefijo("estado.py")
        preextraer = prefijo("preextraer.py")
        volcar = prefijo("volcar_hoja.py")
        return [
            f"{estado} init {archivo_comando}",
            f"{estado} siguiente {archivo_comando}",
            (
                f"{estado} guardar {archivo_comando} {comodin_comando} "
                f"{borrador_comando}"
            ),
            (
                f"{estado} error {archivo_comando} {comodin_comando} "
                f"{comodin_comando}"
            ),
            f"{estado} resumen {archivo_comando}",
            (
                f"{preextraer} {archivo_comando} {comodin_comando} "
                f"{borrador_comando}"
            ),
            f"{volcar} {archivo_comando} {comodin_comando}",
            f"{volcar} {archivo_comando} {comodin_comando} --desde *",
            f"{volcar} {archivo_comando} {comodin_comando} --hasta *",
            (
                f"{volcar} {archivo_comando} {comodin_comando} "
                "--desde * --hasta *"
            ),
        ]

    @staticmethod
    def _citar_argumento(argumento: str) -> str:
        """Cita una ruta para los comandos PowerShell del perfil de pruebas."""

        citado = subprocess.list2cmdline([argumento])
        if citado.startswith('"'):
            return citado
        return f'"{citado}"'

    def _obtener_credenciales(self) -> tuple[httpx.URL, str]:
        """Valida la configuración antes de iniciar una conexión."""

        url_configurada = self._configuracion.opencode_url
        password_configurada = self._configuracion.opencode_password
        if not url_configurada or not url_configurada.strip():
            raise ValueError("La variable OPENCODE_URL es obligatoria.")
        if password_configurada is None or not password_configurada.get_secret_value():
            raise ValueError("La variable OPENCODE_PASSWORD es obligatoria.")

        try:
            url = httpx.URL(url_configurada)
        except httpx.InvalidURL:
            raise ValueError(
                "La variable OPENCODE_URL debe ser una URL HTTP válida."
            ) from None
        if (
            url.scheme not in {"http", "https"}
            or not url.host
            or url.username
            or url.password
        ):
            raise ValueError(
                "La variable OPENCODE_URL debe ser una URL HTTP sin credenciales."
            )

        return url, password_configurada.get_secret_value()

    async def _leer_mensajes(
        self,
        cliente_http: httpx.AsyncClient,
        identificador_sesion: str,
        plazo: float,
    ) -> list[dict[str, Any]]:
        """Lee todos los mensajes del agente siguiendo las páginas de la API."""

        mensajes: list[dict[str, Any]] = []
        cursor: str | None = None

        while True:
            parametros = {"type": "assistant"}
            if cursor is None:
                parametros["order"] = "asc"
            else:
                parametros["cursor"] = cursor

            tiempo_restante = plazo - monotonic()
            if tiempo_restante <= 0:
                raise TimeoutError(
                    "OpenCode no devolvió el marcador de fin en 5 minutos."
                )
            try:
                respuesta = await cliente_http.get(
                    f"/api/session/{identificador_sesion}/message",
                    params=parametros,
                    timeout=tiempo_restante,
                )
            except httpx.TimeoutException as error:
                raise TimeoutError(
                    "OpenCode no devolvió el marcador de fin en 5 minutos."
                ) from error
            respuesta.raise_for_status()
            contenido = self._leer_objeto(respuesta)
            pagina = contenido.get("data")
            paginacion = contenido.get("cursor")
            if not isinstance(pagina, list) or not isinstance(paginacion, dict):
                raise ValueError("La respuesta de mensajes de OpenCode no es válida.")
            if not all(isinstance(mensaje, dict) for mensaje in pagina):
                raise ValueError("La lista de mensajes de OpenCode no es válida.")

            mensajes.extend(pagina)
            siguiente_cursor = paginacion.get("next")
            if siguiente_cursor is None:
                return mensajes
            if not isinstance(siguiente_cursor, str) or not siguiente_cursor:
                raise ValueError("El cursor de mensajes de OpenCode no es válido.")
            cursor = siguiente_cursor

    @staticmethod
    def _leer_objeto(respuesta: httpx.Response) -> dict[str, Any]:
        """Decodifica una respuesta JSON con un objeto en la raíz."""

        try:
            contenido = respuesta.json()
        except json.JSONDecodeError as error:
            raise ValueError(
                "OpenCode devolvió una respuesta que no es JSON."
            ) from error
        if not isinstance(contenido, dict):
            raise ValueError("La respuesta JSON de OpenCode debe ser un objeto.")
        return contenido

    @staticmethod
    def _extraer_texto(mensaje: dict[str, Any]) -> str | None:
        """Concatena las partes de texto de un mensaje del agente."""

        if mensaje.get("type") != "assistant":
            return None

        contenido = mensaje.get("content")
        if not isinstance(contenido, list):
            raise ValueError("El mensaje del agente no contiene una lista de partes.")

        partes_texto: list[str] = []
        for parte in contenido:
            if not isinstance(parte, dict):
                raise ValueError("El mensaje del agente contiene una parte inválida.")
            if parte.get("type") == "text":
                texto = parte.get("text")
                if not isinstance(texto, str):
                    raise ValueError("La parte de texto del agente no es válida.")
                partes_texto.append(texto)

        return "".join(partes_texto) if partes_texto else None
