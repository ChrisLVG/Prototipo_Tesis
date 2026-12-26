import asyncio
import hashlib
import json
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from fastapi import UploadFile
from openpyxl import Workbook

from servidor.app.agentes.esquemas import SalidaAgente
from servidor.app.config import Settings
from servidor.app.main import crear_app
from servidor.app.servicios.parte_service import (
    MAXIMO_BYTES_ARCHIVO,
    ArchivoParteDemasiadoGrande,
    ArchivoParteInvalido,
    ArchivoXlsxInvalido,
    ErrorExtraccionParte,
    preparar_carga,
    procesar_parte,
    recibir_archivo,
)


def _crear_xlsx_ficticio() -> bytes:
    libro = Workbook()
    libro.active["A1"] = "dato ficticio"
    contenido = BytesIO()
    libro.save(contenido)
    return contenido.getvalue()


def _crear_subida(nombre: str, contenido: bytes) -> UploadFile:
    return UploadFile(filename=nombre, file=BytesIO(contenido))


async def _invocar_sin_consumir_cuerpo(
    app: object,
    host: str,
    reenviado: str | None = None,
) -> tuple[int, dict[str, str], int]:
    lecturas = 0
    respuestas: list[dict[str, object]] = []
    cabeceras = [
        (b"content-type", b"multipart/form-data; boundary=prueba"),
    ]
    if reenviado is not None:
        cabeceras.append((b"x-forwarded-for", reenviado.encode()))

    async def recibir() -> dict[str, object]:
        nonlocal lecturas
        lecturas += 1
        return {
            "type": "http.request",
            "body": b"cuerpo que no debe leerse",
            "more_body": False,
        }

    async def enviar(mensaje: dict[str, object]) -> None:
        respuestas.append(mensaje)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/partes",
        "raw_path": b"/api/v1/partes",
        "query_string": b"",
        "root_path": "",
        "headers": cabeceras,
        "client": (host, 12345),
        "server": ("test", 80),
    }

    await app(scope, recibir, enviar)
    inicio = next(
        mensaje
        for mensaje in respuestas
        if mensaje["type"] == "http.response.start"
    )
    cuerpo = b"".join(
        mensaje.get("body", b"")
        for mensaje in respuestas
        if mensaje["type"] == "http.response.body"
    )
    return inicio["status"], json.loads(cuerpo), lecturas


def _crear_salida_agente() -> SalidaAgente:
    return SalidaAgente.model_validate(
        {
            "documento": {
                "hojas": [{"nombre": "Produccion"}],
                "archivo": "parte-primero.xlsx",
            },
            "pendientes_confirmar": [],
            "origen": "primera extraccion",
        }
    )


class ClienteSimulado:
    def __init__(self, salida: SalidaAgente) -> None:
        self.salida = salida
        self.llamadas: list[tuple[str, str, Path, Path]] = []

    async def ejecutar_agente_con_archivo(
        self,
        nombre_agente: str,
        entrada: str,
        ruta_archivo: Path,
        directorio_trabajo: Path,
    ) -> SalidaAgente:
        self.llamadas.append(
            (nombre_agente, entrada, ruta_archivo, directorio_trabajo)
        )
        (directorio_trabajo / "hoja.json").write_text(
            '{"documento":{"hoja":"Produccion"}}',
            encoding="utf-8",
        )
        return self.salida


@pytest.mark.asyncio
async def test_openapi_documenta_carga_multipart_y_salida() -> None:
    aplicacion = crear_app(Settings(_env_file=None))
    transporte = httpx.ASGITransport(
        app=aplicacion,
        client=("127.0.0.1", 12345),
    )
    async with httpx.AsyncClient(
        transport=transporte,
        base_url="http://test",
    ) as cliente_http:
        respuesta_openapi = await cliente_http.get("/openapi.json")
        respuesta_swagger = await cliente_http.get("/docs")

    assert respuesta_openapi.status_code == 200
    assert respuesta_swagger.status_code == 200
    operacion = respuesta_openapi.json()["paths"]["/api/v1/partes"]["post"]
    cuerpo = operacion["requestBody"]["content"]["multipart/form-data"]["schema"]
    esquema_cuerpo = respuesta_openapi.json()["components"]["schemas"][
        cuerpo["$ref"].rsplit("/", maxsplit=1)[-1]
    ]
    respuesta = operacion["responses"]["200"]["content"]["application/json"][
        "schema"
    ]

    assert esquema_cuerpo["required"] == ["archivo"]
    esquema_archivo = esquema_cuerpo["properties"]["archivo"]
    assert esquema_archivo["type"] == "string"
    assert esquema_archivo["format"] == "binary"
    assert esquema_archivo["title"] == "Archivo"
    assert respuesta["$ref"].endswith("/SalidaAgente")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("modo_pruebas", "host", "reenviado"),
    [
        (False, "127.0.0.1", None),
        (True, "192.0.2.10", "127.0.0.1"),
    ],
)
async def test_endpoint_rechaza_antes_de_leer_si_no_es_local_habilitado(
    tmp_path: Path,
    modo_pruebas: bool,
    host: str,
    reenviado: str | None,
) -> None:
    aplicacion = crear_app(
        Settings(
            modo_pruebas=modo_pruebas,
            directorio_partes=tmp_path,
            _env_file=None,
        ),
        ClienteSimulado(_crear_salida_agente()),
    )

    estado, cuerpo, lecturas = await _invocar_sin_consumir_cuerpo(
        aplicacion,
        host,
        reenviado,
    )

    assert estado == 403
    assert cuerpo == {
        "codigo": "acceso_no_permitido",
        "mensaje": "La carga solo esta habilitada en modo local de pruebas.",
    }
    assert lecturas == 0


