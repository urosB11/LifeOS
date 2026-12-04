"""Pruebas del Calendar Engine (CAL-002 Stage 2).

Cubre DESIGN_TASK.md §16 para Stage 2: CRUD con validaciones §14, PATCH
sobre estado final (A2), proyección `/range` (§8) con límites de ventana
(§7.3), purga transaccional de vínculos (§11, A1/P5), atomicidad del evento
de actividad, reglas DST (§7.5) y la superficie de endpoints de Stage 2.
Nunca toca la base personal (fixture con LIFEOS_DATA_DIR temporal).
"""

import pytest

LOCAL_CALENDAR_ID = "00000000-0000-4000-8000-000000000001"


# --- helpers ---------------------------------------------------------------


def _timed(title="Bloque de enfoque", **extra):
    payload = {
        "title": title,
        "all_day": False,
        "starts_at_utc": "2026-12-15T14:00:00Z",
        "ends_at_utc": "2026-12-15T16:00:00Z",
    }
    payload.update(extra)
    return payload


def _all_day(title="Día de campeonato", **extra):
    payload = {
        "title": title,
        "all_day": True,
        "start_date": "2026-12-18",
        "end_date": "2026-12-20",
    }
    payload.update(extra)
    return payload


def _create_task(client, title="Tarea vinculada", **extra):
    payload = {"title": title, "status": "pending"}
    payload.update(extra)
    response = client.post("/api/v1/tasks", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _create_project(client, name="Proyecto X"):
    response = client.post("/api/v1/projects", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _create_habit(client, name="Ejercicio", **extra):
    payload = {
        "name": name,
        "start_date": "2026-01-01",
        "frequency_type": "daily",
    }
    payload.update(extra)
    response = client.post("/api/v1/habits", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _link_event_to(client, entity_type, entity_id, **event_extra):
    payload = _timed(
        links=[{"entity_type": entity_type, "entity_id": entity_id}],
        **event_extra,
    )
    response = client.post("/api/v1/calendar/events", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _count_links(db, entity_type, entity_id):
    from app.modules.calendar.models import CalendarEventLink
    from sqlalchemy import select

    rows = db.execute(
        select(CalendarEventLink).where(
            CalendarEventLink.entity_type == entity_type,
            CalendarEventLink.entity_id == entity_id,
        )
    ).scalars()
    return len(list(rows))


def _event_activity(db, event_id):
    from app.db.activity import ActivityEvent
    from sqlalchemy import select

    return list(
        db.execute(
            select(ActivityEvent).where(
                ActivityEvent.entity_type == "calendar_event",
                ActivityEvent.entity_id == event_id,
            )
        ).scalars()
    )


def _insert_calendar(db, calendar_id, *, read_only=False):
    from app.modules.calendar.models import Calendar

    db.add(
        Calendar(
            id=calendar_id,
            name="Secundario",
            color="#2E5E8C",
            kind="local",
            is_visible=True,
            is_read_only=read_only,
        )
    )
    db.flush()
    return calendar_id


def _insert_event_in(db, calendar_id, **overrides):
    from app.modules.calendar.models import CalendarEvent

    data = {
        "calendar_id": calendar_id,
        "title": "Evento directo",
        "all_day": True,
        "start_date": "2026-12-10",
        "end_date": "2026-12-10",
        "status": "confirmed",
        "source_type": "local",
    }
    data.update(overrides)
    event = CalendarEvent(**data)
    db.add(event)
    db.flush()
    return event


# --- calendarios -----------------------------------------------------------


def test_list_calendars_seeded_local(client):
    """GET /calendar/calendars devuelve el calendario sembrado por 0007."""
    response = client.get("/api/v1/calendar/calendars")
    assert response.status_code == 200, response.text
    calendars = response.json()
    assert len(calendars) == 1
    local = calendars[0]
    assert local["id"] == LOCAL_CALENDAR_ID
    assert local["name"] == "Local"
    assert local["color"] == "#3A9B8C"
    assert local["kind"] == "local"
    assert local["is_visible"] is True
    assert local["is_read_only"] is False


# --- POST /calendar/events -------------------------------------------------


def test_create_timed_normalizes_to_canonical_utc(client):
    """Entrada ISO con offset se normaliza al formato canónico Z (§7.2)."""
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(starts_at_utc="2026-12-15T14:00:00+00:00"),
    )
    assert response.status_code == 201, response.text
    event = response.json()
    assert event["starts_at_utc"] == "2026-12-15T14:00:00Z"
    assert event["ends_at_utc"] == "2026-12-15T16:00:00Z"
    assert event["timezone"] == "America/Argentina/Cordoba"
    assert event["local_start"] == "2026-12-15T11:00:00-03:00"
    # Grupo exclusivo: all-day no puede aparecer en un evento con horario
    assert "start_date" not in event
    assert "end_date" not in event
    assert event["item_type"] == "calendar_event"
    assert event["event_source"] == "local"
    assert event["calendar_id"] == LOCAL_CALENDAR_ID
    assert event["is_recurring"] is False
    assert event["is_cancelled"] is False
    assert event["links"] == []
    assert event["href"] == "#/calendar"


def test_create_all_day_excludes_utc_group(client):
    """Un evento de día completo no expone campos UTC (§7.1, contrato §2)."""
    response = client.post("/api/v1/calendar/events", json=_all_day())
    assert response.status_code == 201, response.text
    event = response.json()
    assert event["all_day"] is True
    assert event["start_date"] == "2026-12-18"
    assert event["end_date"] == "2026-12-20"
    for field in (
        "starts_at_utc",
        "ends_at_utc",
        "timezone",
        "local_start",
        "local_end",
        "dst_adjustment",
    ):
        assert field not in event, field


def test_create_local_game_normalizes_to_utc(client):
    """Juego local completo (P2-9) → se normaliza a UTC y persiste timezone."""
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc=None,
            ends_at_utc=None,
            local_start="2026-12-15T11:00:00-03:00",
            local_end="2026-12-15T13:00:00-03:00",
            timezone="America/Argentina/Cordoba",
        ),
    )
    assert response.status_code == 201, response.text
    event = response.json()
    assert event["starts_at_utc"] == "2026-12-15T14:00:00Z"
    assert event["ends_at_utc"] == "2026-12-15T16:00:00Z"
    assert event["timezone"] == "America/Argentina/Cordoba"
    # Los campos locales no se persisten: se recalculan en la respuesta
    assert event["local_start"] == "2026-12-15T11:00:00-03:00"


def test_create_missing_temporal_fields_422(client):
    response = client.post(
        "/api/v1/calendar/events", json={"title": "Sin fechas", "all_day": False}
    )
    assert response.status_code == 422, response.text


def test_create_all_day_missing_dates_422(client):
    response = client.post(
        "/api/v1/calendar/events", json={"title": "Sin fechas", "all_day": True}
    )
    assert response.status_code == 422, response.text


def test_create_empty_title_422(client):
    response = client.post(
        "/api/v1/calendar/events", json=_timed(title="   ")
    )
    assert response.status_code == 422, response.text


def test_create_incomplete_local_missing_extreme_400(client):
    """Contrato §3: extremo local faltante → 400 (no 422)."""
    response = client.post(
        "/api/v1/calendar/events",
        json={
            "title": "Local incompleto",
            "all_day": False,
            "local_start": "2026-12-15T11:00:00-03:00",
        },
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"].startswith("Campos locales incompletos")


def test_create_incomplete_local_missing_timezone_400(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc=None,
            ends_at_utc=None,
            local_start="2026-12-15T11:00:00-03:00",
            local_end="2026-12-15T13:00:00-03:00",
        ),
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"].startswith("Campos locales incompletos")


def test_create_mixed_games_400(client):
    """Juego UTC junto con campos locales → 400 (§7.5, juegos excluyentes)."""
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(local_start="2026-12-15T11:00:00-03:00"),
    )
    assert response.status_code == 400, response.text
    assert (
        response.json()["detail"]
        == "Campos de fecha incompatibles con el tipo de evento"
    )


def test_create_end_before_start_400(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc="2026-12-15T16:00:00Z",
            ends_at_utc="2026-12-15T14:00:00Z",
        ),
    )
    assert response.status_code == 400, response.text
    assert (
        response.json()["detail"]
        == "La fecha de fin debe ser posterior a la de inicio"
    )


