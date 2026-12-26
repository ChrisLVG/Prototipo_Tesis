from pathlib import Path

import pytest

from servidor.app.config import Settings
from servidor.app.models import ParteOperacional, TransicionNoValida


def test_database_url_usa_password_del_entorno(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    password = "p@ss:/word"
    monkeypatch.setenv("POSTGRES_PASSWORD", password)

    configuracion = Settings(_env_file=None)
    url = configuracion.sqlalchemy_url

    assert url.drivername == "postgresql+psycopg2"
    assert url.username == "postgres"
    assert url.password == password
    assert url.host == "localhost"
    assert url.port == 5432
    assert url.database == "cupet"
    assert password not in str(url)
    assert password not in repr(configuracion)


def test_settings_lee_password_desde_archivo_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    archivo_env = tmp_path / ".env"
    archivo_env.write_text("POSTGRES_PASSWORD=prueba-local\n", encoding="utf-8")

    configuracion = Settings(_env_file=archivo_env)

    assert configuracion.sqlalchemy_url.password == "prueba-local"


def test_database_url_respeta_variable_de_entorno(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "postgresql+psycopg2://usuario@servidor/base"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    configuracion = Settings(_env_file=None)

    assert configuracion.database_url == url
    assert str(configuracion.sqlalchemy_url) == url


def test_database_url_falla_si_no_hay_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    configuracion = Settings(_env_file=None)

    with pytest.raises(ValueError, match="POSTGRES_PASSWORD"):
        configuracion.sqlalchemy_url


def test_database_url_falla_si_password_esta_vacia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_PASSWORD", "")

    configuracion = Settings(_env_file=None)

    with pytest.raises(ValueError, match="no puede estar vacía"):
        configuracion.sqlalchemy_url


def test_settings_lee_configuracion_opencode_desde_archivo_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENCODE_URL", raising=False)
    monkeypatch.delenv("OPENCODE_PASSWORD", raising=False)
    archivo_env = tmp_path / ".env"
    archivo_env.write_text(
        "OPENCODE_URL=http://127.0.0.1:4096\n"
        "OPENCODE_PASSWORD=secreto-prueba\n",
        encoding="utf-8",
    )

    configuracion = Settings(_env_file=archivo_env)

    assert configuracion.opencode_url == "http://127.0.0.1:4096"
    assert configuracion.opencode_password.get_secret_value() == "secreto-prueba"
    assert "secreto-prueba" not in repr(configuracion)


def test_settings_permite_ausencia_de_configuracion_opencode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENCODE_URL", raising=False)
    monkeypatch.delenv("OPENCODE_PASSWORD", raising=False)

    configuracion = Settings(_env_file=None)

    assert configuracion.opencode_url is None
    assert configuracion.opencode_password is None


def test_settings_endpoint_pruebas_desactivado_por_defecto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MODO_PRUEBAS", raising=False)
    monkeypatch.delenv("DIRECTORIO_PARTES", raising=False)

    configuracion = Settings(_env_file=None)

    assert configuracion.modo_pruebas is False
    assert configuracion.directorio_partes.name == "partes"


def test_settings_endpoint_permite_configurar_almacenamiento(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODO_PRUEBAS", "true")
    monkeypatch.setenv("DIRECTORIO_PARTES", str(tmp_path))

    configuracion = Settings(_env_file=None)

    assert configuracion.modo_pruebas is True
    assert configuracion.directorio_partes == tmp_path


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
