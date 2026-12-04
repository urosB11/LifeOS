"""Proyección unificada del rango (CAL-002 Stage 2, DESIGN_TASK.md §8).

Convierte una ventana de fechas locales en una lista ordenada de ítems
heterogéneos (`calendar_event` | `task_due` | `habit_scheduled`) SIN duplicar
datos: tareas y hábitos se derivan en cada consulta (§8 propiedades).

Propiedades (§8):
- **Solo lectura:** nunca escribe en `tasks` ni `habits`.
- **Sin N+1:** los vínculos, los títulos de entidades y los `habit_entries`
  se cargan por lote (una consulta por tipo).
- **Orden:** fecha local → todo el día primero → hora de inicio →
  `item_type` → título.
- **Nombres de campos (C6/A4):** el tipo sale en `item_type` y la
  procedencia del evento en `event_source`; la respuesta no incluye
  `source_type`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.clock import get_timezone
from app.modules.calendar.models import CalendarEvent, CalendarEventLink
from app.modules.calendar.repository import CalendarRepository
from app.modules.calendar.schemas import RangeResponse
from app.modules.habits.models import Habit, HabitEntry
from app.modules.habits.scheduling import scheduled_days
from app.modules.projects.models import Project
from app.modules.tasks.models import Task

# Orden de desempate por tipo de ítem (orden del contrato §2).
_ITEM_TYPE_ORDER = {"calendar_event": 0, "task_due": 1, "habit_scheduled": 2}


def _zone(label: str) -> ZoneInfo:
    try:
        return ZoneInfo(label)
    except Exception:
        return ZoneInfo("UTC")


def _parse_instant(value: str) -> datetime:
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(text)


def entity_titles(db, links: list[CalendarEventLink]) -> dict[tuple[str, str], str]:
    """Títulos de las entidades vinculadas, cargados por lote (sin N+1).

    Vive aquí (y no en `links.py`) porque `links.py` no puede importar los
    módulos dueños (`tasks`/`projects`/`habits`, A1/P5).
    """
    ids_by_type: dict[str, set[str]] = {}
    for link in links:
        ids_by_type.setdefault(link.entity_type, set()).add(link.entity_id)

    titles: dict[tuple[str, str], str] = {}
    if ids_by_type.get("task"):
        rows = db.execute(
            select(Task.id, Task.title).where(
                Task.id.in_(ids_by_type["task"])
            )
        ).all()
        titles.update({("task", rid): title for rid, title in rows})
    if ids_by_type.get("project"):
        rows = db.execute(
            select(Project.id, Project.name).where(
                Project.id.in_(ids_by_type["project"])
            )
        ).all()
        titles.update({("project", rid): name for rid, name in rows})
    if ids_by_type.get("habit"):
        rows = db.execute(
            select(Habit.id, Habit.name).where(
                Habit.id.in_(ids_by_type["habit"])
            )
        ).all()
        titles.update({("habit", rid): name for rid, name in rows})
    return titles


def _event_item(
    event: CalendarEvent,
    user_tz: str,
    link_titles: dict[tuple[str, str], str],
    links_by_event: dict[str, list[CalendarEventLink]],
) -> dict:
    """Ítem `calendar_event` con el grupo temporal exclusivo del tipo."""
    zone = _zone(user_tz)
    item: dict = {
        "id": event.id,
        "item_type": "calendar_event",
        "event_source": event.source_type,
        "calendar_id": event.calendar_id,
        "title": event.title,
        "description": event.description,
        "location": event.location,
        "all_day": event.all_day,
        "status": event.status,
        "is_recurring": bool(event.rrule),
        # Stage 2: `is_recurring`/`is_cancelled` siempre `false` (contrato
        # §2); la cancelación se expresa con `status="cancelled"`.
        "is_cancelled": False,
        # Red de seguridad secundaria (§8.5/§11.5): un vínculo cuya entidad
        # ya no existe se omite; nunca se devuelve un enlace roto ni un
        # título vacío que la UI pudiera presentar como entidad válida.
        "links": [
            {
                "entity_type": link.entity_type,
                "entity_id": link.entity_id,
                "title": link_titles[(link.entity_type, link.entity_id)],
            }
            for link in links_by_event.get(event.id, [])
            if (link.entity_type, link.entity_id) in link_titles
        ],
        "href": "#/calendar",
    }
    if event.all_day:
        # §7.1: fin inclusive, sin campos UTC (evita corrimientos de zona).
        item.update(
            {
                "start_date": event.start_date,
                "end_date": event.end_date,
            }
        )
    else:
        local_start = _parse_instant(event.starts_at_utc).astimezone(zone)
        local_end = _parse_instant(event.ends_at_utc).astimezone(zone)
        item.update(
            {
                "starts_at_utc": event.starts_at_utc,
                "ends_at_utc": event.ends_at_utc,
                "timezone": event.timezone,
                "local_start": local_start.isoformat(),
                "local_end": local_end.isoformat(),
                # Se informa por ocurrencia desde Stage 3 (§7.5).
                "dst_adjustment": None,
            }
        )
    return item


def _task_items(db, from_d: date, to_d: date) -> list[dict]:
    """Ítems `task_due`: tareas con `due_date` dentro de la ventana."""
    from_s, to_s = from_d.isoformat(), to_d.isoformat()
    rows = db.execute(
        select(Task).where(
            Task.due_date.is_not(None),
            Task.due_date >= from_s,
            Task.due_date <= to_s,
        )
    ).scalars().all()
    if not rows:
        return []

    project_ids = {t.project_id for t in rows if t.project_id}
    project_names: dict[str, str] = {}
    if project_ids:
        proj_rows = db.execute(
            select(Project.id, Project.name).where(Project.id.in_(project_ids))
        ).all()
        project_names = dict(proj_rows)

    return [
        {
            "id": task.id,
            "item_type": "task_due",
            "event_source": None,
            "title": task.title,
            "due_date": task.due_date,
            "priority": task.priority,
            "status": task.status,
            "project_id": task.project_id,
            "project_name": project_names.get(task.project_id),
            "href": "#/tasks",
        }
        for task in rows
    ]


def _habit_items(
    db, from_d: date, to_d: date
) -> list[dict]:
    """Ítems `habit_scheduled`: hábitos `active` × días programados.

    Los hábitos `paused`/`archived` no se proyectan (§8.4). Los entries del
    rango se cargan por lote y se cruzan por `(habit_id, entry_date)`.
    """
    habits = db.execute(
        select(Habit).where(Habit.status == "active")
    ).scalars().all()
    if not habits:
        return []

    from_s, to_s = from_d.isoformat(), to_d.isoformat()
    entry_rows = db.execute(
        select(HabitEntry).where(
            HabitEntry.entry_date >= from_s,
            HabitEntry.entry_date <= to_s,
        )
    ).scalars().all()
    entries = {(e.habit_id, e.entry_date): e for e in entry_rows}

    items: list[dict] = []
    for habit in habits:
        for day in scheduled_days(habit, from_d, to_d):
            day_s = day.isoformat()
            entry = entries.get((habit.id, day_s))
            items.append(
                {
                    "id": f"{habit.id}:{day_s}",
                    "item_type": "habit_scheduled",
                    "event_source": None,
                    "habit_id": habit.id,
                    "habit_name": habit.name,
                    "date": day_s,
                    "scheduled": True,
                    "entry_status": entry.status if entry else None,
                    "entry_value": entry.value if entry else None,
                    "href": "#/habits",
                }
            )
    return items


def _sort_key(item: dict, user_tz: str) -> tuple:
    """Orden §8.6: fecha local → all-day primero → hora → tipo → título."""
    item_type = item["item_type"]
    if item_type == "calendar_event":
        if item["all_day"]:
            local_date = item["start_date"]
            all_day_rank = 0
            start_time = "00:00:00"
        else:
            local = _parse_instant(item["starts_at_utc"]).astimezone(
                _zone(user_tz)
            )
            local_date = local.date().isoformat()
            all_day_rank = 1
            start_time = local.strftime("%H:%M:%S")
    elif item_type == "task_due":
        local_date = item["due_date"]
        all_day_rank = 1
        start_time = "00:00:00"
    else:  # habit_scheduled
        local_date = item["date"]
        all_day_rank = 1
        start_time = "00:00:00"
    return (
        local_date,
        all_day_rank,
        start_time,
        _ITEM_TYPE_ORDER[item_type],
        item.get("title") or item.get("habit_name") or "",
    )


def project_range(
    db,
    from_d: date,
    to_d: date,
    item_types: list[str] | None = None,
    calendar_ids: list[str] | None = None,
) -> RangeResponse:
    """Proyecta la ventana `[from_d, to_d]` (inclusive) en ítems ordenados.

    La validación de ventana (≤ 366 días, `from <= to`) la realiza el
    servicio antes de llamar aquí (§7.3).
    """
    wanted = (
        set(item_types)
        if item_types is not None
        else {"calendar_event", "task_due", "habit_scheduled"}
    )
    user_tz = get_timezone(db)
    items: list[dict] = []

    if "calendar_event" in wanted:
        # §7.4: de la medianoche local del `from` a la medianoche local del
        # día posterior a `to` (fin de ventana exclusive).
        zone = _zone(user_tz)
        from_utc = (
            datetime.combine(from_d, time.min, tzinfo=zone)
            .astimezone(UTC)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        to_utc = (
            datetime.combine(to_d + timedelta(days=1), time.min, tzinfo=zone)
            .astimezone(UTC)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        repo = CalendarRepository(db)
        events = repo.list_events_in_range(
            from_date=from_d.isoformat(),
            to_date=to_d.isoformat(),
            from_utc=from_utc,
            to_utc=to_utc,
            calendar_ids=calendar_ids,
        )
        event_ids = [e.id for e in events]
        links = repo.list_links_for_events(event_ids)
        links_by_event: dict[str, list[CalendarEventLink]] = {}
        for link in links:
            links_by_event.setdefault(link.event_id, []).append(link)
        titles = entity_titles(db, links)
        items.extend(
            _event_item(e, user_tz, titles, links_by_event)
            for e in events
        )

    if "task_due" in wanted:
        items.extend(_task_items(db, from_d, to_d))

    if "habit_scheduled" in wanted:
        items.extend(_habit_items(db, from_d, to_d))

    items.sort(key=lambda i: _sort_key(i, user_tz))

    return RangeResponse(
        range={"from": from_d.isoformat(), "to": to_d.isoformat()},
        # En Stage 2 no hay expansiones truncadas (§12.4: Stage 3).
        warnings=[],
        items=items,
    )