def test_create_equal_start_end_400(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc="2026-12-15T14:00:00Z",
            ends_at_utc="2026-12-15T14:00:00Z",
        ),
    )
    assert response.status_code == 400, response.text


def test_create_all_day_reversed_dates_400(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_all_day(start_date="2026-12-20", end_date="2026-12-18"),
    )
    assert response.status_code == 400, response.text
    assert (
        response.json()["detail"]
        == "La fecha de fin debe ser posterior o igual a la de inicio"
    )


def test_create_unknown_calendar_404(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(calendar_id="00000000-0000-4000-8000-00000000ffff"),
    )
    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Calendario no encontrado"


def test_create_invalid_timezone_400(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(timezone="No/Existe"),
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "Zona horaria inválida"


def test_create_offset_contradicts_zone_400(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc=None,
            ends_at_utc=None,
            local_start="2026-12-15T11:00:00+02:00",
            local_end="2026-12-15T13:00:00+02:00",
            timezone="America/Argentina/Cordoba",
        ),
    )
    assert response.status_code == 400, response.text
    assert "offset" in response.json()["detail"]


def test_create_link_unsupported_type_400(client):
    task = _create_task(client)
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            links=[{"entity_type": "note", "entity_id": task["id"]}]
        ),
    )
    assert response.status_code == 400, response.text
    assert (
        response.json()["detail"] == "Tipo de entidad vinculada no soportado"
    )


def test_create_link_missing_entity_400(client):
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            links=[
                {"entity_type": "task", "entity_id": "00000000-0000-4000-8000-00000000ffff"}
            ]
        ),
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "La entidad vinculada no existe"


def test_create_read_only_calendar_409(client, db):
    _insert_calendar(db, "00000000-0000-4000-8000-000000000009", read_only=True)
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(calendar_id="00000000-0000-4000-8000-000000000009"),
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "El calendario es de solo lectura"


