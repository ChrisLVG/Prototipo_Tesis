import pytest

from servidor.app.config import Settings
from servidor.app.models import ParteOperacional, TransicionNoValida


def test_database_url_usa_psycopg2_por_defecto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    configuracion = Settings(_env_file=None)

    assert configuracion.database_url.startswith("postgresql+psycopg2://")


def test_database_url_respeta_variable_de_entorno(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "postgresql+psycopg2://usuario@servidor/base"
    monkeypatch.setenv("DATABASE_URL", url)

    configuracion = Settings(_env_file=None)

    assert configuracion.database_url == url


@pytest.mark.parametrize(
    ("estado_actual", "estado_nuevo"),
    [
        ("recibido", "en_procesamiento"),
        ("en_procesamiento", "con_error"),
        ("en_procesamiento", "pendiente_validacion"),
        ("pendiente_validacion", "finalizado"),
        ("pendiente_validacion", "con_error"),
    ],
)
def test_cambiar_estado_acepta_transiciones_permitidas(
    estado_actual: str,
    estado_nuevo: str,
) -> None:
    parte = ParteOperacional(estado=estado_actual)

    parte.cambiar_estado(estado_nuevo)

    assert parte.estado == estado_nuevo


@pytest.mark.parametrize(
    ("estado_actual", "estado_nuevo"),
    [
        ("recibido", "finalizado"),
        ("en_procesamiento", "recibido"),
        ("pendiente_validacion", "recibido"),
        ("con_error", "recibido"),
        ("finalizado", "con_error"),
    ],
)
def test_cambiar_estado_rechaza_transiciones_no_permitidas(
    estado_actual: str,
    estado_nuevo: str,
) -> None:
    parte = ParteOperacional(estado=estado_actual)

    with pytest.raises(TransicionNoValida):
        parte.cambiar_estado(estado_nuevo)
