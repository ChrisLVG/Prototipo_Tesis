import subprocess
import sys
from pathlib import Path

from servidor.app.config import settings


RAIZ_REPOSITORIO = Path(__file__).resolve().parents[3]
DIRECTORIO_SERVIDOR = RAIZ_REPOSITORIO / "servidor"


def test_migracion_inicial_renderiza_esquema_y_permisos() -> None:
    resultado = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "alembic.ini",
            "upgrade",
            "head",
            "--sql",
        ],
        cwd=DIRECTORIO_SERVIDOR,
        capture_output=True,
        text=True,
        check=False,
    )

    assert resultado.returncode == 0, resultado.stderr
    sql_generado = resultado.stdout

    assert "CREATE TABLE rol" in sql_generado
    assert "CREATE TABLE usuario" in sql_generado
    assert "CREATE TABLE parte" in sql_generado
    assert "CREATE TABLE comentario" in sql_generado
    assert "CREATE TABLE bitacora_auditoria" in sql_generado
    assert "ck_usuario_estado_valido" in sql_generado
    assert "ck_parte_finalizado_aprobado" in sql_generado
    assert "ck_parte_estado_valido" in sql_generado
    assert "ck_bitacora_auditoria_resultado_valido" in sql_generado
    assert "(1, 'Experto')" in sql_generado
    assert "(2, 'Centro de direccion')" in sql_generado
    assert "(3, 'directivo')" in sql_generado
    assert "(4, 'Administrador')" in sql_generado
    assert "(5, 'Encargado de enviar documentos')" in sql_generado
    assert (
        "REVOKE UPDATE, DELETE ON TABLE public.bitacora_auditoria FROM PUBLIC"
        in sql_generado
    )

    if settings.postgres_password is not None:
        password = settings.postgres_password.get_secret_value()
        assert password not in sql_generado


def test_migracion_inicial_renderiza_downgrade_en_orden() -> None:
    resultado = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "alembic.ini",
            "downgrade",
            "head:base",
            "--sql",
        ],
        cwd=DIRECTORIO_SERVIDOR,
        capture_output=True,
        text=True,
        check=False,
    )

    assert resultado.returncode == 0, resultado.stderr
    sql_generado = resultado.stdout
    tablas = [
        "DROP TABLE comentario",
        "DROP TABLE parte",
        "DROP TABLE bitacora_auditoria",
        "DROP TABLE usuario",
        "DROP TABLE rol",
    ]

    assert all(tabla in sql_generado for tabla in tablas)
    posiciones = [sql_generado.index(tabla) for tabla in tablas]
    assert posiciones == sorted(posiciones)