# --- GET de eventos --------------------------------------------------------


def test_get_event_200_and_404(client):
    created = client.post("/api/v1/calendar/events", json=_timed()).json()
    response = client.get(f"/api/v1/calendar/events/{created['id']}")
    assert response.status_code == 200, response.text
    assert response.json()["id"] == created["id"]

    missing = client.get("/api/v1/calendar/events/00000000-0000-4000-8000-00000000ffff")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Evento no encontrado"


def test_get_event_resolves_links(client):
    task = _create_task(client, title="Entregar informe")
    event = _link_event_to(client, "task", task["id"])
    response = client.get(f"/api/v1/calendar/events/{event['id']}")
    assert response.status_code == 200, response.text
    links = response.json()["links"]
    assert links == [
        {"entity_type": "task", "entity_id": task["id"], "title": "Entregar informe"}
    ]


def test_list_events_filters_local_date(client):
    client.post("/api/v1/calendar/events", json=_timed(title="Con hora"))
    client.post(
        "/api/v1/calendar/events",
        json=_all_day(title="Todo el día", start_date="2026-12-18", end_date="2026-12-18"),
    )

    all_events = client.get("/api/v1/calendar/events")
    assert all_events.status_code == 200
    assert len(all_events.json()) == 2

    only_dec15 = client.get(
        "/api/v1/calendar/events?from=2026-12-15&to=2026-12-15"
    )
    assert only_dec15.status_code == 200, only_dec15.text
    items = only_dec15.json()
    assert len(items) == 1
    assert items[0]["title"] == "Con hora"

    only_dec18 = client.get(
        "/api/v1/calendar/events?from=2026-12-18&to=2026-12-18"
    )
    assert len(only_dec18.json()) == 1
    assert only_dec18.json()[0]["title"] == "Todo el día"


def test_list_events_invalid_date_400(client):
    response = client.get("/api/v1/calendar/events?from=20261215")
    assert response.status_code == 400, response.text


# --- PATCH (estado final, A2 / §14) ----------------------------------------


def test_patch_title_only_on_all_day_state_final(client):
    """A2: un PATCH de solo título en un evento all-day no exige campos UTC."""
    event = client.post("/api/v1/calendar/events", json=_all_day()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}", json={"title": "Nuevo título"}
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["title"] == "Nuevo título"
    assert updated["all_day"] is True
    assert updated["start_date"] == "2026-12-18"
    assert "starts_at_utc" not in updated


def test_patch_all_day_to_timed_complete_game(client):
    """Cambio de tipo con juego completo; el servidor fija timezone (P1-2)."""
    event = client.post("/api/v1/calendar/events", json=_all_day()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={
            "all_day": False,
            "starts_at_utc": "2026-12-18T14:00:00Z",
            "ends_at_utc": "2026-12-18T16:00:00Z",
        },
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["all_day"] is False
    assert updated["starts_at_utc"] == "2026-12-18T14:00:00Z"
    # El par opuesto se anula y la zona la fija el backend
    assert "start_date" not in updated
    assert "end_date" not in updated
    assert updated["timezone"] == "America/Argentina/Cordoba"


def test_patch_all_day_to_timed_missing_game_400(client):
    event = client.post("/api/v1/calendar/events", json=_all_day()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}", json={"all_day": False}
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"].startswith("Faltan campos de inicio y fin")


def test_patch_timed_to_all_day_discards_timezone(client):
    """P1-2: al pasar a all_day el servidor descarta `timezone`."""
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={
            "all_day": True,
            "start_date": "2026-12-18",
            "end_date": "2026-12-20",
            "timezone": "Europe/Madrid",
        },
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["all_day"] is True
    assert updated["start_date"] == "2026-12-18"
    assert "starts_at_utc" not in updated
    assert "timezone" not in updated


def test_patch_timed_to_all_day_missing_dates_400(client):
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}", json={"all_day": True}
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"].startswith("Faltan campos de inicio y fin")


def test_patch_both_pairs_400(client):
    """Enviar ambos juegos de fechas → 400 (§14.3)."""
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={
            "start_date": "2026-12-18",
            "starts_at_utc": "2026-12-18T14:00:00Z",
        },
    )
    assert response.status_code == 400, response.text
    assert (
        response.json()["detail"]
        == "Campos de fecha incompatibles con el tipo de evento"
    )


def test_patch_empty_returns_200_without_activity(client, db):
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    before = len(_event_activity(db, event["id"]))

    response = client.patch(f"/api/v1/calendar/events/{event['id']}", json={})
    assert response.status_code == 200, response.text
    assert response.json()["id"] == event["id"]
    assert len(_event_activity(db, event["id"])) == before


