"""Calendar core: calendars, events and entity links (CAL-002 Stage 2).

Revision ID: 0007_calendar_core
Revises: 0006_home_widget_grid
Create Date: 2026-12-03 00:00:00.000000

Diseño: docs/factory/work/CAL-002/DESIGN_TASK.md seccion 6.1.

Notas:
- CHECK constraints obligatorios (P1-1): kind, source_type y pares temporales
  se validan en la base, no solo en service.py.
- `rrule` y `exdate` nacen aqui (NULL) para evitar un ALTER posterior; la
  logica de recurrencia se activa recien en Stage 3 (P2-1).
- `import_warnings` NO existe en esta migracion: se agrega via ALTER en 0009
  (P2-8).
- La fila sembrada `Local` usa un UUID fijo para que tests y exportaciones
  tengan un identificador estable.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_calendar_core"
down_revision: str | None = "0006_home_widget_grid"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# UUID fijo del calendario local sembrado (formato UUIDv4, estable para
# tests/exportacion; no depende del orden de insercion).
_LOCAL_CALENDAR_ID = "00000000-0000-4000-8000-000000000001"
_LOCAL_CALENDAR_NAME = "Local"
_LOCAL_CALENDAR_COLOR = "#3A9B8C"  # token --accent de vars.css
_SEEDED_AT = "2026-12-03T00:00:00Z"

# Catalogos cerrados compartidos por calendars.kind y calendar_events.source_type
_SOURCE_KINDS = ("local", "ics", "google", "caldav", "microsoft")
_KIND_LIST = ",".join(f"'{value}'" for value in _SOURCE_KINDS)

# Pares temporales (seccion 6.1): presencia/ausencia exclusiva. El orden
# (end >= start) se valida en service.py por legibilidad del error.
_TEMPORAL_PAIR_CHECK = (
    "(all_day = 1 AND start_date IS NOT NULL AND end_date IS NOT NULL "
    "AND starts_at_utc IS NULL AND ends_at_utc IS NULL) "
    "OR "
    "(all_day = 0 AND starts_at_utc IS NOT NULL AND ends_at_utc IS NOT NULL "
    "AND start_date IS NULL AND end_date IS NULL)"
)


def upgrade() -> None:
    # --- calendars ------------------------------------------------------
    op.create_table(
        "calendars",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("is_visible", sa.Boolean(), nullable=False),
        sa.Column("is_read_only", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("updated_at", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            f"kind IN ({_KIND_LIST})",
            name="ck_calendars_kind",
        ),
    )

    # Fila sembrada: todo evento creado en Stage 2 pertenece a este calendario.
    op.execute(
        sa.text(
            "INSERT INTO calendars "
            "(id, name, color, kind, is_visible, is_read_only, created_at, updated_at) "
            "VALUES (:id, :name, :color, 'local', 1, 0, :ts, :ts)"
        ).bindparams(
            id=_LOCAL_CALENDAR_ID,
            name=_LOCAL_CALENDAR_NAME,
            color=_LOCAL_CALENDAR_COLOR,
            ts=_SEEDED_AT,
        )
    )

    # --- calendar_events ------------------------------------------------
    op.create_table(
        "calendar_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("calendar_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("all_day", sa.Boolean(), nullable=False),
        sa.Column("start_date", sa.String(length=10), nullable=True),
        sa.Column("end_date", sa.String(length=10), nullable=True),
        sa.Column("starts_at_utc", sa.String(length=32), nullable=True),
        sa.Column("ends_at_utc", sa.String(length=32), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=True),
        sa.Column("rrule", sa.Text(), nullable=True),
        sa.Column("exdate", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("updated_at", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["calendar_id"], ["calendars.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            f"source_type IN ({_KIND_LIST})",
            name="ck_calendar_events_source_type",
        ),
        sa.CheckConstraint(
            "status IN ('confirmed', 'tentative', 'cancelled')",
            name="ck_calendar_events_status",
        ),
        sa.CheckConstraint(
            _TEMPORAL_PAIR_CHECK,
            name="ck_calendar_events_temporal_pair",
        ),
    )
    op.create_index(
        "ix_calendar_events_calendar_id",
        "calendar_events",
        ["calendar_id"],
        unique=False,
    )
    op.create_index(
        "ix_calendar_events_starts_at_utc",
        "calendar_events",
        ["starts_at_utc"],
        unique=False,
    )
    op.create_index(
        "ix_calendar_events_ends_at_utc",
        "calendar_events",
        ["ends_at_utc"],
        unique=False,
    )
    op.create_index(
        "ix_calendar_events_start_date",
        "calendar_events",
        ["start_date"],
        unique=False,
    )
    op.create_index(
        "ix_calendar_events_end_date",
        "calendar_events",
        ["end_date"],
        unique=False,
    )

    # --- calendar_event_links -------------------------------------------
    # Referencia polimorfica sin FK a tasks/projects/habits: la existencia se
    # valida en service.py y la purga transaccional vive en calendar/links.py
    # (A1, P5).
    op.create_table(
        "calendar_event_links",
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("entity_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"], ["calendar_events.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("event_id", "entity_type", "entity_id"),
        sa.CheckConstraint(
            "entity_type IN ('task', 'project', 'habit')",
            name="ck_calendar_event_links_entity_type",
        ),
    )
    op.create_index(
        "ix_calendar_event_links_entity",
        "calendar_event_links",
        ["entity_type", "entity_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_calendar_event_links_entity",
        table_name="calendar_event_links",
    )
    op.drop_table("calendar_event_links")

    op.drop_index("ix_calendar_events_end_date", table_name="calendar_events")
    op.drop_index("ix_calendar_events_start_date", table_name="calendar_events")
    op.drop_index(
        "ix_calendar_events_ends_at_utc", table_name="calendar_events"
    )
    op.drop_index(
        "ix_calendar_events_starts_at_utc", table_name="calendar_events"
    )
    op.drop_index(
        "ix_calendar_events_calendar_id", table_name="calendar_events"
    )
    op.drop_table("calendar_events")

    op.drop_table("calendars")
