"""Esquemas para validar las salidas de los agentes."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HojaDocumento(BaseModel):
    """Representa una hoja declarada en el documento procesado."""

    nombre: str

    model_config = ConfigDict(extra="allow")

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, nombre: str) -> str:
        """Rechaza nombres de hoja vacios o compuestos solo por espacios."""

        if not nombre.strip():
            raise ValueError("El nombre de hoja no puede estar vacio.")
        return nombre


class DocumentoProcesado(BaseModel):
    """Contiene la estructura de hojas reconocidas en el documento."""

    hojas: list[HojaDocumento] = Field(min_length=1)

    model_config = ConfigDict(extra="allow")


class SalidaAgente(BaseModel):
    """Valida la estructura minima comun de la salida del agente."""

    documento: DocumentoProcesado
    pendientes_confirmar: list[str]

    model_config = ConfigDict(extra="allow")
