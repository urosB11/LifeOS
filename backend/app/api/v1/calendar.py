"""Rutas API del Calendar Engine (CAL-002 Stage 2).

Superficie Stage 2 (DESIGN_TASK.md §9, API_CONTRACTS.md §1):
`GET /calendar/range`, `GET|POST /calendar/events`,
`GET|PATCH|DELETE /calendar/events/{id}` y `GET /calendar/calendars`.

Errores con el envoltorio `{"detail": "mensaje en español}` idéntico a
`habits.py`: `400` regla de negocio, `404` inexistente, `409` integridad,
`422` validación Pydantic.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.db.session import get_db
from app.modules.calendar.repository import CalendarRepository
from app.modules.calendar.schemas import (
    CalendarOut,
    EventCreate,
    EventOut,
    EventPatch,
    RangeResponse,
)
from app.modules.calendar.service import (
    CalendarService,
    ConflictError,
    NotFoundError,
)

router = APIRouter(prefix="/calendar", tags=["calendar"])


def _service(db=Depends(get_db)) -> CalendarService:
    return CalendarService(repo=CalendarRepository(db), db=db)


def _event_or_404(event: EventOut | None) -> EventOut:
    if event is None:
        raise HTTPException(status_code=404, detail="Evento no encontrado")
    return event


@router.get("/range", response_model=RangeResponse)
def range_projection(
    from_: str = Query(..., alias="from", description="YYYY-MM-DD inicio"),
    to: str = Query(..., description="YYYY-MM-DD fin"),
    item_types: str | None = Query(
        None,
        description="CSV de calendar_event,task_due,habit_scheduled",
    ),
    calendar_ids: str | None = Query(
        None, description="CSV de calendarios (solo calendar_event)"
    ),
    service: CalendarService = Depends(_service),
):
    """Proyección unificada de solo lectura (FR-CAL-02)."""
    types_list = (
        [t.strip() for t in item_types.split(",") if t.strip()]
        if item_types
        else None
    )
    calendars_list = (
        [c.strip() for c in calendar_ids.split(",") if c.strip()]
        if calendar_ids
        else None
    )
    try:
        return service.range(from_, to, types_list, calendars_list)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/calendars", response_model=list[CalendarOut])
def list_calendars(service: CalendarService = Depends(_service)):
    """Lista los calendarios disponibles (Stage 2: el sembrado `Local`)."""
    return service.list_calendars()


@router.get("/events", response_model=list[EventOut])
def list_events(
    from_: str | None = Query(None, alias="from", description="YYYY-MM-DD"),
    to: str | None = Query(None, description="YYYY-MM-DD"),
    service: CalendarService = Depends(_service),
):
    """Lista eventos propios con filtro opcional de fechas locales."""
    try:
        return service.list_events(from_, to)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/events",
    response_model=EventOut,
    status_code=status.HTTP_201_CREATED,
)
def create_event(
    event_in: EventCreate, service: CalendarService = Depends(_service)
):
    """Crea un evento propio (FR-CAL-03)."""
    try:
        return service.create(event_in)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/events/{event_id}", response_model=EventOut)
def get_event(event_id: str, service: CalendarService = Depends(_service)):
    """Detalle de un evento con vínculos resueltos."""
    return _event_or_404(service.get(event_id))


@router.patch("/events/{event_id}", response_model=EventOut)
def update_event(
    event_id: str,
    patch: EventPatch,
    service: CalendarService = Depends(_service),
):
    """Actualización parcial validada sobre el estado final (A2, §14)."""
    try:
        updated = service.update(event_id, patch)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _event_or_404(updated)


@router.delete(
    "/events/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_event(event_id: str, service: CalendarService = Depends(_service)):
    """Borrado físico con sus vínculos en la misma transacción (§11.4)."""
    try:
        deleted = service.delete(event_id)
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="Evento no encontrado")
