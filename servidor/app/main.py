"""Punto de entrada FastAPI para el prototipo local."""

import ipaddress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from servidor.app.api.sp_partes import router
from servidor.app.config import Settings, settings
from servidor.app.servicios.parte_service import (
    MAXIMO_BYTES_ARCHIVO,
    ClienteExtractor,
)


MARGEN_MULTIPART_BYTES = 64_000
MAXIMO_BYTES_CUERPO = MAXIMO_BYTES_ARCHIVO + MARGEN_MULTIPART_BYTES
RUTA_CARGA_PARTES = "/api/v1/partes"


class ProteccionCargaMiddleware:
    """Restringe la ruta de carga y limita su cuerpo antes del parseo."""

    def __init__(self, app: ASGIApp, configuracion: Settings) -> None:
        self._app = app
        self._configuracion = configuracion

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path") != RUTA_CARGA_PARTES
        ):
            await self._app(scope, receive, send)
            return

        if (
            not self._configuracion.modo_pruebas
            or not self._origen_es_loopback(scope)
        ):
            await self._responder(
                scope,
                receive,
                send,
                403,
                "acceso_no_permitido",
                "La carga solo esta habilitada en modo local de pruebas.",
            )
            return

        longitud = self._obtener_longitud(scope)
        if longitud is not None:
            if longitud < 0:
                await self._responder(
                    scope,
                    receive,
                    send,
                    400,
                    "longitud_invalida",
                    "La longitud de la solicitud no es valida.",
                )
                return
            if longitud > MAXIMO_BYTES_CUERPO:
                await self._responder_cuerpo_grande(scope, receive, send)
                return

        mensajes: list[Message] = []
        bytes_recibidos = 0
        while True:
            mensaje = await receive()
            if mensaje["type"] == "http.disconnect":
                mensajes.append(mensaje)
                break
            if mensaje["type"] != "http.request":
                mensajes.append(mensaje)
                continue

            bytes_recibidos += len(mensaje.get("body", b""))
            if bytes_recibidos > MAXIMO_BYTES_CUERPO:
                await self._responder_cuerpo_grande(scope, receive, send)
                return

            mensajes.append(mensaje)
            if not mensaje.get("more_body", False):
                break

        posicion = 0

        async def recibir_cuerpo_limitado() -> Message:
            nonlocal posicion
            if posicion < len(mensajes):
                mensaje = mensajes[posicion]
                posicion += 1
                return mensaje
            return {"type": "http.request", "body": b"", "more_body": False}

        await self._app(scope, recibir_cuerpo_limitado, send)

    @staticmethod
    def _obtener_longitud(scope: Scope) -> int | None:
        for nombre, valor in scope.get("headers", []):
            if nombre.lower() == b"content-length":
                try:
                    return int(valor)
                except ValueError:
                    return -1
        return None

    @staticmethod
    def _origen_es_loopback(scope: Scope) -> bool:
        cliente = scope.get("client")
        if not cliente:
            return False
        try:
            direccion = ipaddress.ip_address(cliente[0])
        except ValueError:
            return False

        direccion_mapeada = getattr(direccion, "ipv4_mapped", None)
        if direccion_mapeada is not None:
            return direccion_mapeada.is_loopback
        return direccion.is_loopback

    async def _responder_cuerpo_grande(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        await self._responder(
            scope,
            receive,
            send,
            413,
            "cuerpo_demasiado_grande",
            "El cuerpo de la solicitud supera el limite permitido.",
        )

    @staticmethod
    async def _responder(
        scope: Scope,
        receive: Receive,
        send: Send,
        estado: int,
        codigo: str,
        mensaje: str,
    ) -> None:
        respuesta = JSONResponse(
            status_code=estado,
            content={"codigo": codigo, "mensaje": mensaje},
        )
        await respuesta(scope, receive, send)


def crear_app(
    configuracion: Settings | None = None,
    cliente: ClienteExtractor | None = None,
) -> FastAPI:
    """Construye la aplicacion sin inicializar ni conectar PostgreSQL."""

    if configuracion is None:
        configuracion = settings
    aplicacion = FastAPI(
        title="Sistema de Flujo de Informacion Operacional",
        version="1.0.0",
    )
    aplicacion.state.configuracion = configuracion
    aplicacion.state.cliente_extractor = cliente
    aplicacion.add_middleware(
        ProteccionCargaMiddleware,
        configuracion=configuracion,
    )
    aplicacion.include_router(router)

    @aplicacion.exception_handler(RequestValidationError)
    async def manejar_peticion_invalida(
        request: Request,
        error: RequestValidationError,
    ) -> JSONResponse:
        del request, error
        return JSONResponse(
            status_code=400,
            content={
                "codigo": "peticion_invalida",
                "mensaje": (
                    "La solicitud debe incluir un archivo en el campo archivo."
                ),
            },
        )

    return aplicacion


app = crear_app()