@pytest.mark.asyncio
async def test_endpoint_devuelve_solo_consolidado_validado(
    tmp_path: Path,
) -> None:
    salida = _crear_salida_agente()
    cliente_simulado = ClienteSimulado(salida)
    aplicacion = crear_app(
        Settings(
            modo_pruebas=True,
            directorio_partes=tmp_path,
            _env_file=None,
        ),
        cliente_simulado,
    )
    transporte = httpx.ASGITransport(
        app=aplicacion,
        client=("127.0.0.1", 12345),
    )

    async with httpx.AsyncClient(
        transport=transporte,
        base_url="http://test",
    ) as cliente_http:
        respuesta = await cliente_http.post(
            "/api/v1/partes",
            files={
                "archivo": (
                    "parte.xlsx",
                    _crear_xlsx_ficticio(),
                    "application/vnd.openxmlformats-officedocument"
                    ".spreadsheetml.sheet",
                )
            },
        )

    assert respuesta.status_code == 200
    assert respuesta.json() == salida.model_dump(mode="json")
    assert len(cliente_simulado.llamadas) == 1


@pytest.mark.asyncio
async def test_endpoint_devuelve_errores_comunes_para_archivo_y_agente(
    tmp_path: Path,
) -> None:
    cliente_simulado = ClienteSimulado(_crear_salida_agente())
    aplicacion = crear_app(
        Settings(
            modo_pruebas=True,
            directorio_partes=tmp_path,
            _env_file=None,
        ),
        cliente_simulado,
    )
    transporte = httpx.ASGITransport(
        app=aplicacion,
        client=("127.0.0.1", 12345),
    )

    async with httpx.AsyncClient(
        transport=transporte,
        base_url="http://test",
    ) as cliente_http:
        sin_archivo = await cliente_http.post(
            "/api/v1/partes",
            data={"campo": "sin archivo"},
        )
        invalido = await cliente_http.post(
            "/api/v1/partes",
            files={"archivo": ("parte.xls", b"contenido ficticio")},
        )
        corrupto = await cliente_http.post(
            "/api/v1/partes",
            files={"archivo": ("parte.xlsx", b"contenido ficticio")},
        )

    assert sin_archivo.status_code == 400
    assert sin_archivo.json()["codigo"] == "peticion_invalida"
    assert invalido.status_code == 400
    assert invalido.json()["codigo"] == "archivo_invalido"
    assert corrupto.status_code == 400
    assert corrupto.json()["codigo"] == "archivo_invalido"
    assert cliente_simulado.llamadas == []


@pytest.mark.asyncio
async def test_endpoint_devuelve_502_si_falla_opencode(
    tmp_path: Path,
) -> None:
    class ClienteFallido:
        async def ejecutar_agente_con_archivo(
            self,
            nombre_agente: str,
            entrada: str,
            ruta_archivo: Path,
            directorio_trabajo: Path,
        ) -> SalidaAgente:
            assert nombre_agente == "extractor"
            assert entrada
            assert ruta_archivo.is_file()
            assert directorio_trabajo.is_dir()
            raise httpx.ConnectError("opencode no disponible")

    aplicacion = crear_app(
        Settings(
            modo_pruebas=True,
            directorio_partes=tmp_path,
            _env_file=None,
        ),
        ClienteFallido(),
    )
    transporte = httpx.ASGITransport(
        app=aplicacion,
        client=("127.0.0.1", 12345),
    )

    async with httpx.AsyncClient(
        transport=transporte,
        base_url="http://test",
    ) as cliente_http:
        respuesta = await cliente_http.post(
            "/api/v1/partes",
            files={
                "archivo": (
                    "parte.xlsx",
                    _crear_xlsx_ficticio(),
                    "application/vnd.openxmlformats-officedocument"
                    ".spreadsheetml.sheet",
                )
            },
        )

    assert respuesta.status_code == 502
    assert respuesta.json() == {
        "codigo": "fallo_extractor",
        "mensaje": "No se pudo completar la extraccion del parte.",
    }


