import pytest
from pydantic import ValidationError

from servidor.app.agentes.esquemas import SalidaAgente


def test_salida_agente_acepta_hoja_produccion_y_campos_variables() -> None:
    datos = {
        "documento": {
            "hojas": [{"nombre": "Produccion ", "filas": 24}],
            "fecha_parte": "2026-10-28",
        },
        "produccion_division": {"bloques": {}},
        "campo_adicional": ["contenido variable"],
    }

    salida = SalidaAgente.model_validate(datos)

    assert salida.documento.hojas[0].nombre == "Produccion "
    assert salida.model_dump()["campo_adicional"] == ["contenido variable"]


@pytest.mark.parametrize(
    "hojas",
    [
        [],
        [{"nombre": "Hoja2"}],
    ],
)
def test_salida_agente_rechaza_si_falta_hoja_produccion(
    hojas: list[dict[str, str]],
) -> None:
    datos = {"documento": {"hojas": hojas}}

    with pytest.raises(ValidationError, match="Produccion"):
        SalidaAgente.model_validate(datos)
