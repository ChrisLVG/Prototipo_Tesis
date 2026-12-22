"""migracion inicial

Revision ID: bd6684f47c47
Revises:
Create Date: 2026-12-22 08:00:22.906051

"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'bd6684f47c47'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _validar_destino() -> None:
    """Detiene la revision si PostgreSQL no es el destino inicial esperado."""

    conexion = op.get_bind()
    base_actual, esquema_actual = conexion.execute(
        sa.text("SELECT current_database(), current_schema()")
    ).one()
    if base_actual != "cupet" or esquema_actual != "public":
        raise RuntimeError(
            "La migracion inicial solo puede aplicarse a cupet.public."
        )

    inspector = sa.inspect(conexion)
    tablas = set(inspector.get_table_names(schema="public"))
    tablas_aplicacion = tablas - {"alembic_version"}
    if tablas_aplicacion:
        raise RuntimeError(
            "La migracion inicial requiere un esquema public sin tablas "
            f"de aplicacion; encontradas: {sorted(tablas_aplicacion)}."
        )

    if "alembic_version" in tablas:
        revisiones = conexion.execute(
            sa.text("SELECT version_num FROM public.alembic_version")
        ).scalars().all()
        if revisiones:
            raise RuntimeError(
                "La migracion inicial requiere alembic_version vacia."
            )


def upgrade() -> None:
    """Crea el esquema inicial, los roles y la proteccion de la bitacora."""

    if not context.is_offline_mode():
        _validar_destino()

    op.create_table(
        "rol",
        sa.Column("id", sa.SmallInteger(), nullable=False),
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rol")),
        sa.UniqueConstraint("nombre", name=op.f("uq_rol_nombre")),
    )
    op.create_table(
        "usuario",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre_usuario", sa.Text(), nullable=False),
        sa.Column("correo", sa.Text(), nullable=False),
        sa.Column("contrasena_hash", sa.Text(), nullable=False),
        sa.Column("id_rol", sa.SmallInteger(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="activo", nullable=False),
        sa.Column(
            "fecha_creacion",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "estado IN ('activo', 'inactivo')",
            name=op.f("ck_usuario_estado_valido"),
        ),
        sa.ForeignKeyConstraint(
            ["id_rol"],
            ["rol.id"],
            name=op.f("fk_usuario_id_rol_rol"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usuario")),
        sa.UniqueConstraint("correo", name=op.f("uq_usuario_correo")),
        sa.UniqueConstraint(
            "nombre_usuario",
            name=op.f("uq_usuario_nombre_usuario"),
        ),
    )
    op.create_table(
        "bitacora_auditoria",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("id_usuario", sa.Uuid(), nullable=True),
        sa.Column("accion", sa.Text(), nullable=False),
        sa.Column("recurso", sa.Text(), nullable=False),
        sa.Column("resultado", sa.Text(), nullable=False),
        sa.Column(
            "fecha",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "resultado IN ('ok', 'denegado')",
            name=op.f("ck_bitacora_auditoria_resultado_valido"),
        ),
        sa.ForeignKeyConstraint(
            ["id_usuario"],
            ["usuario.id"],
            name=op.f("fk_bitacora_auditoria_id_usuario_usuario"),
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_bitacora_auditoria"),
        ),
    )
    op.create_table(
        "parte",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="recibido", nullable=False),
        sa.Column(
            "contenido",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("detalle_error", sa.Text(), nullable=True),
        sa.Column("id_subido_por", sa.Uuid(), nullable=False),
        sa.Column("id_aprobado_por", sa.Uuid(), nullable=True),
        sa.Column(
            "fecha_aprobacion",
            postgresql.TIMESTAMP(timezone=True),
            nullable=True,
        ),
        sa.Column("ruta_archivo", sa.Text(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "fecha_creacion",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "estado <> 'finalizado' OR id_aprobado_por IS NOT NULL",
            name=op.f("ck_parte_finalizado_aprobado"),
        ),
        sa.CheckConstraint(
            "estado IN ('recibido', 'en_procesamiento', 'con_error', "
            "'pendiente_validacion', 'finalizado')",
            name=op.f("ck_parte_estado_valido"),
        ),
        sa.ForeignKeyConstraint(
            ["id_aprobado_por"],
            ["usuario.id"],
            name=op.f("fk_parte_id_aprobado_por_usuario"),
        ),
        sa.ForeignKeyConstraint(
            ["id_subido_por"],
            ["usuario.id"],
            name=op.f("fk_parte_id_subido_por_usuario"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parte")),
    )
    op.create_index("ix_parte_estado", "parte", ["estado"], unique=False)
    op.create_index(
        "ix_parte_id_subido_por",
        "parte",
        ["id_subido_por"],
        unique=False,
    )
    op.create_table(
        "comentario",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("id_parte", sa.Uuid(), nullable=False),
        sa.Column("id_autor", sa.Uuid(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column(
            "fecha",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["id_autor"],
            ["usuario.id"],
            name=op.f("fk_comentario_id_autor_usuario"),
        ),
        sa.ForeignKeyConstraint(
            ["id_parte"],
            ["parte.id"],
            name=op.f("fk_comentario_id_parte_parte"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comentario")),
    )
    op.create_index(
        "ix_comentario_id_parte",
        "comentario",
        ["id_parte"],
        unique=False,
    )

    tabla_rol = sa.table(
        "rol",
        sa.column("id", sa.SmallInteger()),
        sa.column("nombre", sa.Text()),
    )
    op.bulk_insert(
        tabla_rol,
        [
            {"id": 1, "nombre": "Experto"},
            {"id": 2, "nombre": "Centro de direccion"},
            {"id": 3, "nombre": "directivo"},
            {"id": 4, "nombre": "Administrador"},
            {"id": 5, "nombre": "Encargado de enviar documentos"},
        ],
    )
    op.execute(
        sa.text(
            "REVOKE UPDATE, DELETE ON TABLE "
            "public.bitacora_auditoria FROM PUBLIC"
        )
    )


def downgrade() -> None:
    """Elimina el esquema creado por esta revision."""

    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index("ix_comentario_id_parte", table_name="comentario")
    op.drop_table("comentario")
    op.drop_index("ix_parte_id_subido_por", table_name="parte")
    op.drop_index("ix_parte_estado", table_name="parte")
    op.drop_table("parte")
    op.drop_table("bitacora_auditoria")
    op.drop_table("usuario")
    op.drop_table("rol")
    # ### end Alembic commands ###