@pytest.mark.asyncio
async def test_endpoint_rechaza_sobrelimite_del_archivo_con_413(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "servidor.app.servicios.parte_service.MAXIMO_BYTES_ARCHIVO",
        10,
    )
    aplicacion = crear_app(
        Settings(
            modo_pruebas=True,
            directorio_partes=tmp_path,
            _env_file=None,
        ),
        ClienteSimulado(_crear_salida_agente()),
    )
    transporte = httpx.ASGITransport(
        app=aplicacion,
        client=("127.0.0.1", 12345),
    )

    async with httpx.AsyncClient(
        transport=transporte,
        base_url="http://test",
    ) as cliente_http:
        respuesta = await cliente_http.post(
            "/api/v1/partes",
            files={
                "archivo": (
                    "parte.xlsx",
                    _crear_xlsx_ficticio(),
                    "application/vnd.openxmlformats-officedocument"
                    ".spreadsheetml.sheet",
                )
            },
        )

    assert respuesta.status_code == 413
    assert respuesta.json()["codigo"] == "archivo_demasiado_grande"


@pytest.mark.asyncio
async def test_middleware_limita_cuerpo_aunque_no_haya_content_length(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "servidor.app.main.MAXIMO_BYTES_CUERPO",
        32,
    )
    aplicacion = crear_app(
        Settings(
            modo_pruebas=True,
            directorio_partes=tmp_path,
            _env_file=None,
        ),
        ClienteSimulado(_crear_salida_agente()),
    )

    class CuerpoSinLongitud(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"x" * 20
            yield b"x" * 20

        async def aclose(self) -> None:
            return None

    transporte = httpx.ASGITransport(
        app=aplicacion,
        client=("127.0.0.1", 12345),
    )
    async with httpx.AsyncClient(
        transport=transporte,
        base_url="http://test",
    ) as cliente_http:
        respuesta = await cliente_http.post(
            "/api/v1/partes",
            content=CuerpoSinLongitud(),
            headers={"content-type": "application/octet-stream"},
        )

    assert respuesta.status_code == 413
    assert respuesta.json()["codigo"] == "cuerpo_demasiado_grande"


@pytest.mark.asyncio
async def test_procesar_parte_guarda_y_reutiliza_consolidado(
    tmp_path: Path,
) -> None:
    contenido = _crear_xlsx_ficticio()
    salida = _crear_salida_agente()
    cliente = ClienteSimulado(salida)

    primera = await procesar_parte(
        _crear_subida("parte-primero.xlsx", contenido),
        tmp_path,
        cliente,
    )
    repetida = await procesar_parte(
        _crear_subida("nombre-distinto.xlsx", contenido),
        tmp_path,
        cliente,
    )

    assert primera == salida
    assert repetida == salida
    assert len(cliente.llamadas) == 1
    nombre_agente, entrada, ruta_archivo, directorio_trabajo = (
        cliente.llamadas[0]
    )
    assert nombre_agente == "extractor"
    assert "consolidado" in entrada
    assert ruta_archivo.read_bytes() == contenido
    assert (directorio_trabajo / "hoja.json").is_file()
    consolidado = directorio_trabajo / "parte-primero.json"
    assert json.loads(consolidado.read_text(encoding="utf-8")) == salida.model_dump(
        mode="json"
    )
    assert len(list(tmp_path.glob(".carga-*.xlsx"))) == 0


@pytest.mark.asyncio
async def test_procesar_parte_no_reutiliza_json_por_hoja(
    tmp_path: Path,
) -> None:
    contenido = _crear_xlsx_ficticio()
    salida = _crear_salida_agente()
    cliente = ClienteSimulado(salida)
    await procesar_parte(
        _crear_subida("parte-primero.xlsx", contenido),
        tmp_path,
        cliente,
    )
    ruta_consolidado = (
        tmp_path
        / hashlib.sha256(contenido).hexdigest()
        / "trabajo"
        / "parte-primero.json"
    )
    datos_por_hoja = salida.model_dump(mode="json")
    datos_por_hoja["documento"]["hoja"] = "Produccion"
    ruta_consolidado.write_text(
        json.dumps(datos_por_hoja),
        encoding="utf-8",
    )

    resultado = await procesar_parte(
        _crear_subida("nombre-distinto.xlsx", contenido),
        tmp_path,
        cliente,
    )

    assert resultado == salida
    assert len(cliente.llamadas) == 2


@pytest.mark.asyncio
async def test_procesar_parte_reanuda_sin_borrar_artefactos_parciales(
    tmp_path: Path,
) -> None:
    contenido = _crear_xlsx_ficticio()
    recibido = await recibir_archivo(
        _crear_subida("parte-primero.xlsx", contenido),
        tmp_path,
    )
    carga = preparar_carga(recibido, tmp_path)
    recibido.ruta_temporal.unlink()
    artefacto = carga.directorio_trabajo / "estado-parcial.json"
    artefacto.write_text('{"estado":"completado"}', encoding="utf-8")
    carga.ruta_consolidado.write_text("{invalido", encoding="utf-8")
    cliente = ClienteSimulado(_crear_salida_agente())

    resultado = await procesar_parte(
        _crear_subida("nombre-de-reintento.xlsx", contenido),
        tmp_path,
        cliente,
    )

    assert resultado == cliente.salida
    assert len(cliente.llamadas) == 1
    assert carga.ruta_original.read_bytes() == contenido
    assert carga.ruta_archivo_trabajo.read_bytes() == contenido
    assert artefacto.read_text(encoding="utf-8") == '{"estado":"completado"}'
    assert json.loads(carga.ruta_consolidado.read_text(encoding="utf-8")) == (
        cliente.salida.model_dump(mode="json")
    )


@pytest.mark.asyncio
async def test_procesar_parte_serializa_cargas_concurrentes_del_mismo_hash(
    tmp_path: Path,
) -> None:
    class ClienteBloqueante(ClienteSimulado):
        def __init__(self, salida: SalidaAgente) -> None:
            super().__init__(salida)
            self.iniciada = asyncio.Event()
            self.liberar = asyncio.Event()

        async def ejecutar_agente_con_archivo(
            self,
            nombre_agente: str,
            entrada: str,
            ruta_archivo: Path,
            directorio_trabajo: Path,
        ) -> SalidaAgente:
            self.llamadas.append(
                (
                    nombre_agente,
                    entrada,
                    ruta_archivo,
                    directorio_trabajo,
                )
            )
            self.iniciada.set()
            await self.liberar.wait()
            return self.salida

    contenido = _crear_xlsx_ficticio()
    cliente = ClienteBloqueante(_crear_salida_agente())
    primera = asyncio.create_task(
        procesar_parte(
            _crear_subida("parte-primero.xlsx", contenido),
            tmp_path,
            cliente,
        )
    )
    await cliente.iniciada.wait()
    segunda = asyncio.create_task(
        procesar_parte(
            _crear_subida("nombre-distinto.xlsx", contenido),
            tmp_path,
            cliente,
        )
    )
    await asyncio.sleep(0)
    cliente.liberar.set()

    resultados = await asyncio.gather(primera, segunda)

    assert resultados == [cliente.salida, cliente.salida]
    assert len(cliente.llamadas) == 1


@pytest.mark.asyncio
async def test_procesar_parte_fallo_agente_conserva_original(
    tmp_path: Path,
) -> None:
    class ClienteFallido:
        async def ejecutar_agente_con_archivo(
            self,
            nombre_agente: str,
            entrada: str,
            ruta_archivo: Path,
            directorio_trabajo: Path,
        ) -> SalidaAgente:
            assert nombre_agente == "extractor"
            assert entrada
            assert ruta_archivo.is_file()
            assert directorio_trabajo.is_dir()
            raise httpx.ConnectError("opencode no disponible")

    contenido = _crear_xlsx_ficticio()

    with pytest.raises(ErrorExtraccionParte):
        await procesar_parte(
            _crear_subida("parte-fallida.xlsx", contenido),
            tmp_path,
            ClienteFallido(),
        )

    hash_archivo = hashlib.sha256(contenido).hexdigest()
    ruta_original = next((tmp_path / hash_archivo / "original").glob("*.xlsx"))
    assert ruta_original.read_bytes() == contenido
    assert not list((tmp_path / hash_archivo / "trabajo").glob("*.json"))
    assert not list(tmp_path.glob(".carga-*.xlsx"))


@pytest.mark.asyncio
async def test_procesar_parte_archivo_invalido_no_invoca_agente(
    tmp_path: Path,
) -> None:
    cliente = ClienteSimulado(_crear_salida_agente())

    with pytest.raises(ArchivoParteInvalido):
        await procesar_parte(
            _crear_subida("parte.xls", b"contenido ficticio"),
            tmp_path,
            cliente,
        )

    assert cliente.llamadas == []


@pytest.mark.asyncio
async def test_recibir_archivo_guarda_original_y_copia_aislada(
    tmp_path: Path,
) -> None:
    contenido = _crear_xlsx_ficticio()
    archivo = _crear_subida(
        r"..\otro\parte ficticio.xlsx",
        contenido,
    )

    recibido = await recibir_archivo(archivo, tmp_path)
    try:
        carga = preparar_carga(recibido, tmp_path)

        assert recibido.nombre_archivo == "parte ficticio.xlsx"
        assert recibido.tamano == len(contenido)
        assert recibido.sha256 == hashlib.sha256(contenido).hexdigest()
        assert len(recibido.sha256) == 64
        assert carga.ruta_original.read_bytes() == contenido
        assert carga.ruta_archivo_trabajo.read_bytes() == contenido
        assert carga.ruta_original != carga.ruta_archivo_trabajo
        assert carga.ruta_original.parent.name == "original"
        assert carga.directorio_trabajo.name == "trabajo"
    finally:
        recibido.ruta_temporal.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_recibir_archivo_reutiliza_nombre_existente_para_mismo_hash(
    tmp_path: Path,
) -> None:
    contenido = _crear_xlsx_ficticio()
    primero = await recibir_archivo(
        _crear_subida("parte-primero.xlsx", contenido),
        tmp_path,
    )
    try:
        carga_inicial = preparar_carga(primero, tmp_path)
    finally:
        primero.ruta_temporal.unlink(missing_ok=True)

    segundo = await recibir_archivo(
        _crear_subida("nombre-distinto.xlsx", contenido),
        tmp_path,
    )
    try:
        carga_repetida = preparar_carga(segundo, tmp_path)
    finally:
        segundo.ruta_temporal.unlink(missing_ok=True)

    assert carga_repetida.sha256 == carga_inicial.sha256
    assert carga_repetida.nombre_archivo == "parte-primero.xlsx"
    assert carga_repetida.ruta_original == carga_inicial.ruta_original
    assert (
        carga_repetida.ruta_archivo_trabajo
        == carga_inicial.ruta_archivo_trabajo
    )


@pytest.mark.asyncio
async def test_recibir_archivo_acepta_el_limite_exacto(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "servidor.app.servicios.parte_service.validar_archivo_xlsx",
        lambda _: None,
    )
    contenido = b"x" * MAXIMO_BYTES_ARCHIVO

    recibido = await recibir_archivo(
        _crear_subida("limite.xlsx", contenido),
        tmp_path,
    )
    try:
        assert recibido.tamano == MAXIMO_BYTES_ARCHIVO
    finally:
        recibido.ruta_temporal.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_recibir_archivo_rechaza_un_byte_sobre_el_limite_y_limpia(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "servidor.app.servicios.parte_service.validar_archivo_xlsx",
        lambda _: pytest.fail("No debe validar un archivo demasiado grande"),
    )

    with pytest.raises(ArchivoParteDemasiadoGrande):
        await recibir_archivo(
            _crear_subida(
                "grande.xlsx",
                b"x" * (MAXIMO_BYTES_ARCHIVO + 1),
            ),
            tmp_path,
        )

    assert list(tmp_path.glob(".carga-*.xlsx")) == []


@pytest.mark.asyncio
async def test_recibir_archivo_rechaza_extension_no_xlsx(
    tmp_path: Path,
) -> None:
    with pytest.raises(ArchivoParteInvalido, match="extension"):
        await recibir_archivo(
            _crear_subida("parte.xls", b"contenido ficticio"),
            tmp_path,
        )

    assert list(tmp_path.iterdir()) == []


@pytest.mark.asyncio
async def test_recibir_archivo_rechaza_xlsx_corrupto_y_limpia(
    tmp_path: Path,
) -> None:
    with pytest.raises(ArchivoXlsxInvalido):
        await recibir_archivo(
            _crear_subida("parte.xlsx", b"no es un libro Excel"),
            tmp_path,
        )

    assert list(tmp_path.glob(".carga-*.xlsx")) == []
