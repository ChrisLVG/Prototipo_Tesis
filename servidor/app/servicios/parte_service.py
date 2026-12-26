"""Recepcion y almacenamiento aislado de partes Excel."""

import asyncio
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile
from typing import Protocol

from fastapi import UploadFile
import httpx
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import ValidationError

from servidor.app.agentes.cliente_opencode import ClienteOpenCode
from servidor.app.agentes.esquemas import SalidaAgente


MAXIMO_BYTES_ARCHIVO = 20_000_000
TAMANO_BLOQUE = 64 * 1024
ENTRADA_EXTRACTOR = (
    "Procesa el archivo Excel adjunto "
    "En un mensaje separado, "
    'escribe exactamente "informacion extraida".'
)
NOMBRES_SISTEMA_RESERVADOS = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{numero}" for numero in range(1, 10)),
    *(f"LPT{numero}" for numero in range(1, 10)),
}
_BLOQUEOS_CARGA: dict[str, tuple[asyncio.Lock, int]] = {}
_GUARDIA_BLOQUEOS = threading.Lock()


class ArchivoParteInvalido(ValueError):
    """Indica que el nombre o contenido de la carga no es aceptable."""


class ArchivoParteDemasiadoGrande(ArchivoParteInvalido):
    """Indica que el archivo supera el maximo permitido."""


class ArchivoXlsxInvalido(ArchivoParteInvalido):
    """Indica que el contenido no es un libro XLSX valido."""


class ErrorExtraccionParte(RuntimeError):
    """Indica que OpenCode no pudo producir un consolidado valido."""


class ClienteExtractor(Protocol):
    """Contrato minimo del adaptador de extraccion."""

    async def ejecutar_agente_con_archivo(
        self,
        nombre_agente: str,
        entrada: str,
        ruta_archivo: Path,
        directorio_trabajo: Path,
    ) -> SalidaAgente:
        """Ejecuta el Extractor y devuelve su salida validada."""


@dataclass(frozen=True)
class ArchivoRecibido:
    """Representa una carga validada antes de persistirla por SHA-256."""

    ruta_temporal: Path
    nombre_archivo: str
    sha256: str
    tamano: int


@dataclass(frozen=True)
class CargaPreparada:
    """Rutas del original inmutable y de la copia de trabajo aislada."""

    sha256: str
    nombre_archivo: str
    ruta_original: Path
    directorio_trabajo: Path
    ruta_archivo_trabajo: Path
    ruta_consolidado: Path


async def procesar_parte(
    archivo: UploadFile,
    directorio_partes: Path,
    cliente: ClienteExtractor | None = None,
) -> SalidaAgente:
    """Procesa una carga, reutilizando resultados y artefactos por SHA-256."""

    recibido = await recibir_archivo(archivo, directorio_partes)
    try:
        async with _bloquear_carga(recibido.sha256):
            carga = preparar_carga(recibido, directorio_partes)
            consolidado_existente = _leer_consolidado(carga.ruta_consolidado)
            if consolidado_existente is not None:
                return consolidado_existente

            adaptador = (
                cliente if cliente is not None else ClienteOpenCode()
            )
            try:
                resultado_agente = await adaptador.ejecutar_agente_con_archivo(
                    "extractor",
                    ENTRADA_EXTRACTOR,
                    carga.ruta_archivo_trabajo,
                    carga.directorio_trabajo,
                )
                resultado = SalidaAgente.model_validate(resultado_agente)
            except (
                httpx.HTTPError,
                OSError,
                TimeoutError,
                ValueError,
            ) as error:
                raise ErrorExtraccionParte(
                    "No se pudo completar la extraccion del parte."
                ) from error

            _guardar_consolidado(carga.ruta_consolidado, resultado)
            return resultado
    finally:
        if recibido.ruta_temporal.exists():
            recibido.ruta_temporal.unlink()


