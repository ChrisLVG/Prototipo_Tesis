import base64
import json
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from servidor.app.agentes.cliente_opencode import ClienteOpenCode
from servidor.app.config import Settings


PASSWORD_PRUEBA = "secreto-falso"


def _crear_configuracion(
    url: str | None = "http://opencode.test",
    password: str | None = PASSWORD_PRUEBA,
) -> Settings:
    return Settings(
        opencode_url=url,
        opencode_password=password,
        _env_file=None,
    )


def _mensaje(texto: str, identificador: str) -> dict[str, Any]:
    return {
        "id": identificador,
        "type": "assistant",
        "content": [{"type": "text", "text": texto}],
    }


def _json_consolidado() -> dict[str, Any]:
    return {
        "documento": {"hojas": [{"nombre": "Produccion"}]},
        "version_skill": "v1",
        "pendientes_confirmar": [],
        "modulo_produccion": {"total": 12},
    }


@pytest.mark.asyncio
async def test_ejecutar_agente_lee_y_valida_solo_el_consolidado() -> None:
    json_hoja = {
        "documento": {"hojas": [{"nombre": "Ventas"}]},
        "version_skill": "v1",
        "modulo_ventas": {"total": 4},
    }
    consolidado = _json_consolidado()
    solicitudes: list[httpx.Request] = []

    def responder(request: httpx.Request) -> httpx.Response:
        solicitudes.append(request)
        assert request.headers["authorization"] == (
            "Basic "
            + base64.b64encode(f"opencode:{PASSWORD_PRUEBA}".encode()).decode()
        )

        if request.method == "POST" and request.url.path == "/api/session":
            assert request.read() == b'{"agent":"extractor"}'
            return httpx.Response(
                200,
                json={"data": {"id": "sesion-1"}},
                request=request,
            )

        if request.method == "POST" and request.url.path.endswith("/prompt"):
            assert request.read() == b'{"text":"entrada ficticia"}'
            return httpx.Response(200, json={"data": {}}, request=request)

        if request.method == "GET" and request.url.path.endswith("/message"):
            assert request.url.params["type"] == "assistant"
            if "cursor" not in request.url.params:
                assert request.url.params["order"] == "asc"
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            _mensaje(json.dumps(json_hoja), "hoja"),
                        ],
                        "cursor": {"previous": None, "next": "pagina-2"},
                    },
                    request=request,
                )

            assert request.url.params["cursor"] == "pagina-2"
            assert "order" not in request.url.params
            return httpx.Response(
                200,
                json={
                    "data": [
                        _mensaje(json.dumps(consolidado), "consolidado"),
                        _mensaje("informacion extraida", "fin"),
                    ],
                    "cursor": {"previous": "pagina-1", "next": None},
                },
                request=request,
            )

        raise AssertionError(f"Solicitud inesperada: {request.method} {request.url}")

    transporte = httpx.MockTransport(responder)
    cliente = ClienteOpenCode(_crear_configuracion(), transporte=transporte)

    resultado = await cliente.ejecutar_agente(
        nombre_agente="extractor",
        entrada="entrada ficticia",
    )

    assert resultado.model_dump() == consolidado
    assert [solicitud.method for solicitud in solicitudes] == [
        "POST",
        "POST",
        "GET",
        "GET",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mensajes", "error"),
    [
        ([], ValueError),
        (
            [_json_consolidado(), _json_consolidado()],
            ValueError,
        ),
        (
            [{"documento": {"hojas": []}, "pendientes_confirmar": []}],
            ValidationError,
        ),
        (
            [
                {
                    "documento": {"hojas": [{"nombre": "Produccion"}]},
                    "pendientes_confirmar": [],
                }
            ],
            None,
        ),
    ],
)
async def test_ejecutar_agente_valida_el_resultado_antes_de_devolverlo(
    mensajes: list[dict[str, Any]],
    error: type[Exception] | None,
) -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/session":
            return httpx.Response(200, json={"data": {"id": "s1"}}, request=request)
        if request.url.path.endswith("/prompt"):
            return httpx.Response(200, json={"data": {}}, request=request)
        if request.url.path.endswith("/message"):
            contenido = [
                _mensaje(json.dumps(mensaje), str(indice))
                for indice, mensaje in enumerate(mensajes)
            ]
            contenido.append(_mensaje("informacion extraida", "fin"))
            return httpx.Response(
                200,
                json={
                    "data": contenido,
                    "cursor": {"previous": None, "next": None},
                },
                request=request,
            )
        raise AssertionError(f"Solicitud inesperada: {request.url}")

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
    )

    if error is not None:
        with pytest.raises(error):
            await cliente.ejecutar_agente("extractor", "entrada")
    else:
        resultado = await cliente.ejecutar_agente("extractor", "entrada")
        assert resultado.pendientes_confirmar == []


