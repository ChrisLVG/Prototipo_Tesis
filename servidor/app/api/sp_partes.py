"""Rutas HTTP para la carga de partes operacionales."""

import logging

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from servidor.app.agentes.esquemas import SalidaAgente
from servidor.app.servicios.parte_service import (
    ArchivoParteDemasiadoGrande,
    ArchivoParteInvalido,
    ErrorExtraccionParte,
    procesar_parte,
)


logger = logging.getLogger(__name__)
router = APIRouter()


class RespuestaError(BaseModel):
    """Formato JSON comun para errores del endpoint."""

    codigo: str
    mensaje: str


@router.post(
    "/api/v1/partes",
    response_model=SalidaAgente,
    responses={
        400: {"model": RespuestaError, "description": "Archivo invalido"},
        403: {"model": RespuestaError, "description": "Carga no autorizada"},
        413: {"model": RespuestaError, "description": "Carga demasiado grande"},
        502: {"model": RespuestaError, "description": "Fallo del extractor"},
        500: {"model": RespuestaError, "description": "Fallo de almacenamiento"},
    },
)
async def crear_parte(
    request: Request,
    archivo: UploadFile = File(...),
) -> SalidaAgente | JSONResponse:
    """Recibe el XLSX y delega su procesamiento al servicio."""

    configuracion = request.app.state.configuracion
    cliente = request.app.state.cliente_extractor

    try:
        return await procesar_parte(
            archivo,
            configuracion.directorio_partes,
            cliente,
        )
    except ArchivoParteDemasiadoGrande:
        return _crear_error(
            413,
            "archivo_demasiado_grande",
            "El archivo supera el limite de 20 000 000 bytes.",
        )
    except ArchivoParteInvalido:
        return _crear_error(
            400,
            "archivo_invalido",
            "El archivo debe ser un libro XLSX valido.",
        )
    except ErrorExtraccionParte:
        return _crear_error(
            502,
            "fallo_extractor",
            "No se pudo completar la extraccion del parte.",
        )
    except OSError:
        logger.exception("No se pudo almacenar el parte recibido.")
        return _crear_error(
            500,
            "fallo_almacenamiento",
            "No se pudo guardar el archivo del parte.",
        )


def _crear_error(estado: int, codigo: str, mensaje: str) -> JSONResponse:
    """Construye la respuesta de error sin exponer detalles internos."""

    return JSONResponse(
        status_code=estado,
        content={"codigo": codigo, "mensaje": mensaje},
    )