def test_patch_links_replaced_as_set(client, db):
    """`links` se reemplaza como conjunto; `[]` lo vacía (A2, §14.1)."""
    task_a = _create_task(client, title="Tarea A")
    task_b = _create_task(client, title="Tarea B")
    event = _link_event_to(client, "task", task_a["id"])
    assert _count_links(db, "task", task_a["id"]) == 1

    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={"links": [{"entity_type": "task", "entity_id": task_b["id"]}]},
    )
    assert response.status_code == 200, response.text
    links = response.json()["links"]
    assert [link["entity_id"] for link in links] == [task_b["id"]]
    assert _count_links(db, "task", task_a["id"]) == 0
    assert _count_links(db, "task", task_b["id"]) == 1

    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}", json={"links": []}
    )
    assert response.status_code == 200, response.text
    assert response.json()["links"] == []
    assert _count_links(db, "task", task_b["id"]) == 0


def test_patch_invalid_status_422(client):
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}", json={"status": "volando"}
    )
    assert response.status_code == 422, response.text


def test_patch_unknown_event_404(client):
    response = client.patch(
        "/api/v1/calendar/events/00000000-0000-4000-8000-00000000ffff",
        json={"title": "X"},
    )
    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Evento no encontrado"


def test_patch_calendar_id_change_400(client, db):
    other = _insert_calendar(db, "00000000-0000-4000-8000-000000000008")
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}", json={"calendar_id": other}
    )
    assert response.status_code == 400, response.text
    assert (
        response.json()["detail"]
        == "No se puede cambiar el calendario de un evento"
    )


def test_patch_read_only_event_409(client, db):
    cal_id = _insert_calendar(db, "00000000-0000-4000-8000-000000000007", read_only=True)
    event = _insert_event_in(db, cal_id)
    response = client.patch(
        f"/api/v1/calendar/events/{event.id}", json={"title": "Cambio"}
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "El calendario es de solo lectura"


# --- DELETE ----------------------------------------------------------------


def test_delete_event_204_then_404(client, db):
    event = client.post("/api/v1/calendar/events", json=_timed()).json()

    response = client.delete(f"/api/v1/calendar/events/{event['id']}")
    assert response.status_code == 204, response.text

    again = client.delete(f"/api/v1/calendar/events/{event['id']}")
    assert again.status_code == 404

    types = [a.event_type for a in _event_activity(db, event["id"])]
    assert "calendar_event.created" in types
    assert "calendar_event.deleted" in types


def test_delete_event_cascades_links(client, db):
    task = _create_task(client)
    event = _link_event_to(client, "task", task["id"])
    assert _count_links(db, "task", task["id"]) == 1

    response = client.delete(f"/api/v1/calendar/events/{event['id']}")
    assert response.status_code == 204, response.text
    # FK ON DELETE CASCADE en la misma transacción (§11.4)
    assert _count_links(db, "task", task["id"]) == 0


def test_delete_read_only_event_409(client, db):
    cal_id = _insert_calendar(db, "00000000-0000-4000-8000-000000000006", read_only=True)
    event = _insert_event_in(db, cal_id)
    response = client.delete(f"/api/v1/calendar/events/{event.id}")
    assert response.status_code == 409, response.text


# --- GET /calendar/range ---------------------------------------------------


def test_range_three_item_types_ordered(client):
    """§8.6: fecha local → all-day primero → hora → tipo → título."""
    client.post(
        "/api/v1/calendar/events",
        json=_timed(
            title="Reunión",
            starts_at_utc="2026-12-15T14:00:00Z",
            ends_at_utc="2026-12-15T15:00:00Z",
        ),
    )
    client.post(
        "/api/v1/calendar/events",
        json=_all_day(title="Confirma entrega", start_date="2026-12-18", end_date="2026-12-18"),
    )
    _create_task(client, title="Entregar informe", due_date="2026-12-18")
    _create_habit(client, frequency_type="weekly_days", frequency_days=[0])

    response = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["range"] == {"from": "2026-12-01", "to": "2026-12-31"}
    assert body["warnings"] == []

    # Lunes 7/14/21/28 de diciembre de 2026 (hábito semanal), evento con
    # hora el 15, all-day + tarea el 18.
    assert [i["item_type"] for i in body["items"]] == [
        "habit_scheduled",
        "habit_scheduled",
        "calendar_event",
        "calendar_event",
        "task_due",
        "habit_scheduled",
        "habit_scheduled",
    ]
    items = body["items"]
    # All-day antes que la tarea del mismo día (§8.6)
    assert items[3]["all_day"] is True
    assert items[3]["start_date"] == "2026-12-18"
    assert "starts_at_utc" not in items[3]
    assert items[4]["due_date"] == "2026-12-18"
    assert items[4]["href"] == "#/tasks"
    # Procedencia: eventos propios `local`, derivados `null` (C6/A4)
    assert items[2]["event_source"] == "local"
    assert items[4]["event_source"] is None
    assert items[0]["event_source"] is None
    # Ítem de hábito con id compuesto y scheduled explícito
    assert items[0]["id"].endswith(":2026-12-07")
    assert items[0]["habit_id"]
    assert items[0]["scheduled"] is True
    assert items[0]["entry_status"] is None
    assert items[0]["href"] == "#/habits"
    # Evento con hora convertido a la zona del usuario
    assert items[2]["local_start"] == "2026-12-15T11:00:00-03:00"
    assert items[2]["dst_adjustment"] is None


def test_range_window_over_366_days_400(client):
    response = client.get(
        "/api/v1/calendar/range?from=2026-01-01&to=2027-01-02"
    )
    assert response.status_code == 400, response.text
    assert "366" in response.json()["detail"]


def test_range_window_exactly_366_days_ok(client):
    response = client.get(
        "/api/v1/calendar/range?from=2026-01-01&to=2027-01-01"
    )
    assert response.status_code == 200, response.text


def test_range_from_after_to_400(client):
    response = client.get(
        "/api/v1/calendar/range?from=2026-12-31&to=2026-12-01"
    )
    assert response.status_code == 400, response.text


def test_range_invalid_date_format_400(client):
    # Formato compacto: fromisoformat lo aceptaría, el contrato no.
    response = client.get("/api/v1/calendar/range?from=20261201&to=20261231")
    assert response.status_code == 400, response.text

    response = client.get("/api/v1/calendar/range?from=2026-13-01&to=2026-12-31")
    assert response.status_code == 400, response.text


def test_range_invalid_item_type_400(client):
    response = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31&item_types=bogus"
    )
    assert response.status_code == 400, response.text