@pytest.mark.asyncio
async def test_ejecutar_agente_rechaza_identificador_de_sesion_ausente() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {}}, request=request)

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
    )

    with pytest.raises(ValueError, match="identificador"):
        await cliente.ejecutar_agente("extractor", "entrada")


@pytest.mark.asyncio
async def test_ejecutar_agente_no_expone_la_contrasena_en_error_http() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "no autorizado"}, request=request)

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
    )

    with pytest.raises(httpx.HTTPStatusError) as error:
        await cliente.ejecutar_agente("extractor", "entrada")

    assert PASSWORD_PRUEBA not in str(error.value)


@pytest.mark.asyncio
async def test_ejecutar_agente_propaga_error_de_conexion() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("conexion fallida", request=request)

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
    )

    with pytest.raises(httpx.ConnectError, match="conexion fallida"):
        await cliente.ejecutar_agente("extractor", "entrada")


@pytest.mark.asyncio
async def test_ejecutar_agente_falla_si_el_consolidado_no_es_json() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/session":
            return httpx.Response(200, json={"data": {"id": "s1"}}, request=request)
        if request.url.path.endswith("/prompt"):
            return httpx.Response(200, json={"data": {}}, request=request)
        return httpx.Response(
            200,
            json={
                "data": [
                    _mensaje('{"pendientes_confirmar":', "malformado"),
                    _mensaje("informacion extraida", "fin"),
                ],
                "cursor": {"previous": None, "next": None},
            },
            request=request,
        )

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
    )

    with pytest.raises(ValueError, match="JSON válido"):
        await cliente.ejecutar_agente("extractor", "entrada")


@pytest.mark.asyncio
async def test_ejecutar_agente_aplica_timeout_total(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ahora = [0.0]

    async def avanzar(tiempo: float) -> None:
        ahora[0] += tiempo

    def responder(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/session":
            return httpx.Response(200, json={"data": {"id": "s1"}}, request=request)
        if request.url.path.endswith("/prompt"):
            return httpx.Response(200, json={"data": {}}, request=request)
        return httpx.Response(
            200,
            json={"data": [], "cursor": {"previous": None, "next": None}},
            request=request,
        )

    monkeypatch.setattr(
        "servidor.app.agentes.cliente_opencode.monotonic",
        lambda: ahora[0],
    )
    monkeypatch.setattr(
        "servidor.app.agentes.cliente_opencode.sleep",
        avanzar,
    )
    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
    )

    with pytest.raises(TimeoutError):
        await cliente.ejecutar_agente("extractor", "entrada")

    assert ahora[0] >= 300


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("url", "password", "error"),
    [
        (None, PASSWORD_PRUEBA, "OPENCODE_URL"),
        ("http://opencode.test", None, "OPENCODE_PASSWORD"),
        ("http://opencode.test", "", "OPENCODE_PASSWORD"),
    ],
)
async def test_ejecutar_agente_exige_configuracion_antes_de_conectar(
    url: str | None,
    password: str | None,
    error: str,
) -> None:
    def no_debe_conectar(request: httpx.Request) -> httpx.Response:
        raise AssertionError("No debe realizar solicitudes")

    cliente = ClienteOpenCode(
        _crear_configuracion(url=url, password=password),
        transporte=httpx.MockTransport(no_debe_conectar),
    )

    with pytest.raises(ValueError, match=error):
        await cliente.ejecutar_agente("extractor", "entrada")
