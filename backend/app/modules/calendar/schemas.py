"""Esquemas Pydantic del Calendar Engine (CAL-002 Stage 2).

Validación en dos capas (DESIGN_TASK.md sección 14): aquí viven tipos,
trim, longitudes y formato de fechas (`422`); las reglas de negocio
(presencia condicional, orden, juegos mutuamente excluyentes, zona IANA,
entidades vinculadas) viven en `service.py` y responden `400`.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_serializer, model_validator

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Instante ISO 8601: acepta sufijo Z o offset explícito; el servicio lo
# normaliza al formato canónico `YYYY-MM-DDTHH:MM:SSZ`.
_UTC_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:\d{2})$"
)
# Hora de pared ISO 8601 CON offset (alternativa local, P2-9).
_LOCAL_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?[+-]\d{2}:\d{2}$"
)

ENTITY_TYPES = ("task", "project", "habit")
EVENT_STATUSES = ("confirmed", "tentative", "cancelled")

# Grupos temporales mutuamente excluyentes (sección 6.1 / contrato §2):
# la respuesta incluye SOLO el grupo aplicable al tipo de evento.
_TIMED_FIELDS = (
    "starts_at_utc",
    "ends_at_utc",
    "timezone",
    "local_start",
    "local_end",
    "dst_adjustment",
)
_ALL_DAY_FIELDS = ("start_date", "end_date")


def _validate_date(value: str | None) -> str | None:
    if value is not None and not _DATE_RE.fullmatch(value):
        raise ValueError("La fecha debe tener formato YYYY-MM-DD")
    if value is not None:
        # Valida calendario real (2026-13-40 no pasa).
        datetime.strptime(value, "%Y-%m-%d")
    return value


def _validate_utc(value: str | None) -> str | None:
    if value is not None and not _UTC_RE.fullmatch(value):
        raise ValueError(
            "El instante UTC debe ser ISO 8601 con sufijo Z o con offset "
            "(por ejemplo 2026-12-15T14:00:00Z)"
        )
    return value


def _validate_local(value: str | None) -> str | None:
    if value is not None and not _LOCAL_RE.fullmatch(value):
        raise ValueError(
            "La hora local debe ser ISO 8601 con offset "
            "(por ejemplo 2026-12-15T11:00:00-03:00)"
        )
    return value


class EventLinkIn(BaseModel):
    """Referencia a una entidad de otro módulo (sin FK; se valida existencia).

    `entity_type` es `str` y no `Literal`: el contrato §3 exige `400 Tipo de
    entidad vinculada no soportado` desde el servicio, no un `422` de
    Pydantic. El servicio rechaza los valores fuera de `task`/`project`/
    `habit`.
    """

    entity_type: str = Field(..., min_length=1, max_length=20)
    entity_id: str = Field(..., min_length=1, max_length=36)


class EventLinkOut(BaseModel):
    entity_type: str
    entity_id: str
    title: str


class CalendarOut(BaseModel):
    id: str
    name: str
    color: str
    kind: str
    is_visible: bool
    is_read_only: bool

    model_config = {"from_attributes": True}


class EventCreate(BaseModel):
    """Alta de evento (contrato §3).

    La presencia condicional por `all_day` se exige aquí para que responda
    `422` (validación Pydantic); los juegos mutuamente excluyentes y el
    orden de fechas responden `400` desde el servicio.
    """

    model_config = {"populate_by_name": True}

    calendar_id: str | None = Field(default=None, max_length=36)
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    all_day: bool = False
    start_date: str | None = Field(default=None, max_length=10)
    end_date: str | None = Field(default=None, max_length=10)
    starts_at_utc: str | None = Field(default=None, max_length=40)
    ends_at_utc: str | None = Field(default=None, max_length=40)
    timezone: str | None = Field(default=None, max_length=64)
    local_start: str | None = Field(default=None, max_length=40)
    local_end: str | None = Field(default=None, max_length=40)
    status: str = "confirmed"
    # Stage 3 (P2-1): en Stage 2 el servicio rechaza la regla con `400`
    # ("Regla de recurrencia no soportada") para no perder la intención.
    rrule: str | None = Field(default=None, max_length=2000)
    links: list[EventLinkIn] | None = None

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("El título no puede estar vacío")
        return value.strip()

    @field_validator("description", "location")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("status")
    @classmethod
    def status_valid(cls, value: str) -> str:
        if value not in EVENT_STATUSES:
            raise ValueError(
                f"Estado inválido: {value}. Valores permitidos: {sorted(EVENT_STATUSES)}"
            )
        return value

    @field_validator("start_date", "end_date")
    @classmethod
    def date_format(cls, value: str | None) -> str | None:
        return _validate_date(value)

    @field_validator("starts_at_utc", "ends_at_utc")
    @classmethod
    def utc_format(cls, value: str | None) -> str | None:
        return _validate_utc(value)

    @field_validator("local_start", "local_end")
    @classmethod
    def local_format(cls, value: str | None) -> str | None:
        return _validate_local(value)

    @model_validator(mode="after")
    def temporal_pair_present(self) -> EventCreate:
        """Exige presencia temporal según `all_day` (→ 422).

        Juego local INCOMPLETO no se rechaza aquí: el contrato §3 exige
        `400 Campos locales incompletos...` desde el servicio, así que solo
        se llega a este punto si hay algún extremo local o el par UTC.
        """
        if self.all_day:
            if self.start_date is None or self.end_date is None:
                raise ValueError(
                    "Un evento de día completo requiere start_date y end_date"
                )
        else:
            has_utc = self.starts_at_utc is not None and self.ends_at_utc is not None
            has_any_local = (
                self.local_start is not None or self.local_end is not None
            )
            if not has_utc and not has_any_local:
                raise ValueError(
                    "Un evento con horario requiere starts_at_utc y ends_at_utc "
                    "(o el juego local completo local_start, local_end y timezone)"
                )
        return self


class EventPatch(BaseModel):
    """Actualización parcial (contrato §5): todos los campos opcionales.

    La semántica de estado final (A2) y la presencia condicional se resuelven
    en `service.py` con `400`; aquí solo tipos y formato (`422`).
    """

    model_config = {"populate_by_name": True}

    calendar_id: str | None = Field(default=None, max_length=36)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    all_day: bool | None = None
    start_date: str | None = Field(default=None, max_length=10)
    end_date: str | None = Field(default=None, max_length=10)
    starts_at_utc: str | None = Field(default=None, max_length=40)
    ends_at_utc: str | None = Field(default=None, max_length=40)
    timezone: str | None = Field(default=None, max_length=64)
    local_start: str | None = Field(default=None, max_length=40)
    local_end: str | None = Field(default=None, max_length=40)
    status: str | None = None
    rrule: str | None = Field(default=None, max_length=2000)
    links: list[EventLinkIn] | None = None

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("El título no puede estar vacío")
        return value.strip() if value is not None else value

    @field_validator("description", "location")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("status")
    @classmethod
    def status_valid(cls, value: str | None) -> str | None:
        if value is not None and value not in EVENT_STATUSES:
            raise ValueError(
                f"Estado inválido: {value}. Valores permitidos: {sorted(EVENT_STATUSES)}"
            )
        return value

    @field_validator("start_date", "end_date")
    @classmethod
    def date_format(cls, value: str | None) -> str | None:
        return _validate_date(value)

    @field_validator("starts_at_utc", "ends_at_utc")
    @classmethod
    def utc_format(cls, value: str | None) -> str | None:
        return _validate_utc(value)

    @field_validator("local_start", "local_end")
    @classmethod
    def local_format(cls, value: str | None) -> str | None:
        return _validate_local(value)


class EventOut(BaseModel):
    """Respuesta de evento (contrato §3/§4): ítem `calendar_event` de
    `/range` más `created_at`/`updated_at`. Solo se serializa el grupo
    temporal aplicable al tipo de evento (§2: all-day sin campos UTC)."""

    id: str
    item_type: Literal["calendar_event"] = "calendar_event"
    event_source: str
    calendar_id: str
    title: str
    description: str | None = None
    location: str | None = None
    all_day: bool
    status: str
    is_recurring: bool = False
    is_cancelled: bool = False
    links: list[EventLinkOut] = Field(default_factory=list)
    href: str = "#/calendar"
    created_at: str
    updated_at: str
    # Grupo timed (all_day=false)
    starts_at_utc: str | None = None
    ends_at_utc: str | None = None
    timezone: str | None = None
    local_start: str | None = None
    local_end: str | None = None
    dst_adjustment: str | None = None
    # Grupo all-day (all_day=true)
    start_date: str | None = None
    end_date: str | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        data = handler(self)
        if self.all_day:
            for field in _TIMED_FIELDS:
                data.pop(field, None)
        else:
            for field in _ALL_DAY_FIELDS:
                data.pop(field, None)
        return data


class RangeResponse(BaseModel):
    range: dict[str, str]
    warnings: list[dict] = Field(default_factory=list)
    items: list[dict]
