"""Configuracion minima de la aplicacion."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracion cargada desde variables de entorno."""

    database_url: str = "postgresql+psycopg2://postgres@localhost:5432/cupet"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