@asynccontextmanager
async def _bloquear_carga(sha256: str) -> AsyncGenerator[None, None]:
    """Serializa las extracciones simultaneas del mismo contenido."""

    with _GUARDIA_BLOQUEOS:
        registro = _BLOQUEOS_CARGA.get(sha256)
        if registro is None:
            bloqueo = asyncio.Lock()
            referencias = 1
        else:
            bloqueo, referencias = registro
            referencias += 1
        _BLOQUEOS_CARGA[sha256] = (bloqueo, referencias)

    try:
        async with bloqueo:
            yield
    finally:
        with _GUARDIA_BLOQUEOS:
            bloqueo_actual, referencias = _BLOQUEOS_CARGA[sha256]
            if referencias == 1:
                del _BLOQUEOS_CARGA[sha256]
            else:
                _BLOQUEOS_CARGA[sha256] = (
                    bloqueo_actual,
                    referencias - 1,
                )


def _leer_consolidado(ruta: Path) -> SalidaAgente | None:
    """Devuelve el resultado previo solo si sigue cumpliendo el esquema."""

    if not ruta.is_file():
        return None

    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None

    documento = contenido.get("documento") if isinstance(contenido, dict) else None
    if not isinstance(documento, dict) or (
        "hoja" in documento or "modulo" in documento
    ):
        return None

    try:
        return SalidaAgente.model_validate(contenido)
    except ValidationError:
        return None


def _guardar_consolidado(ruta: Path, salida: SalidaAgente) -> None:
    """Guarda el consolidado validado mediante reemplazo atomico."""

    contenido = json.dumps(
        salida.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
    )
    ruta_temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".consolidado-",
            suffix=".tmp",
            dir=ruta.parent,
            delete=False,
        ) as temporal:
            ruta_temporal = Path(temporal.name)
            temporal.write(contenido)
        os.replace(ruta_temporal, ruta)
    finally:
        if ruta_temporal is not None and ruta_temporal.exists():
            ruta_temporal.unlink()


async def recibir_archivo(
    archivo: UploadFile,
    directorio_partes: Path,
) -> ArchivoRecibido:
    """Valida una carga y la escribe temporalmente calculando su SHA-256."""

    ruta_temporal: Path | None = None
    recepcion_completa = False

    try:
        nombre_archivo = _obtener_nombre_seguro(archivo.filename)
        directorio_partes.mkdir(parents=True, exist_ok=True)

        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".carga-",
            suffix=".xlsx",
            dir=directorio_partes,
            delete=False,
        ) as temporal:
            ruta_temporal = Path(temporal.name)
            resumen = hashlib.sha256()
            tamano = 0

            while bloque := await archivo.read(TAMANO_BLOQUE):
                if tamano + len(bloque) > MAXIMO_BYTES_ARCHIVO:
                    raise ArchivoParteDemasiadoGrande(
                        "El archivo supera el limite de 20 000 000 bytes."
                    )
                temporal.write(bloque)
                resumen.update(bloque)
                tamano += len(bloque)

        validar_archivo_xlsx(ruta_temporal)
        await archivo.close()
        recepcion_completa = True
        return ArchivoRecibido(
            ruta_temporal=ruta_temporal,
            nombre_archivo=nombre_archivo,
            sha256=resumen.hexdigest(),
            tamano=tamano,
        )
    finally:
        if not recepcion_completa:
            try:
                await archivo.close()
            finally:
                if ruta_temporal is not None and ruta_temporal.exists():
                    ruta_temporal.unlink()


def validar_archivo_xlsx(ruta: Path) -> None:
    """Abre y cierra el libro en modo de solo lectura para validar el XLSX."""

    try:
        libro = load_workbook(ruta, read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, ValueError) as error:
        raise ArchivoXlsxInvalido(
            "El contenido no es un libro XLSX valido."
        ) from error
    libro.close()


