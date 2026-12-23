"""Cliente HTTP para ejecutar agentes mediante la API V2 de OpenCode."""

import json
from asyncio import sleep
from time import monotonic
from typing import Any
from urllib.parse import quote

import httpx

from servidor.app.agentes.esquemas import SalidaAgente
from servidor.app.config import Settings, settings


INTERVALO_CONSULTA_SEGUNDOS = 0.5
TIEMPO_MAXIMO_ESPERA_SEGUNDOS = 300
CLAVE_CONSOLIDADO = "pendientes_confirmar"
MARCADOR_FIN = "informacion extraida"


class ClienteOpenCode:
    """Ejecuta un agente remoto y devuelve su resultado consolidado validado."""

    def __init__(
        self,
        configuracion: Settings | None = None,
        transporte: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._configuracion = configuracion or settings
        self._transporte = transporte

    async def ejecutar_agente(
        self,
        nombre_agente: str,
        entrada: str,
    ) -> SalidaAgente:
        """Ejecuta el flujo V2 y devuelve el JSON consolidado validado."""

        url, password = self._obtener_credenciales()
        async with httpx.AsyncClient(
            base_url=url,
            auth=("opencode", password),
            transport=self._transporte,
        ) as cliente_http:
            respuesta_sesion = await cliente_http.post(
                "/api/session",
                json={"agent": nombre_agente},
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
            respuesta_prompt = await cliente_http.post(
                f"/api/session/{ruta_sesion}/prompt",
                json={"text": entrada},
            )
            respuesta_prompt.raise_for_status()

            candidatos: dict[str, dict[str, Any]] = {}
            plazo = monotonic() + TIEMPO_MAXIMO_ESPERA_SEGUNDOS
            marcador_recibido = False

            while monotonic() < plazo and not marcador_recibido:
                mensajes = await self._leer_mensajes(
                    cliente_http,
                    ruta_sesion,
                    plazo,
                )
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
                    if CLAVE_CONSOLIDADO in contenido:
                        identificador = mensaje.get("id")
                        if not isinstance(identificador, str) or not identificador:
                            raise ValueError(
                                "El mensaje consolidado no tiene identificador."
                            )
                        candidatos[identificador] = contenido

                if marcador_recibido:
                    break

                tiempo_restante = plazo - monotonic()
                if tiempo_restante <= 0:
                    break
                await sleep(min(INTERVALO_CONSULTA_SEGUNDOS, tiempo_restante))

            if not marcador_recibido:
                raise TimeoutError(
                    "OpenCode no devolvió el marcador de fin en 5 minutos."
                )
            if len(candidatos) != 1:
                raise ValueError(
                    "OpenCode debe devolver exactamente un JSON consolidado."
                )

            consolidado = next(iter(candidatos.values()))
            return SalidaAgente.model_validate(consolidado)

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
