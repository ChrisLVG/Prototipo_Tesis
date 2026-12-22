"""Modelos persistentes del prototipo."""

from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    SmallInteger,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


RECIBIDO = "recibido"
EN_PROCESAMIENTO = "en_procesamiento"
CON_ERROR = "con_error"
PENDIENTE_VALIDACION = "pendiente_validacion"
FINALIZADO = "finalizado"

ACTIVO = "activo"
INACTIVO = "inactivo"


class TransicionNoValida(ValueError):
    """Indica que un cambio de estado del parte no esta permitido."""


naming_convention = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base declarativa con nombres estables para restricciones."""

    metadata = MetaData(naming_convention=naming_convention)


class Rol(Base):
    """Rol de usuario."""

    __tablename__ = "rol"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    nombre: Mapped[str] = mapped_column(Text, unique=True)


class Usuario(Base):
    """Usuario operativo del sistema."""

    __tablename__ = "usuario"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    nombre_usuario: Mapped[str] = mapped_column(Text, unique=True)
    correo: Mapped[str] = mapped_column(Text, unique=True)
    contrasena_hash: Mapped[str] = mapped_column(Text)
    id_rol: Mapped[int] = mapped_column(SmallInteger, ForeignKey("rol.id"))
    estado: Mapped[str] = mapped_column(
        Text,
        default=ACTIVO,
        server_default=ACTIVO,
        nullable=False,
    )
    fecha_creacion: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    rol: Mapped["Rol"] = relationship()

    __table_args__ = (
        CheckConstraint(
            "estado IN ('activo', 'inactivo')",
            name="estado_valido",
        ),
    )


class ParteOperacional(Base):
    """Parte diario operativo."""

    __tablename__ = "parte"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(
        Text,
        default=RECIBIDO,
        server_default=RECIBIDO,
        nullable=False,
    )
    contenido: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    detalle_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    id_subido_por: Mapped[UUID] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=False,
    )
    id_aprobado_por: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
    )
    fecha_aprobacion: Mapped[Optional[datetime]] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=True,
    )
    ruta_archivo: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(CHAR(64))
    fecha_creacion: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    subido_por: Mapped["Usuario"] = relationship(
        foreign_keys=[id_subido_por],
    )
    aprobado_por: Mapped[Optional["Usuario"]] = relationship(
        foreign_keys=[id_aprobado_por],
    )
    comentarios: Mapped[list["Comentario"]] = relationship(
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "estado <> 'finalizado' OR id_aprobado_por IS NOT NULL",
            name="finalizado_aprobado",
        ),
        CheckConstraint(
            "estado IN ('recibido', 'en_procesamiento', 'con_error', "
            "'pendiente_validacion', 'finalizado')",
            name="estado_valido",
        ),
        Index("ix_parte_id_subido_por", "id_subido_por"),
        Index("ix_parte_estado", "estado"),
    )

    def cambiar_estado(
        self,
        nuevo: str,
        observacion: Optional[str] = None,
    ) -> None:
        """Cambia el estado si la transicion esta permitida."""

        transiciones = {
            RECIBIDO: {EN_PROCESAMIENTO},
            EN_PROCESAMIENTO: {CON_ERROR, PENDIENTE_VALIDACION},
            PENDIENTE_VALIDACION: {FINALIZADO, CON_ERROR},
        }
        if nuevo not in transiciones.get(self.estado, set()):
            raise TransicionNoValida(
                f"Transicion no valida: {self.estado} -> {nuevo}"
            )

        if nuevo == CON_ERROR:
            self.detalle_error = observacion
        self.estado = nuevo


class Comentario(Base):
    """Comentario asociado a un parte."""

    __tablename__ = "comentario"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(),
        primary_key=True,
    )
    id_parte: Mapped[UUID] = mapped_column(
        ForeignKey("parte.id", ondelete="CASCADE"),
        nullable=False,
    )
    id_autor: Mapped[UUID] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=False,
    )
    texto: Mapped[str] = mapped_column(Text)
    fecha: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_comentario_id_parte", "id_parte"),
    )


class BitacoraAuditoria(Base):
    """Registro insertable de acciones sensibles."""

    __tablename__ = "bitacora_auditoria"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(),
        primary_key=True,
    )
    id_usuario: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
    )
    accion: Mapped[str] = mapped_column(Text)
    recurso: Mapped[str] = mapped_column(Text)
    resultado: Mapped[str] = mapped_column(Text)
    fecha: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Los permisos UPDATE y DELETE se retiraran en la migracion, no aqui.
    __table_args__ = (
        CheckConstraint(
            "resultado IN ('ok', 'denegado')",
            name="resultado_valido",
        ),
    )