def preparar_carga(
    recibido: ArchivoRecibido,
    directorio_partes: Path,
) -> CargaPreparada:
    """Persiste el original y prepara una copia separada para el Extractor."""

    directorio_carga = directorio_partes / recibido.sha256
    directorio_original = directorio_carga / "original"
    directorio_trabajo = directorio_carga / "trabajo"
    directorio_original.mkdir(parents=True, exist_ok=True)
    directorio_trabajo.mkdir(parents=True, exist_ok=True)

    originales = list(directorio_original.glob("*.xlsx"))
    if len(originales) > 1:
        raise ArchivoParteInvalido(
            "El almacenamiento contiene varios originales para el mismo hash."
        )

    if originales:
        ruta_original = originales[0]
        if _calcular_sha256(ruta_original) != recibido.sha256:
            raise ArchivoParteInvalido(
                "El original almacenado no coincide con su SHA-256."
            )
        nombre_archivo = ruta_original.name
    else:
        nombre_archivo = recibido.nombre_archivo
        ruta_original = directorio_original / nombre_archivo
        _copiar_atomico(recibido.ruta_temporal, ruta_original)

    ruta_archivo_trabajo = directorio_trabajo / nombre_archivo
    archivos_trabajo = list(directorio_trabajo.glob("*.xlsx"))
    if any(ruta != ruta_archivo_trabajo for ruta in archivos_trabajo):
        raise ArchivoParteInvalido(
            "El directorio de trabajo contiene otro archivo Excel."
        )
    if ruta_archivo_trabajo.exists():
        if _calcular_sha256(ruta_archivo_trabajo) != recibido.sha256:
            raise ArchivoParteInvalido(
                "La copia de trabajo no coincide con el original."
            )
    else:
        _copiar_atomico(ruta_original, ruta_archivo_trabajo)

    return CargaPreparada(
        sha256=recibido.sha256,
        nombre_archivo=nombre_archivo,
        ruta_original=ruta_original,
        directorio_trabajo=directorio_trabajo,
        ruta_archivo_trabajo=ruta_archivo_trabajo,
        ruta_consolidado=directorio_trabajo / f"{Path(nombre_archivo).stem}.json",
    )


def _obtener_nombre_seguro(nombre: str | None) -> str:
    """Reduce el nombre de cliente a un nombre base XLSX seguro."""

    if nombre is None or not nombre.strip():
        raise ArchivoParteInvalido("El nombre del archivo es obligatorio.")

    nombre_base = nombre.replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    nombre_seguro = re.sub(r'[<>:"|?*\x00-\x1f]', "_", nombre_base).rstrip(" .")
    if not nombre_seguro or Path(nombre_seguro).suffix.casefold() != ".xlsx":
        raise ArchivoParteInvalido(
            "Solo se aceptan archivos con extension .xlsx."
        )

    if Path(nombre_seguro).stem.upper() in NOMBRES_SISTEMA_RESERVADOS:
        nombre_seguro = f"_{nombre_seguro}"
    return nombre_seguro


def _calcular_sha256(ruta: Path) -> str:
    """Calcula el SHA-256 de un archivo leyendo bloques pequeños."""

    resumen = hashlib.sha256()
    with ruta.open("rb") as archivo:
        while bloque := archivo.read(TAMANO_BLOQUE):
            resumen.update(bloque)
    return resumen.hexdigest()


def _copiar_atomico(origen: Path, destino: Path) -> None:
    """Copia un archivo sin dejar un destino parcial si ocurre un fallo."""

    ruta_temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".copia-",
            suffix=".tmp",
            dir=destino.parent,
            delete=False,
        ) as temporal:
            ruta_temporal = Path(temporal.name)
            with origen.open("rb") as entrada:
                shutil.copyfileobj(entrada, temporal)
        os.replace(ruta_temporal, destino)
    finally:
        if ruta_temporal is not None and ruta_temporal.exists():
            ruta_temporal.unlink()