def test_range_item_types_filter(client):
    client.post(
        "/api/v1/calendar/events",
        json=_timed(title="Con hora", starts_at_utc="2026-12-15T14:00:00Z"),
    )
    _create_task(client, due_date="2026-12-20")

    response = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31&item_types=task_due"
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items
    assert all(i["item_type"] == "task_due" for i in items)


def test_range_calendar_ids_filter(client, db):
    other = _insert_calendar(db, "00000000-0000-4000-8000-000000000005")
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(title="Otro calendario", calendar_id=other),
    )
    assert response.status_code == 201, response.text
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            title="Local",
            starts_at_utc="2026-12-16T14:00:00Z",
            ends_at_utc="2026-12-16T16:00:00Z",
        ),
    )
    assert response.status_code == 201, response.text

    only_local = client.get(
        f"/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
        f"&calendar_ids={LOCAL_CALENDAR_ID}"
    )
    assert only_local.status_code == 200, only_local.text
    titles = [i["title"] for i in only_local.json()["items"]]
    assert titles == ["Local"]

    only_other = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
        "&calendar_ids=00000000-0000-4000-8000-000000000005"
    )
    titles = [i["title"] for i in only_other.json()["items"]]
    assert titles == ["Otro calendario"]


def test_range_overlap_edges(client):
    """§7.4: solapamiento estricto en UTC e inclusivo en fechas all-day."""
    # Termina exactamente a la medianoche local del `from` → excluido.
    client.post(
        "/api/v1/calendar/events",
        json=_timed(
            title="A-termina-medianoche",
            starts_at_utc="2026-11-30T20:00:00Z",
            ends_at_utc="2026-12-01T03:00:00Z",
        ),
    )
    # Termina un segundo después → incluido.
    client.post(
        "/api/v1/calendar/events",
        json=_timed(
            title="B-pasa-medianoche",
            starts_at_utc="2026-11-30T20:00:00Z",
            ends_at_utc="2026-12-01T03:00:01Z",
        ),
    )
    # All-day en el borde `to` (fin inclusive) → incluido.
    client.post(
        "/api/v1/calendar/events",
        json=_all_day(
            title="C-ultimo-dia",
            start_date="2026-12-31",
            end_date="2026-12-31",
        ),
    )
    # All-day fuera de la ventana → excluido.
    client.post(
        "/api/v1/calendar/events",
        json=_all_day(
            title="D-enero",
            start_date="2027-01-01",
            end_date="2027-01-02",
        ),
    )
    # Timed local 31-dic 23:00 (01-ene 02:00Z) → dentro de la ventana.
    client.post(
        "/api/v1/calendar/events",
        json=_timed(
            title="E-anoche",
            starts_at_utc="2027-01-01T02:00:00Z",
            ends_at_utc="2027-01-01T03:00:00Z",
        ),
    )
    # Empieza exactamente a la medianoche local posterior a `to` → excluido.
    client.post(
        "/api/v1/calendar/events",
        json=_timed(
            title="F-enero-00",
            starts_at_utc="2027-01-01T03:00:00Z",
            ends_at_utc="2027-01-01T04:00:00Z",
        ),
    )

    response = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
        "&item_types=calendar_event"
    )
    assert response.status_code == 200, response.text
    titles = [i["title"] for i in response.json()["items"]]
    assert titles == ["B-pasa-medianoche", "C-ultimo-dia", "E-anoche"]


def test_range_links_resolved_with_title(client):
    task = _create_task(client, title="Entregar informe")
    _link_event_to(client, "task", task["id"])

    response = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
        "&item_types=calendar_event"
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["links"] == [
        {"entity_type": "task", "entity_id": task["id"], "title": "Entregar informe"}
    ]


