"""Seam de purga de vínculos huérfanos (CAL-002, A1/P5 aprobada).

`purge_entity_links` elimina los `calendar_event_links` de una entidad
antes de que su servicio dueño borre la fila, **en la misma sesión y
transacción** (`get_db()` confirma o revoca todo junto): no puede quedar
una entidad borrada con vínculos, ni vínculos sin entidad.

Reglas de dependencia (DESIGN_TASK.md sección 11):
- Este módulo NO importa `tasks`, `projects`, `habits` ni `projection`;
  solo SQLAlchemy y los propios modelos del calendario.
- La dependencia es unidireccional: los servicios dueños → `calendar.links`.
- `calendar/__init__.py` permanece vacío para evitar ciclos de importación.
"""

from __future__ import annotations

from sqlalchemy import delete

from app.modules.calendar.models import CalendarEventLink


def purge_entity_links(db, entity_type: str, entity_id: str) -> int:
    """Borra los vínculos del calendario hacia una entidad. Devuelve filas."""
    result = db.execute(
        delete(CalendarEventLink).where(
            CalendarEventLink.entity_type == entity_type,
            CalendarEventLink.entity_id == entity_id,
        )
    )
    db.flush()
    return result.rowcount or 0
