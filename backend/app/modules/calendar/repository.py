"""Repositorio del Calendar Engine (CAL-002 Stage 2).

Consultas SQLAlchemy síncronas: CRUD de calendarios/eventos/vínculos y el
filtro de solapamiento por rango de la sección 7.4 de `DESIGN_TASK.md`:

- timed: `starts_at_utc < to_end_utc AND ends_at_utc > from_start_utc`
  (solapamiento estricto; un evento que termina exactamente al inicio del
  rango no se incluye);
- all-day: `start_date <= to AND end_date >= from` (fin inclusive).
"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.utils import utc_now
from app.modules.calendar.models import (
    Calendar,
    CalendarEvent,
    CalendarEventLink,
)


class CalendarRepository:
    """Acceso a datos de calendarios, eventos y vínculos."""

    def __init__(self, db: Session):
        self.db = db

    # --- calendarios -------------------------------------------------------

    def list_calendars(self) -> list[Calendar]:
        stmt = select(Calendar).order_by(Calendar.name.asc())
        return list(self.db.execute(stmt).scalars().all())

    def get_calendar(self, calendar_id: str) -> Calendar | None:
        return self.db.get(Calendar, calendar_id)

    def visible_calendar_ids(self) -> list[str]:
        stmt = select(Calendar.id).where(Calendar.is_visible.is_(True))
        return list(self.db.execute(stmt).scalars().all())

    # --- eventos -----------------------------------------------------------

    def get_event(self, event_id: str) -> CalendarEvent | None:
        return self.db.get(CalendarEvent, event_id)

    def create_event(self, data: dict) -> CalendarEvent:
        event = CalendarEvent(**data)
        self.db.add(event)
        self.db.flush()
        return event

    def update_event(self, event: CalendarEvent, data: dict) -> CalendarEvent:
        for field, value in data.items():
            setattr(event, field, value)
        event.updated_at = utc_now()
        self.db.add(event)
        self.db.flush()
        return event

    def delete_event(self, event: CalendarEvent) -> None:
        self.db.delete(event)
        self.db.flush()

    def list_events(self) -> list[CalendarEvent]:
        """Lista todos los eventos ordenados por fecha/hora de inicio.

        El filtrado por ventana vive en `service.list_events` (en memoria,
        con la zona del usuario), porque un evento timed no tiene
        `start_date` local en SQLite y el filtro SQL excluiría sus filas.
        """
        stmt = select(CalendarEvent).order_by(
            CalendarEvent.start_date.asc(),
            CalendarEvent.starts_at_utc.asc(),
            CalendarEvent.title.asc(),
        )
        return list(self.db.execute(stmt).scalars().all())

    def list_events_in_range(
        self,
        *,
        from_date: str | None = None,
        to_date: str | None = None,
        from_utc: str | None = None,
        to_utc: str | None = None,
        calendar_ids: list[str] | None = None,
    ) -> list[CalendarEvent]:
        """Eventos visibles que intersectan la ventana (sección 7.4).

        Los límites son opcionales: `None` significa "sin cota" de ese lado
        (lo usa el listado `GET /calendar/events` con un solo borde).
        `from_utc`/`to_utc` son los instantes canónicos de la medianoche
        local de `from` y del día posterior a `to` en la zona del usuario.
        """
        visible = self.visible_calendar_ids()
        stmt = select(CalendarEvent).where(
            CalendarEvent.calendar_id.in_(visible)
        )
        if calendar_ids is not None:
            stmt = stmt.where(CalendarEvent.calendar_id.in_(calendar_ids))

        all_day_cond = CalendarEvent.all_day.is_(True)
        if to_date is not None:
            all_day_cond = all_day_cond & (CalendarEvent.start_date <= to_date)
        if from_date is not None:
            all_day_cond = all_day_cond & (CalendarEvent.end_date >= from_date)

        timed_cond = CalendarEvent.all_day.is_(False)
        if to_utc is not None:
            timed_cond = timed_cond & (CalendarEvent.starts_at_utc < to_utc)
        if from_utc is not None:
            timed_cond = timed_cond & (CalendarEvent.ends_at_utc > from_utc)

        stmt = stmt.where(all_day_cond | timed_cond).order_by(
            CalendarEvent.start_date.asc(),
            CalendarEvent.starts_at_utc.asc(),
        )
        return list(self.db.execute(stmt).scalars().all())

    # --- vínculos ----------------------------------------------------------

    def list_links_for_events(
        self, event_ids: list[str]
    ) -> list[CalendarEventLink]:
        if not event_ids:
            return []
        stmt = select(CalendarEventLink).where(
            CalendarEventLink.event_id.in_(event_ids)
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_links(self, event_id: str) -> list[CalendarEventLink]:
        stmt = select(CalendarEventLink).where(
            CalendarEventLink.event_id == event_id
        )
        return list(self.db.execute(stmt).scalars().all())

    def replace_links(
        self, event_id: str, links: list[tuple[str, str]]
    ) -> None:
        """Reemplaza el conjunto de vínculos del evento (A2: `[]` lo vacía)."""
        self.db.execute(
            delete(CalendarEventLink).where(
                CalendarEventLink.event_id == event_id
            )
        )
        for entity_type, entity_id in links:
            self.db.add(
                CalendarEventLink(
                    event_id=event_id,
                    entity_type=entity_type,
                    entity_id=entity_id,
                )
            )
        self.db.flush()