def test_range_omits_orphan_links_as_read_safety_net(client, db):
    """§8.5/§11.5: un vínculo residual a una entidad inexistente se omite.

    La purga transaccional es la garantía principal; esta prueba cubre la
    red de seguridad secundaria para datos escritos fuera de los servicios.
    """
    from app.modules.calendar.models import CalendarEventLink

    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    db.add(
        CalendarEventLink(
            event_id=event["id"],
            entity_type="task",
            entity_id="00000000-0000-4000-8000-00000000ffff",
        )
    )
    db.flush()

    response = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
        "&item_types=calendar_event"
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["links"] == []


def test_range_excludes_paused_habit_includes_completed_task(client):
    _create_habit(
        client,
        name="Meditar",
        frequency_type="weekly_days",
        frequency_days=[0],
    )
    paused = _create_habit(
        client,
        name="Pausado",
        frequency_type="weekly_days",
        frequency_days=[0],
    )
    client.post(f"/api/v1/habits/{paused['id']}/pause")
    _create_task(
        client, title="Completada", due_date="2026-12-20", status="completed"
    )

    response = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
        "&item_types=habit_scheduled,task_due"
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    habit_names = {i["habit_name"] for i in items if i["item_type"] == "habit_scheduled"}
    assert habit_names == {"Meditar"}
    tasks = [i for i in items if i["item_type"] == "task_due"]
    assert len(tasks) == 1
    assert tasks[0]["status"] == "completed"


# --- Purga transaccional de vínculos (§11, A1/P5) --------------------------


def test_delete_task_purges_links(client, db):
    task = _create_task(client)
    _link_event_to(client, "task", task["id"])
    assert _count_links(db, "task", task["id"]) == 1

    response = client.delete(f"/api/v1/tasks/{task['id']}")
    assert response.status_code == 204, response.text
    assert _count_links(db, "task", task["id"]) == 0

    # El evento sobrevive y su vínculo huérfano se omite en lectura (§11.5)
    events = client.get(
        "/api/v1/calendar/range?from=2026-12-01&to=2026-12-31"
        "&item_types=calendar_event"
    ).json()["items"]
    assert len(events) == 1
    assert events[0]["links"] == []


def test_delete_project_purges_links(client, db):
    project = _create_project(client)
    _link_event_to(client, "project", project["id"])
    assert _count_links(db, "project", project["id"]) == 1

    response = client.delete(f"/api/v1/projects/{project['id']}")
    assert response.status_code == 204, response.text
    assert _count_links(db, "project", project["id"]) == 0


def test_delete_habit_purges_links(client, db):
    habit = _create_habit(client)
    _link_event_to(client, "habit", habit["id"])
    assert _count_links(db, "habit", habit["id"]) == 1

    response = client.delete(f"/api/v1/habits/{habit['id']}")
    assert response.status_code == 204, response.text
    assert _count_links(db, "habit", habit["id"]) == 0


def test_restricted_project_delete_keeps_links(client, db):
    """Si el borrado está restringido, los vínculos permanecen intactos."""
    project = _create_project(client)
    _create_task(client, project_id=project["id"])
    _link_event_to(client, "project", project["id"])

    response = client.delete(f"/api/v1/projects/{project['id']}")
    assert response.status_code == 409, response.text
    assert _count_links(db, "project", project["id"]) == 1


def test_restricted_habit_delete_keeps_links(client, db):
    habit = _create_habit(client)
    client.post(
        f"/api/v1/habits/{habit['id']}/entries",
        json={"entry_date": "2026-12-01"},
    )
    _link_event_to(client, "habit", habit["id"])

    response = client.delete(f"/api/v1/habits/{habit['id']}")
    assert response.status_code == 409, response.text
    assert _count_links(db, "habit", habit["id"]) == 1


def test_links_module_without_owner_imports():
    """§16: `links.py` no importa módulos dueños (dependencia unidireccional)."""
    from pathlib import Path

    import app.modules.calendar.links as links_module

    source = Path(links_module.__file__).read_text(encoding="utf-8")
    for owner in (
        "app.modules.tasks",
        "app.modules.projects",
        "app.modules.habits",
        "app.modules.calendar.projection",
    ):
        assert owner not in source, owner


def test_purge_rollback_keeps_links(client, db, monkeypatch):
    """§16: si el borrado falla después de purgar, los vínculos permanecen.

    La purga, el borrado de la entidad y el evento de actividad comparten la
    misma transacción: un fallo posterior la revierte completa.
    """
    import app.modules.tasks.service as task_service
    from app.modules.projects.repository import ProjectRepository
    from app.modules.tasks.repository import TaskRepository
    from app.modules.tasks.service import TaskService

    task = _create_task(client)
    _link_event_to(client, "task", task["id"])
    assert _count_links(db, "task", task["id"]) == 1

    def _boom(*args, **kwargs):
        raise RuntimeError("fallo posterior simulado")

    monkeypatch.setattr(task_service, "record_event", _boom)

    service = TaskService(
        task_repo=TaskRepository(db),
        project_repo=ProjectRepository(db),
        db=db,
    )
    nested = db.begin_nested()  # savepoint: aísla el rollback del fixture
    with pytest.raises(RuntimeError):
        service.delete(task["id"])
    nested.rollback()

    assert _count_links(db, "task", task["id"]) == 1
    from app.modules.tasks.models import Task
    from sqlalchemy import select

    remaining = list(
        db.execute(select(Task).where(Task.id == task["id"])).scalars()
    )
    assert len(remaining) == 1


