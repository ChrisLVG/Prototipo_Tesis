import asyncio
import base64
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from servidor.app.agentes.cliente_opencode import ClienteOpenCode
from servidor.app.config import Settings


PASSWORD_PRUEBA = "secreto-falso"


def _flujo_eventos_sesion(identificador_sesion: str) -> httpx.Response:
    eventos = [
        {
            "type": "session.status",
            "data": {
                "sessionID": identificador_sesion,
                "status": {"type": "busy"},
            },
        },
        {
            "type": "session.status",
            "data": {
                "sessionID": identificador_sesion,
                "status": {"type": "idle"},
            },
        },
    ]
    contenido = "".join(
        f"data: {json.dumps(evento)}\n\n" for evento in eventos
    ).encode()
    return httpx.Response(
        200,
        headers={"content-type": "text/event-stream"},
        content=contenido,
    )


class _FlujoEventosBloqueado(httpx.AsyncByteStream):
    async def __aiter__(self):
        await asyncio.Event().wait()
        yield b""

    async def aclose(self) -> None:
        return None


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
        "documento": {"hojas": [{"nombre": "Producción por División"}]},
        "version_skill": "v1",
        "pendientes_confirmar": [],
        "modulo_produccion": {"total": 12},
    }


@pytest.mark.asyncio
async def test_ejecutar_agente_lee_y_valida_solo_el_consolidado() -> None:
    json_hoja = {
        "documento": {
            "hojas": [{"nombre": "Ventas"}],
            "hoja": "Ventas Diarias",
            "modulo": "ventas",
        },
        "version_skill": "v1",
        "pendientes_confirmar": ["revisar total"],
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

        if request.method == "GET" and request.url.path == "/api/event":
            return _flujo_eventos_sesion("sesion-1")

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
    assert [
        (solicitud.method, solicitud.url.path)
        for solicitud in solicitudes
    ] == [
        ("POST", "/api/session"),
        ("GET", "/api/event"),
        ("POST", "/api/session/sesion-1/prompt"),
        ("GET", "/api/session/sesion-1/message"),
        ("GET", "/api/session/sesion-1/message"),
    ]


@pytest.mark.asyncio
async def test_ejecutar_agente_con_archivo_adjunta_uri_y_restringe_permisos(
    tmp_path: Path,
) -> None:
    scripts = tmp_path / "perfil" / "scripts"
    referencias = scripts.parent / "references"
    directorio_trabajo = tmp_path / "trabajo"
    scripts.mkdir(parents=True)
    referencias.mkdir()
    directorio_trabajo.mkdir()
    for nombre in ("estado.py", "preextraer.py", "volcar_hoja.py"):
        (scripts / nombre).write_text("", encoding="utf-8")
    archivo = directorio_trabajo / "parte ficticio.xlsx"
    archivo.write_bytes(b"contenido ficticio")
    cuerpos: dict[str, dict[str, Any]] = {}

    def responder(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/session":
            cuerpos["sesion"] = json.loads(request.read())
            return httpx.Response(
                200,
                json={"data": {"id": "sesion-archivo"}},
                request=request,
            )
        if request.method == "POST" and request.url.path.endswith("/prompt"):
            cuerpos["prompt"] = json.loads(request.read())
            return httpx.Response(200, json={"data": {}}, request=request)
        if request.method == "GET" and request.url.path == "/api/event":
            return _flujo_eventos_sesion("sesion-archivo")
        if request.method == "GET" and request.url.path.endswith("/message"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        _mensaje(json.dumps(_json_consolidado()), "consolidado"),
                        _mensaje("informacion extraida", "fin"),
                    ],
                    "cursor": {"previous": None, "next": None},
                },
                request=request,
            )
        raise AssertionError(f"Solicitud inesperada: {request.method} {request.url}")

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
        directorio_scripts_extractor=scripts,
    )

    resultado = await cliente.ejecutar_agente_con_archivo(
        nombre_agente="extractor",
        entrada="procesar archivo ficticio",
        ruta_archivo=archivo,
        directorio_trabajo=directorio_trabajo,
    )

    sesion = cuerpos["sesion"]
    permisos = sesion["permissions"]
    assert sesion["agent"] == "extractor"
    assert sesion["location"] == {"directory": str(directorio_trabajo.resolve())}
    assert {"action": "*", "resource": "*", "effect": "deny"} in permisos
    assert not any(
        regla["action"] == "shell"
        and regla["resource"] == "*"
        and regla["effect"] == "allow"
        for regla in permisos
    )
    assert not any(
        regla["action"] == "read"
        and regla["resource"] == "*"
        and regla["effect"] == "allow"
        for regla in permisos
    )
    permisos_shell = [
        regla
        for regla in permisos
        if regla["action"] == "shell" and regla["effect"] == "allow"
    ]
    assert permisos_shell
    assert all(
        any(nombre in regla["resource"] for nombre in (
            "estado.py",
            "preextraer.py",
            "volcar_hoja.py",
        ))
        for regla in permisos_shell
    )
    assert all("--max" not in regla["resource"] for regla in permisos_shell)
    permisos_edicion = [
        regla
        for regla in permisos
        if regla["action"] == "edit" and regla["effect"] == "allow"
    ]
    assert [regla["resource"] for regla in permisos_edicion] == [
        "borrador*.json"
    ]
    permisos_lectura = {
        regla["resource"]
        for regla in permisos
        if regla["action"] == "read" and regla["effect"] == "allow"
    }
    assert archivo.name in permisos_lectura
    assert f"{archivo.stem}.json" in permisos_lectura
    texto_prompt = cuerpos["prompt"]["text"]
    assert texto_prompt.startswith(
        "procesar archivo ficticio\n\nContexto local autorizado"
    )
    assert str(archivo.resolve()) in texto_prompt
    assert str(scripts.resolve() / "estado.py") in texto_prompt
    assert cuerpos["prompt"]["files"] == [
        {"uri": archivo.resolve().as_uri(), "name": archivo.name}
    ]
    assert resultado.model_dump() == _json_consolidado()


