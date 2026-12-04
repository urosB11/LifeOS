"""Servicio del Calendar Engine (CAL-002 Stage 2).

Casos de uso: CRUD de eventos, consulta por rango con proyección unificada
y registro de `activity_events` en la MISMA transacción que el cambio de
dominio (DATABASE.md sección 6). Nunca escribe en `tasks` ni `habits`.

Validación en dos capas (DESIGN_TASK.md sección 14): `schemas.py` cubre
tipos/formato (`422`); aquí viven las reglas de negocio (`400`), el orden
de fechas, la normalización UTC canónica, la alternativa local con reglas
DST de la sección 7.5 y la existencia de las entidades vinculadas.

Stage 2 no implementa recurrencia: una `rrule` explícita se rechaza con
`400 Regla de recurrencia no soportada` (P2-1: la expansión se activa en
Stage 3) y no hay ocurrencias (A3).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.clock import get_timezone
from app.db.activity import record_event
from app.modules.calendar.models import LOCAL_CALENDAR_ID, CalendarEvent
from app.modules.calendar.projection import entity_titles, project_range
from app.modules.calendar.repository import CalendarRepository
from app.modules.calendar.schemas import (
    CalendarOut,
    EventCreate,
    EventLinkIn,
    EventLinkOut,
    EventOut,
    EventPatch,
    RangeResponse,
)


class ConflictError(ValueError):
    """409: conflicto de integridad (calendario de solo lectura)."""


class NotFoundError(LookupError):
    """404: entidad inexistente."""


# --- Utilidades temporales (sección 7) --------------------------------------


def _zone(label: str | None) -> ZoneInfo | None:
    """ZoneInfo válido para la zona IANA dada, o None."""
    if not label:
        return None
    try:
        return ZoneInfo(label)
    except Exception:
        return None


def _parse_instant(value: str) -> datetime:
    """ISO 8601 aware (Z o offset) → datetime con zona."""
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(text)


def _canonical(dt: datetime) -> str:
    """Instante → formato canónico fijo `YYYY-MM-DDTHH:MM:SSZ` (§7.2)."""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_local_iso(canonical: str, tz_label: str) -> str:
    """Instante canónico → hora de pared con offset en la zona dada."""
    return _parse_instant(canonical).astimezone(ZoneInfo(tz_label)).isoformat()


def _normalize_local(value: str, tz_label: str) -> str:
    """Juego local → instante canónico, con las reglas DST de §7.

    - Se valida que el offset informado coincida con alguno de los dos
      offsets posibles de la hora de pared en la zona (offset contradictorio
      → `400`).
    - Hora ambigua (transición atrás): `fold=0` (primer offset, estable y
      determinista → `ambiguous_first`).
    - Hora inexistente (transición adelante): `fold=0` aplica el offset previo
      a la transición, lo que produce el primer instante válido posterior
      conservando los minutos (`02:30` → `03:30` → `gap_forward`); la
      ocurrencia nunca se descarta en silencio.
    """
    tz = _zone(tz_label)
    if tz is None:
        raise ValueError("Zona horaria inválida")
    provided = _parse_instant(value)
    wall = provided.replace(tzinfo=None)
    fold0 = wall.replace(tzinfo=tz, fold=0)
    fold1 = wall.replace(tzinfo=tz, fold=1)
    provided_offset = provided.utcoffset()
    if provided_offset not in (fold0.utcoffset(), fold1.utcoffset()):
        raise ValueError(
            "El offset de local_start/local_end no coincide con la zona indicada"
        )
    # fold=0 cubre los tres casos: hora normal, ambigua (primer offset) e
    # inexistente (hueco desplazado al primer instante válido posterior).
    return _canonical(fold0.astimezone(UTC))


def _validate_zone(label: str | None) -> None:
    if label is not None and _zone(label) is None:
        raise ValueError("Zona horaria inválida")


def _local_midnight_utc(day: str, zone: ZoneInfo) -> str:
    """Medianoche local del día `YYYY-MM-DD` → instante canónico UTC."""
    d = date.fromisoformat(day)
    return (
        datetime.combine(d, time.min, tzinfo=zone)
        .astimezone(UTC)
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    )


def _next_day(day: str) -> str:
    """Día siguiente a `YYYY-MM-DD` (para el borde exclusivo de la ventana)."""
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def _validate_date_str(value: str | None, label: str) -> str | None:
    """Exige el formato estricto `YYYY-MM-DD`.

    `date.fromisoformat` acepta además la forma compacta `20261201`, que el
    contrato no permite, así que el formato se valida antes.
    """
    if value is None:
        return None
    ok = (
        len(value) == 10
        and value[4] == "-"
        and value[7] == "-"
        and value[:4].isdigit()
        and value[5:7].isdigit()
        and value[8:].isdigit()
    )
    if not ok:
        raise ValueError(
            f"Formato de fecha inválido ({label}): se requiere YYYY-MM-DD"
        )
    return value


# --- Servicio ---------------------------------------------------------------


class CalendarService:
    """Casos de uso del calendario (Stage 2)."""

    def __init__(self, repo: CalendarRepository, db):
        self.repo = repo
        self.db = db

    # --- calendarios -------------------------------------------------------

    def list_calendars(self) -> list[CalendarOut]:
        return [
            CalendarOut.model_validate(c) for c in self.repo.list_calendars()
        ]

    # --- eventos: lectura --------------------------------------------------

    def get(self, event_id: str) -> EventOut | None:
        event = self.repo.get_event(event_id)
        if event is None:
            return None
        return self._out(event)

    def list_events(
        self, from_date: str | None = None, to_date: str | None = None
    ) -> list[EventOut]:
        """Lista eventos propios visibles (filtro por solapamiento §7.4).

        `from`/`to` son opcionales e inclusivos; el filtro usa la misma regla
        de solapamiento que `/range`: un evento que empieza antes de la
        ventana pero la solapa **sí** aparece.
        """
        _validate_date_str(from_date, "from")
        _validate_date_str(to_date, "to")
        if from_date and to_date and from_date > to_date:
            raise ValueError(
                "La fecha de inicio debe ser anterior o igual a la de fin"
            )
        zone = _zone(get_timezone(self.db)) or ZoneInfo("UTC")
        from_utc = (
            _local_midnight_utc(from_date, zone) if from_date else None
        )
        to_utc = (
            _local_midnight_utc(_next_day(to_date), zone) if to_date else None
        )
        events = self.repo.list_events_in_range(
            from_date=from_date,
            to_date=to_date,
            from_utc=from_utc,
            to_utc=to_utc,
        )
        links_by_event = self._link_outs_batch([e.id for e in events])
        rows: list[tuple[str, int, str, EventOut]] = []
        for event in events:
            if event.all_day:
                local_date = event.start_date or ""
                all_day_rank = 0
                start_time = "00:00:00"
            else:
                local = _parse_instant(event.starts_at_utc).astimezone(zone)
                local_date = local.date().isoformat()
                all_day_rank = 1
                start_time = local.strftime("%H:%M:%S")
            rows.append(
                (
                    local_date,
                    all_day_rank,
                    start_time,
                    self._out(event, links_by_event.get(event.id, [])),
                )
            )
        rows.sort(key=lambda r: (r[0], r[1], r[2]))
        return [row[3] for row in rows]

    def range(
        self,
        from_str: str,
        to_str: str,
        item_types: list[str] | None = None,
        calendar_ids: list[str] | None = None,
    ) -> RangeResponse:
        """Proyección unificada del rango (FR-CAL-02, contrato §2)."""
        _validate_date_str(from_str, "from")
        _validate_date_str(to_str, "to")
        try:
            from_d = date.fromisoformat(from_str)
            to_d = date.fromisoformat(to_str)
        except (ValueError, TypeError) as exc:
            raise ValueError(
                "Formato de fecha inválido: se requiere YYYY-MM-DD"
            ) from exc
        if from_d > to_d:
            raise ValueError(
                "La fecha de inicio debe ser anterior o igual a la de fin"
            )
        if (to_d - from_d).days + 1 > 366:
            raise ValueError(
                "La ventana de consulta no puede superar los 366 días"
            )
        allowed = {"calendar_event", "task_due", "habit_scheduled"}
        if item_types is not None:
            unknown = [t for t in item_types if t not in allowed]
            if unknown:
                raise ValueError(
                    f"Tipo de ítem inválido: {', '.join(sorted(unknown))}"
                )
        return project_range(
            self.db,
            from_d,
            to_d,
            item_types=item_types,
            calendar_ids=calendar_ids,
        )

    # --- eventos: escritura ------------------------------------------------

    def create(self, data: EventCreate) -> EventOut:
        calendar_id = data.calendar_id or LOCAL_CALENDAR_ID
        calendar = self.repo.get_calendar(calendar_id)
        if calendar is None:
            raise NotFoundError("Calendario no encontrado")
        if calendar.is_read_only:
            raise ConflictError("El calendario es de solo lectura")

        payload = data.model_dump()
        payload.pop("calendar_id", None)
        # Stage 2 no incluye recurrencia. Rechazar una regla explícita evita
        # perder una intención en silencio; la columna `rrule` ya existe para
        # Stage 3, pero la API todavía no puede expandirla.
        if payload.get("rrule") is not None:
            raise ValueError(
                "Regla de recurrencia no soportada: "
                "la recurrencia estará disponible en Stage 3"
            )
        payload.pop("rrule", None)
        links_in = payload.pop("links", None)

        fields = self._resolve_temporal(None, payload)
        for key in ("title", "description", "location", "status"):
            fields[key] = payload[key]
        # Invariante §6.1: la procedencia del evento coincide con el tipo
        # del calendario contenedor. En Stage 2 solo existe `Local`, pero
        # derivarlo del calendario evita persistir un `source_type` fijo
        # incompatible si se prepara un calendario adicional.
        fields["source_type"] = calendar.kind

        event = self.repo.create_event(
            {"calendar_id": calendar_id, **fields}
        )
        resolved_links = self._resolve_links(links_in)
        if resolved_links:
            self.repo.replace_links(event.id, resolved_links)
        record_event(
            self.db,
            event_type="calendar_event.created",
            entity_type="calendar_event",
            entity_id=event.id,
            metadata={
                "all_day": event.all_day,
                "has_links": bool(resolved_links),
            },
        )
        return self._out(event)

    def update(self, event_id: str, patch: EventPatch) -> EventOut | None:
        event = self.repo.get_event(event_id)
        if event is None:
            return None
        calendar = self.repo.get_calendar(event.calendar_id)
        if calendar is not None and calendar.is_read_only:
            raise ConflictError("El calendario es de solo lectura")

        payload = {
            key: value
            for key, value in patch.model_dump(exclude_unset=True).items()
            # `null` explícito limpia description/location; en el resto de
            # campos un null significa "ausente" (A2, §14).
            if key in ("description", "location") or value is not None
        }
        if not payload:
            # PATCH vacío → 200 con el recurso actual y sin actividad.
            return self._out(event)

        if "calendar_id" in payload:
            new_calendar = payload.pop("calendar_id")
            if new_calendar != event.calendar_id:
                raise ValueError("No se puede cambiar el calendario de un evento")
        if payload.get("rrule") is not None:
            raise ValueError(
                "Regla de recurrencia no soportada: "
                "la recurrencia estará disponible en Stage 3"
            )
        payload.pop("rrule", None)

        # Todas las validaciones corren sobre el estado final combinado
        # (persistido ← payload), no sobre el payload parcial (A2, §14).
        fields = self._resolve_temporal(event, payload)
        resolved_links = None
        if "links" in payload:
            resolved_links = self._resolve_links(payload["links"])

        for key in ("title", "description", "location", "status"):
            if key in payload:
                fields[key] = payload[key]

        # `changed_fields` informa los campos **persistidos** que cambian
        # (p. ej. `starts_at_utc`), no las claves del request (`local_start`).
        changed = sorted(
            self._changed_fields(event, fields, payload, resolved_links)
        )

        if resolved_links is not None:
            self.repo.replace_links(event.id, resolved_links)

        if not changed:
            # PATCH sin efectos reales (mismos valores o campos ignorados en
            # Stage 2): 200 con el recurso actual, sin escritura ni evento
            # de actividad.
            return self._out(event)

        updated = self.repo.update_event(event, fields)
        record_event(
            self.db,
            event_type="calendar_event.updated",
            entity_type="calendar_event",
            entity_id=event_id,
            metadata={"changed_fields": changed},
        )
        return self._out(updated)

    def delete(self, event_id: str) -> bool:
        event = self.repo.get_event(event_id)
        if event is None:
            return False
        calendar = self.repo.get_calendar(event.calendar_id)
        if calendar is not None and calendar.is_read_only:
            raise ConflictError("El calendario es de solo lectura")
        # Los vínculos se borran en cascada (FK ON DELETE CASCADE) dentro de
        # la misma transacción (§11.4).
        self.repo.delete_event(event)
        record_event(
            self.db,
            event_type="calendar_event.deleted",
            entity_type="calendar_event",
            entity_id=event_id,
            metadata={},
        )
        return True

    def _changed_fields(
        self,
        event: CalendarEvent,
        fields: dict,
        payload: dict,
        resolved_links: list[tuple[str, str]] | None,
    ) -> set[str]:
        """Nombres de campo persistidos que cambian (contrato §5).

        Se reportan los nombres de las columnas afectadas (`starts_at_utc`,
        `title`, `links`…), no las claves del request (`local_start`).
        """
        changed: set[str] = set()
        for key, value in fields.items():
            if getattr(event, key, None) != value:
                changed.add(key)
        for key in ("title", "description", "location", "status"):
            if key in payload and getattr(event, key) != payload[key]:
                changed.add(key)
        if resolved_links is not None:
            current = {
                (link.entity_type, link.entity_id)
                for link in self.repo.get_links(event.id)
            }
            if current != set(resolved_links):
                changed.add("links")
        return changed

    # --- validación de estado final (A2, §7.5, §14) ------------------------

    def _resolve_temporal(
        self, current: CalendarEvent | None, payload: dict
    ) -> dict:
        """Valida el estado final combinado y devuelve los campos temporales.

        Juegos mutuamente excluyentes (§7.5): UTC canónico
        (`starts_at_utc`+`ends_at_utc`) o local completo
        (`local_start`+`local_end`+`timezone`). En un evento de día completo
        solo aplican `start_date`/`end_date` (fin inclusive).
        """
        is_patch = current is not None
        incoming_all_day = (
            payload.get("all_day")
            if payload.get("all_day") is not None
            else (current.all_day if current else False)
        )
        all_day_changed = current is not None and incoming_all_day != current.all_day

        utc_in = {
            k: payload[k]
            for k in ("starts_at_utc", "ends_at_utc")
            if payload.get(k) is not None
        }
        date_in = {
            k: payload[k]
            for k in ("start_date", "end_date")
            if payload.get(k) is not None
        }
        local_in = {
            k: payload[k]
            for k in ("local_start", "local_end")
            if payload.get(k) is not None
        }
        payload_tz = payload.get("timezone")

        if incoming_all_day:
            # --- Evento de día completo (§7.1) ---
            if utc_in or local_in:
                raise ValueError(
                    "Campos de fecha incompatibles con el tipo de evento"
                )
            # Una zona enviada en un PATCH que no cambia `all_day` se valida
            # siempre y se conserva (contrato §5). Al cambiar a all-day se
            # descarta junto con el par UTC (P1-2).
            if payload_tz is not None:
                _validate_zone(payload_tz)
            if is_patch and not all_day_changed:
                start_date = date_in.get("start_date", current.start_date)
                end_date = date_in.get("end_date", current.end_date)
                timezone = payload_tz if payload_tz is not None else current.timezone
            else:
                start_date = date_in.get("start_date")
                end_date = date_in.get("end_date")
                timezone = None
            if start_date is None or end_date is None:
                raise ValueError(
                    "Faltan campos de inicio y fin para un evento de día completo"
                )
            if end_date < start_date:
                raise ValueError(
                    "La fecha de fin debe ser posterior o igual a la de inicio"
                )
            return {
                "all_day": True,
                "start_date": start_date,
                "end_date": end_date,
                "starts_at_utc": None,
                "ends_at_utc": None,
                "timezone": timezone,
            }

        # --- Evento con horario (§7.2, §7.5) ---
        if date_in:
            raise ValueError(
                "Campos de fecha incompatibles con el tipo de evento"
            )

        if local_in:
            # Mezcla de juegos → incompatible (§7.5) antes que la
            # completitud, para respetar el mensaje del contrato §3.
            if utc_in:
                raise ValueError(
                    "Campos de fecha incompatibles con el tipo de evento"
                )
            if len(local_in) < 2 or payload_tz is None:
                raise ValueError(
                    "Campos locales incompletos: se requiere local_start, "
                    "local_end y timezone"
                )
            _validate_zone(payload_tz)
            starts = _normalize_local(local_in["local_start"], payload_tz)
            ends = _normalize_local(local_in["local_end"], payload_tz)
            tz_label = payload_tz
        else:
            if is_patch and not all_day_changed:
                starts = utc_in.get("starts_at_utc", current.starts_at_utc)
                ends = utc_in.get("ends_at_utc", current.ends_at_utc)
                tz_label = payload_tz
                if tz_label is None:
                    tz_label = current.timezone or get_timezone(self.db)
            else:
                # Alta o cambio de tipo hacia timed: el juego debe llegar
                # completo en el payload (P1-2: timezone por defecto del
                # usuario si el payload no la trae).
                starts = utc_in.get("starts_at_utc")
                ends = utc_in.get("ends_at_utc")
                tz_label = payload_tz or get_timezone(self.db)
            if starts is None or ends is None:
                raise ValueError(
                    "Faltan campos de inicio y fin para un evento con horario"
                )
            _validate_zone(tz_label)
            starts = _canonical(_parse_instant(starts))
            ends = _canonical(_parse_instant(ends))

        if _parse_instant(starts) >= _parse_instant(ends):
            raise ValueError(
                "La fecha de fin debe ser posterior a la de inicio"
            )
        return {
            "all_day": False,
            "starts_at_utc": starts,
            "ends_at_utc": ends,
            "start_date": None,
            "end_date": None,
            "timezone": tz_label,
        }

    def _get_entity(self, entity_type: str, entity_id: str):
        if entity_type == "task":
            from app.modules.tasks.models import Task

            return self.db.get(Task, entity_id)
        if entity_type == "project":
            from app.modules.projects.models import Project

            return self.db.get(Project, entity_id)
        if entity_type == "habit":
            from app.modules.habits.models import Habit

            return self.db.get(Habit, entity_id)
        return None

    def _resolve_links(
        self, links_in: list[EventLinkIn] | list[dict] | None
    ) -> list[tuple[str, str]] | None:
        """Valida tipo y existencia de las entidades (→ 400). `None` = sin cambios."""
        if links_in is None:
            return None
        resolved: list[tuple[str, str]] = []
        for link in links_in:
            entity_type = (
                link.entity_type if isinstance(link, EventLinkIn) else link["entity_type"]
            )
            entity_id = (
                link.entity_id if isinstance(link, EventLinkIn) else link["entity_id"]
            )
            if entity_type not in ("task", "project", "habit"):
                raise ValueError("Tipo de entidad vinculada no soportado")
            if self._get_entity(entity_type, entity_id) is None:
                raise ValueError("La entidad vinculada no existe")
            key = (entity_type, entity_id)
            if key not in resolved:
                resolved.append(key)
        return resolved

    # --- respuestas --------------------------------------------------------

    def _link_outs(self, event_id: str) -> list[EventLinkOut]:
        """Títulos de los vínculos; los huérfanos se omiten (red de seguridad
        secundaria de §11.5: la purga transaccional es la garantía)."""
        out: list[EventLinkOut] = []
        for link in self.repo.get_links(event_id):
            entity = self._get_entity(link.entity_type, link.entity_id)
            if entity is None:
                continue
            title = (
                entity.title
                if hasattr(entity, "title")
                else getattr(entity, "name", "")
            )
            out.append(
                EventLinkOut(
                    entity_type=link.entity_type,
                    entity_id=link.entity_id,
                    title=title,
                )
            )
        return out

    def _link_outs_batch(
        self, event_ids: list[str]
    ) -> dict[str, list[EventLinkOut]]:
        """Vínculos de varios eventos en un solo lote (sin N+1)."""
        if not event_ids:
            return {}
        links = self.repo.list_links_for_events(event_ids)
        titles = entity_titles(self.db, links)
        out: dict[str, list[EventLinkOut]] = {}
        for link in links:
            title = titles.get((link.entity_type, link.entity_id))
            if title is None:
                # Red de seguridad secundaria: vínculo huérfano → se omite.
                continue
            out.setdefault(link.event_id, []).append(
                EventLinkOut(
                    entity_type=link.entity_type,
                    entity_id=link.entity_id,
                    title=title,
                )
            )
        return out

    def _out(
        self,
        event: CalendarEvent,
        links: list[EventLinkOut] | None = None,
    ) -> EventOut:
        user_tz = get_timezone(self.db)
        timed = not event.all_day
        return EventOut(
            id=event.id,
            event_source=event.source_type,
            calendar_id=event.calendar_id,
            title=event.title,
            description=event.description,
            location=event.location,
            all_day=event.all_day,
            status=event.status,
            is_recurring=bool(event.rrule),
            # Stage 2: `is_recurring`/`is_cancelled` existen desde Stage 3 y
            # siempre valen `false` (contrato §2). La cancelación de un evento
            # propio se expresa con `status="cancelled"`.
            is_cancelled=False,
            links=links if links is not None else self._link_outs(event.id),
            href="#/calendar",
            created_at=event.created_at,
            updated_at=event.updated_at,
            starts_at_utc=event.starts_at_utc if timed else None,
            ends_at_utc=event.ends_at_utc if timed else None,
            timezone=event.timezone if timed else None,
            local_start=(
                _to_local_iso(event.starts_at_utc, user_tz) if timed else None
            ),
            local_end=(
                _to_local_iso(event.ends_at_utc, user_tz) if timed else None
            ),
            dst_adjustment=None,  # se informa por ocurrencia desde Stage 3
            start_date=event.start_date if not timed else None,
            end_date=event.end_date if not timed else None,
        )