# --- Atomicidad (§14, §16) -------------------------------------------------


def test_activity_failure_rolls_back_domain(db, monkeypatch):
    """Un fallo posterior revierte dominio y actividad juntos (§14)."""
    import app.modules.calendar.service as calendar_service
    from app.db.activity import ActivityEvent
    from app.modules.calendar.models import CalendarEvent
    from app.modules.calendar.repository import CalendarRepository
    from app.modules.calendar.schemas import EventCreate
    from app.modules.calendar.service import CalendarService
    from sqlalchemy import select

    def _boom(*args, **kwargs):
        raise RuntimeError("fallo posterior simulado")

    monkeypatch.setattr(calendar_service, "record_event", _boom)

    service = CalendarService(repo=CalendarRepository(db), db=db)
    nested = db.begin_nested()  # savepoint: aisla el rollback del fixture
    with pytest.raises(RuntimeError):
        service.create(EventCreate(**_timed()))
    nested.rollback()

    events = list(db.execute(select(CalendarEvent)).scalars())
    activities = list(
        db.execute(
            select(ActivityEvent).where(
                ActivityEvent.entity_type == "calendar_event"
            )
        ).scalars()
    )
    assert events == []
    assert activities == []


# --- DST (§7.5 / §7) ------------------------------------------------------


def test_local_gap_forward_madrid(client):
    """Hora inexistente (Europe/Madrid, salto 02:00→03:00) → primer instante
    válido posterior conservando minutos: 02:30 → 03:30 (gap_forward)."""
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc=None,
            ends_at_utc=None,
            local_start="2026-03-29T02:30:00+01:00",
            local_end="2026-03-29T04:30:00+02:00",
            timezone="Europe/Madrid",
        ),
    )
    assert response.status_code == 201, response.text
    event = response.json()
    # 02:30 con offset previo = 01:30Z = 03:30 CEST tras el salto
    assert event["starts_at_utc"] == "2026-03-29T01:30:00Z"
    assert event["ends_at_utc"] == "2026-03-29T02:30:00Z"
    assert event["timezone"] == "Europe/Madrid"


def test_local_ambiguous_uses_first_offset_madrid(client):
    """Hora ambigua (Europe/Madrid, regreso 03:00→02:00): fold=0, primer
    offset (CEST) de forma determinista (ambiguous_first)."""
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc=None,
            ends_at_utc=None,
            # Offset tardío a propósito: la política ignora el offset y usa
            # el primero (02:30+02:00 = 00:30Z).
            local_start="2026-10-25T02:30:00+01:00",
            local_end="2026-10-25T04:30:00+01:00",
            timezone="Europe/Madrid",
        ),
    )
    assert response.status_code == 201, response.text
    event = response.json()
    assert event["starts_at_utc"] == "2026-10-25T00:30:00Z"
    assert event["ends_at_utc"] == "2026-10-25T03:30:00Z"


def test_local_no_dst_control(client):
    """Control sin DST (America/Argentina/Cordoba): conversión directa."""
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc=None,
            ends_at_utc=None,
            local_start="2026-12-15T11:00:00-03:00",
            local_end="2026-12-15T13:00:00-03:00",
            timezone="America/Argentina/Cordoba",
        ),
    )
    assert response.status_code == 201, response.text
    event = response.json()
    assert event["starts_at_utc"] == "2026-12-15T14:00:00Z"
    assert event["ends_at_utc"] == "2026-12-15T16:00:00Z"


# --- Metadatos de actividad (P2-10) ---------------------------------------


def test_activity_metadata_has_no_content(client, db):
    """Los metadatos nunca incluyen description/location (§10 de contratos)."""
    created = client.post(
        "/api/v1/calendar/events",
        json=_timed(description="Contenido sensible", location="Sala secreta"),
    ).json()
    client.patch(
        f"/api/v1/calendar/events/{created['id']}",
        json={"title": "Título nuevo"},
    )

    events = _event_activity(db, created["id"])
    assert events
    for activity in events:
        metadata = activity.metadata_json or ""
        assert "Contenido sensible" not in metadata
        assert "Sala secreta" not in metadata

    created_event = next(
        e for e in events if e.event_type == "calendar_event.created"
    )
    assert '"all_day": false' in created_event.metadata_json
    assert '"has_links": false' in created_event.metadata_json

    updated_event = next(
        e for e in events if e.event_type == "calendar_event.updated"
    )
    assert '"title"' in updated_event.metadata_json


# --- Recurrencia (P2-1): Stage 2 la rechaza, no la pierde en silencio ------


def test_create_with_rrule_is_rejected(client):
    """Stage 2 no expande recurrencias: la regla explícita se rechaza (400)."""
    response = client.post(
        "/api/v1/calendar/events",
        json=_timed(rrule="FREQ=WEEKLY;INTERVAL=1;BYDAY=MO"),
    )
    assert response.status_code == 400, response.text
    assert "recurrencia no soportada" in response.json()["detail"].lower()