@pytest.mark.asyncio
async def test_ejecutar_agente_con_archivo_rechaza_ruta_ajena(
    tmp_path: Path,
) -> None:
    scripts = tmp_path / "scripts"
    referencias = tmp_path / "references"
    directorio_trabajo = tmp_path / "trabajo"
    scripts.mkdir()
    referencias.mkdir()
    directorio_trabajo.mkdir()
    for nombre in ("estado.py", "preextraer.py", "volcar_hoja.py"):
        (scripts / nombre).write_text("", encoding="utf-8")
    archivo_ajeno = tmp_path / "ajeno.xlsx"
    archivo_ajeno.write_bytes(b"contenido ficticio")

    def no_debe_conectar(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"No debe realizar solicitudes: {request.url}")

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(no_debe_conectar),
        directorio_scripts_extractor=scripts,
    )

    with pytest.raises(ValueError, match="directorio de trabajo"):
        await cliente.ejecutar_agente_con_archivo(
            nombre_agente="extractor",
            entrada="procesar",
            ruta_archivo=archivo_ajeno,
            directorio_trabajo=directorio_trabajo,
        )


@pytest.mark.asyncio
async def test_ejecutar_agente_con_archivo_solo_acepta_al_extractor(
    tmp_path: Path,
) -> None:
    def no_debe_conectar(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"No debe realizar solicitudes: {request.url}")

    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(no_debe_conectar),
    )

    with pytest.raises(ValueError, match="extractor"):
        await cliente.ejecutar_agente_con_archivo(
            nombre_agente="procesador",
            entrada="procesar",
            ruta_archivo=tmp_path / "parte.xlsx",
            directorio_trabajo=tmp_path,
        )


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
        if request.url.path == "/api/event":
            return _flujo_eventos_sesion("s1")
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
        if request.url.path == "/api/event":
            return _flujo_eventos_sesion("s1")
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
    solicitudes: list[str] = []

    def responder(request: httpx.Request) -> httpx.Response:
        solicitudes.append(request.url.path)
        if request.url.path == "/api/session":
            return httpx.Response(200, json={"data": {"id": "s1"}}, request=request)
        if request.url.path.endswith("/prompt"):
            return httpx.Response(200, json={"data": {}}, request=request)
        if request.url.path == "/api/event":
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                stream=_FlujoEventosBloqueado(),
                request=request,
            )
        raise AssertionError(f"Solicitud inesperada: {request.url}")

    monkeypatch.setattr(
        "servidor.app.agentes.cliente_opencode.TIEMPO_MAXIMO_ESPERA_SEGUNDOS",
        0,
    )
    cliente = ClienteOpenCode(
        _crear_configuracion(),
        transporte=httpx.MockTransport(responder),
    )

    with pytest.raises(TimeoutError):
        await cliente.ejecutar_agente("extractor", "entrada")

    assert solicitudes == [
        "/api/session",
        "/api/event",
        "/api/session/s1/prompt",
    ]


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
