"""Esquemas para validar las salidas de los agentes."""

from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator


class HojaDocumento(BaseModel):
    """Representa una hoja declarada en el documento procesado."""

    nombre: str

    model_config = ConfigDict(extra="allow")


class DocumentoProcesado(BaseModel):
    """Contiene la estructura de hojas reconocidas en el documento."""

    hojas: list[HojaDocumento]

    model_config = ConfigDict(extra="allow")


class SalidaAgente(BaseModel):
    """Valida la estructura minima comun de la salida del agente."""

    documento: DocumentoProcesado

    model_config = ConfigDict(extra="allow")

    @model_validator(mode="after")
    def validar_hoja_produccion(self) -> Self:
        """Exige que el documento incluya la hoja Produccion."""

        if not any(
            hoja.nombre.strip().casefold() == "produccion"
            for hoja in self.documento.hojas
        ):
            raise ValueError("El documento debe incluir una hoja llamada 'Produccion'.")
        return self