def test_patch_with_rrule_is_rejected(client):
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={"rrule": "FREQ=DAILY;COUNT=3"},
    )
    assert response.status_code == 400, response.text
    assert "recurrencia no soportada" in response.json()["detail"].lower()


def test_event_without_rrule_is_not_recurring(client):
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    assert event["is_recurring"] is False


# --- Zona horaria en PATCH (contrato §5) -----------------------------------


def test_patch_all_day_invalid_timezone_400(client):
    """En un evento all-day la zona enviada también se valida (§5)."""
    event = client.post("/api/v1/calendar/events", json=_all_day()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={"timezone": "No/Existe"},
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "Zona horaria inválida"


def test_patch_all_day_keeps_valid_timezone(client, db):
    """La zona válida se persiste; la respuesta all-day no la expone (§2)."""
    from app.modules.calendar.models import CalendarEvent
    from sqlalchemy import select

    event = client.post("/api/v1/calendar/events", json=_all_day()).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={"timezone": "America/Argentina/Cordoba"},
    )
    assert response.status_code == 200, response.text
    # Grupo temporal exclusivo: un evento all-day no expone `timezone`.
    assert "timezone" not in response.json()

    db.expire_all()
    stored = db.execute(
        select(CalendarEvent).where(CalendarEvent.id == event["id"])
    ).scalar_one()
    assert stored.timezone == "America/Argentina/Cordoba"


# --- `changed_fields` y PATCH sin efectos reales ---------------------------


def test_changed_fields_report_persisted_names(client, db):
    """Los campos cambiados son los persistidos, no las claves del request."""
    event = client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc=None,
            ends_at_utc=None,
            local_start="2026-12-15T11:00:00-03:00",
            local_end="2026-12-15T13:00:00-03:00",
            timezone="America/Argentina/Cordoba",
        ),
    ).json()
    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={
            "local_start": "2026-12-15T12:00:00-03:00",
            "local_end": "2026-12-15T14:00:00-03:00",
            "timezone": "America/Argentina/Cordoba",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["starts_at_utc"] == "2026-12-15T15:00:00Z"

    updated = next(
        e for e in _event_activity(db, event["id"])
        if e.event_type == "calendar_event.updated"
    )
    metadata = updated.metadata_json or ""
    assert '"starts_at_utc"' in metadata
    assert '"ends_at_utc"' in metadata
    assert "local_start" not in metadata


def test_patch_same_values_records_no_activity(client, db):
    """Un PATCH sin cambios reales no escribe ni registra actividad."""
    event = client.post("/api/v1/calendar/events", json=_timed()).json()
    before = len(_event_activity(db, event["id"]))

    response = client.patch(
        f"/api/v1/calendar/events/{event['id']}",
        json={"title": event["title"]},
    )
    assert response.status_code == 200, response.text
    assert len(_event_activity(db, event["id"])) == before


# --- Listado de eventos (§7.4 y visibilidad) -------------------------------


def test_list_events_uses_overlap_rule(client):
    """Un evento que empieza antes de la ventana pero la solapa aparece."""
    client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc="2026-12-10T14:00:00Z",
            ends_at_utc="2026-12-20T16:00:00Z",
        ),
    )
    response = client.get(
        "/api/v1/calendar/events?from=2026-12-15&to=2026-12-16"
    )
    assert response.status_code == 200, response.text
    assert len(response.json()) == 1


def test_list_events_excludes_non_overlapping(client):
    client.post(
        "/api/v1/calendar/events",
        json=_timed(
            starts_at_utc="2026-12-01T14:00:00Z",
            ends_at_utc="2026-12-02T16:00:00Z",
        ),
    )
    response = client.get(
        "/api/v1/calendar/events?from=2026-12-15&to=2026-12-16"
    )
    assert response.status_code == 200, response.text
    assert response.json() == []


def test_list_events_excludes_hidden_calendar(client, db):
    from app.modules.calendar.models import Calendar

    calendar_id = _insert_calendar(db, "00000000-0000-4000-8000-0000000000ff")
    _insert_event_in(db, calendar_id, title="Evento oculto")
    db.execute(
        Calendar.__table__.update()
        .where(Calendar.id == calendar_id)
        .values(is_visible=False)
    )
    db.flush()

    response = client.get("/api/v1/calendar/events")
    assert response.status_code == 200, response.text
    titles = [e["title"] for e in response.json()]
    assert "Evento oculto" not in titles


def test_list_events_invalid_range_400(client):
    response = client.get(
        "/api/v1/calendar/events?from=2026-12-20&to=2026-12-01"
    )
    assert response.status_code == 400, response.text


def test_cancelled_status_keeps_is_cancelled_false(client):
    """Stage 2: la cancelación se expresa con `status`, no con is_cancelled."""
    event = client.post(
        "/api/v1/calendar/events", json=_timed(status="cancelled")
    ).json()
    assert event["status"] == "cancelled"
    assert event["is_cancelled"] is False
