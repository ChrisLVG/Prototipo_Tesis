import pytest
from pydantic import ValidationError

from servidor.app.agentes.esquemas import SalidaAgente


def test_salida_agente_acepta_hojas_reales_y_campos_variables() -> None:
    datos = {
        "documento": {
            "hojas": [{"nombre": "Producción por División", "filas": 24}],
            "fecha_parte": "2026-10-28",
        },
        "pendientes_confirmar": [],
        "produccion_division": {"bloques": {}},
        "campo_adicional": ["contenido variable"],
    }

    salida = SalidaAgente.model_validate(datos)

    assert salida.documento.hojas[0].nombre == "Producción por División"
    assert salida.pendientes_confirmar == []
    assert salida.model_dump()["campo_adicional"] == ["contenido variable"]


@pytest.mark.parametrize(
    ("hojas", "pendientes"),
    [
        ([], []),
        ([{"nombre": "   "}], []),
        ([{"nombre": "Produccion"}], "un pendiente"),
    ],
)
def test_salida_agente_rechaza_salida_estructuralmente_invalida(
    hojas: list[dict[str, str]],
    pendientes: object,
) -> None:
    datos = {
        "documento": {"hojas": hojas},
        "pendientes_confirmar": pendientes,
    }

    with pytest.raises(ValidationError):
        SalidaAgente.model_validate(datos)


def test_salida_agente_requiere_pendientes_confirmar() -> None:
    datos = {"documento": {"hojas": [{"nombre": "Produccion"}]}}

    with pytest.raises(ValidationError, match="pendientes_confirmar"):
        SalidaAgente.model_validate(datos)
