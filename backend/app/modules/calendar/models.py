"""Modelos de datos del Calendar Engine (CAL-002 Stage 2).

Esquema creado por la migración `0007_calendar_core`
(DATABASE.md secciones 5.13-5.15, DESIGN_TASK.md sección 6.1):

- `calendars`: calendario lógico; la migración siembra el calendario `Local`.
- `calendar_events`: evento temporal propio (all-day o con horario).
- `calendar_event_links`: vinculación polimórfica a tasks/projects/habits
  (sin FK: la existencia se valida en `service.py` y la purga transaccional
  vive en `calendar/links.py`, A1/P5).

`rrule`/`exdate` nacen en `0007` pero su lógica se activa recién en Stage 3
(P2-1); `import_warnings` se agrega en `0009` (P2-8).
"""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.utils import new_uuid, utc_now
from app.db.base import Base

# UUID fijo del calendario local sembrado por `0007_calendar_core`
# (mismo valor en la migración): identificador estable para tests y
# exportaciones; todo evento creado en Stage 2 pertenece a él.
LOCAL_CALENDAR_ID = "00000000-0000-4000-8000-000000000001"

# Catálogo cerrado compartido por `calendars.kind` y
# `calendar_events.source_type` (mismo que la migración `0007`).
_SOURCE_KINDS = ("local", "ics", "google", "caldav", "microsoft")
_KIND_LIST = ",".join(f"'{value}'" for value in _SOURCE_KINDS)

# Par temporal exclusivo (sección 6.1): all-day usa fechas y no UTC;
# con horario usa UTC y no fechas. El orden (fin ≥ inicio) lo valida el
# servicio para poder devolver un mensaje de error legible.
_TEMPORAL_PAIR_CHECK = (
    "(all_day = 1 AND start_date IS NOT NULL AND end_date IS NOT NULL "
    "AND starts_at_utc IS NULL AND ends_at_utc IS NULL) "
    "OR "
    "(all_day = 0 AND starts_at_utc IS NOT NULL AND ends_at_utc IS NOT NULL "
    "AND start_date IS NULL AND end_date IS NULL)"
)


class Calendar(Base):
    """Calendario lógico (DATABASE.md sección 5.13)."""

    __tablename__ = "calendars"

    __table_args__ = (
        CheckConstraint(f"kind IN ({_KIND_LIST})", name="ck_calendars_kind"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#3A9B8C")
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="local")
    is_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_read_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(
        String(32), nullable=False, default=utc_now
    )
    updated_at: Mapped[str] = mapped_column(
        String(32), nullable=False, default=utc_now, onupdate=utc_now
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Calendar(id={self.id}, name={self.name!r}, kind={self.kind})>"


class CalendarEvent(Base):
    """Evento temporal propio (DATABASE.md sección 5.14).

    Integridad de pares temporales (CHECK en `0007`, revalidada en
    `service.py`): `all_day=1` usa `start_date`/`end_date` (fin inclusive) sin
    campos UTC; `all_day=0` usa `starts_at_utc`/`ends_at_utc` (canónicos
    `YYYY-MM-DDTHH:MM:SSZ`) sin fechas locales.
    """

    __tablename__ = "calendar_events"

    __table_args__ = (
        CheckConstraint(
            f"source_type IN ({_KIND_LIST})",
            name="ck_calendar_events_source_type",
        ),
        CheckConstraint(
            "status IN ('confirmed', 'tentative', 'cancelled')",
            name="ck_calendar_events_status",
        ),
        CheckConstraint(
            _TEMPORAL_PAIR_CHECK,
            name="ck_calendar_events_temporal_pair",
        ),
        Index("ix_calendar_events_calendar_id", "calendar_id"),
        Index("ix_calendar_events_starts_at_utc", "starts_at_utc"),
        Index("ix_calendar_events_ends_at_utc", "ends_at_utc"),
        Index("ix_calendar_events_start_date", "start_date"),
        Index("ix_calendar_events_end_date", "end_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    calendar_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("calendars.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    location: Mapped[str | None] = mapped_column(Text, nullable=True)
    all_day: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    start_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    starts_at_utc: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ends_at_utc: Mapped[str | None] = mapped_column(String(32), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Stage 3 (P2-1): la columna existe desde 0007; Stage 2 la ignora.
    rrule: Mapped[str | None] = mapped_column(Text, nullable=True)
    exdate: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="confirmed"
    )
    source_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="local"
    )
    created_at: Mapped[str] = mapped_column(
        String(32), nullable=False, default=utc_now
    )
    updated_at: Mapped[str] = mapped_column(
        String(32), nullable=False, default=utc_now, onupdate=utc_now
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<CalendarEvent(id={self.id}, title={self.title!r}, "
            f"all_day={self.all_day})>"
        )


class CalendarEventLink(Base):
    """Vinculación evento → entidad de otro módulo (DATABASE.md sección 5.15).

    Referencia polimórfica sin FK a `tasks`/`projects`/`habits`: la existencia
    se valida al crear/modificar y el borrado de la entidad dueña purga estos
    registros en la misma transacción (`calendar/links.py`, A1/P5).
    """

    __tablename__ = "calendar_event_links"

    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('task', 'project', 'habit')",
            name="ck_calendar_event_links_entity_type",
        ),
        Index("ix_calendar_event_links_entity", "entity_type", "entity_id"),
    )

    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("calendar_events.id", ondelete="CASCADE"),
        primary_key=True,
    )
    entity_type: Mapped[str] = mapped_column(String(20), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[str] = mapped_column(
        String(32), nullable=False, default=utc_now
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<CalendarEventLink(event_id={self.event_id}, "
            f"entity_type={self.entity_type}, entity_id={self.entity_id})>"
        )
