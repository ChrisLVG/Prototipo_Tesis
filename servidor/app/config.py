"""Configuracion minima de la aplicacion."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configuracion cargada desde variables de entorno."""

    database_url: str | None = Field(default=None, repr=False)
    postgres_password: SecretStr | None = Field(default=None, repr=False)
    opencode_url: str | None = Field(default=None, repr=False)
    opencode_password: SecretStr | None = Field(default=None, repr=False)
    modo_pruebas: bool = Field(default=False)
    directorio_partes: Path = Field(
        default=_PROJECT_ROOT / "almacen" / "partes"
    )

    model_config = SettingsConfigDict(
        env_file=_PROJECT_ROOT / ".env",
        extra="ignore",
    )

    @property
    def sqlalchemy_url(self) -> URL:
        """Construye la URL de PostgreSQL sin exponer la contraseña."""

        if self.database_url is not None:
            return make_url(self.database_url)

        if self.postgres_password is None:
            raise ValueError("La variable POSTGRES_PASSWORD es obligatoria.")

        password = self.postgres_password.get_secret_value()
        if not password:
            raise ValueError("La variable POSTGRES_PASSWORD no puede estar vacía.")

        return URL.create(
            drivername="postgresql+psycopg2",
            username="postgres",
            password=password,
            host="localhost",
            port=5432,
            database="cupet",
        )


settings = Settings()
