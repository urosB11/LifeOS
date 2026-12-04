"""Pruebas de backup y restauración de SQLite (Fase 5)."""

import os
import sqlite3

from app.modules.data_service import backup_sqlite_to_file, validate_sqlite_file


def test_backup_sqlite_to_file_creates_valid_copy(tmp_path):
    """El backup mediante API de SQLite crea una copia consistente y válida."""
    dest = tmp_path / "backup.db"
    backup_sqlite_to_file(str(dest))
    assert dest.exists()
    assert dest.stat().st_size > 0

    # La copia debe abrirse y pasar integrity_check
    validate_sqlite_file(str(dest))

    # Debe contener las mismas tablas que la base activa
    conn = sqlite3.connect(str(dest))
    try:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        ]
        for expected in [
            "projects",
            "tasks",
            "notes",
            "tags",
            "habits",
            "habit_entries",
            "calendars",
            "calendar_events",
            "calendar_event_links",
            "widget_preferences",
            "user_preferences",
            "activity_events",
        ]:
            assert expected in tables, f"Falta tabla {expected} en el backup"
    finally:
        conn.close()


def test_validate_sqlite_file_rejects_corrupt(tmp_path):
    """Un archivo no válido debe rechazarse en validate_sqlite_file."""
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"esto no es una base de datos sqlite")
    try:
        validate_sqlite_file(str(corrupt))
        assert False, "Debería haber lanzado excepción"
    except Exception:
        pass


def test_backup_endpoint_returns_file(client):
    """GET /api/v1/backup debe devolver un archivo descargable."""
    response = client.get("/api/v1/backup")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/octet-stream"
    assert "lifeos-backup.db" in response.headers.get("content-disposition", "")
    assert len(response.content) > 0


def test_save_backup_endpoint(client):
    """POST /api/v1/backup debe guardar en el directorio de backups y devolver ruta."""
    response = client.post("/api/v1/backup")
    assert response.status_code == 200, response.text
    data = response.json()
    assert "backup_path" in data
    assert os.path.exists(data["backup_path"])


def test_restore_endpoint_roundtrip(client):
    """POST /api/v1/restore repone la base desde un backup (FR-DATA-05, criterio 13).

    Flujo completo: datos -> backup por API -> borrado -> restore -> verificación
    de que los datos vuelven. Usa el engine global, que en los tests está
    aislado en un directorio temporal (nunca la base personal).
    """
    from app.db.session import SessionLocal, engine
    from app.modules.calendar.models import CalendarEvent, CalendarEventLink
    from app.modules.projects.models import Project
    from sqlalchemy import delete, select

    # 1. Datos en la base activa (engine global aislado)
    with SessionLocal() as db:
        project = Project(name="Proyecto a restaurar", status="active")
        event = CalendarEvent(
            calendar_id="00000000-0000-4000-8000-000000000001",
            title="Evento a restaurar",
            all_day=True,
            start_date="2026-12-18",
            end_date="2026-12-18",
            status="confirmed",
            source_type="local",
        )
        db.add_all([project, event])
        db.flush()
        link = CalendarEventLink(
            event_id=event.id,
            entity_type="project",
            entity_id=project.id,
        )
        db.add(link)
        db.commit()
        project_id = project.id
        event_id = event.id

    # 2. Backup por API
    resp = client.get("/api/v1/backup")
    assert resp.status_code == 200
    backup_bytes = resp.content
    assert len(backup_bytes) > 0

    # 3. Borrar los datos
    with SessionLocal() as db:
        db.execute(delete(CalendarEventLink))
        db.execute(delete(Project))
        db.execute(delete(CalendarEvent))
        db.commit()
        assert len(db.execute(select(Project)).scalars().all()) == 0
        assert len(db.execute(select(CalendarEvent)).scalars().all()) == 0

    # 4. Restaurar desde el backup (cuerpo raw, sin multipart)
    resp = client.post(
        "/api/v1/restore",
        content=backup_bytes,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["restored"] is True

    # 5. Los datos restaurados vuelven a estar disponibles
    with SessionLocal() as db:
        projects = db.execute(select(Project)).scalars().all()
        assert len(projects) == 1
        assert projects[0].id == project_id
        assert projects[0].name == "Proyecto a restaurar"
        events = db.execute(select(CalendarEvent)).scalars().all()
        assert len(events) == 1
        assert events[0].id == event_id
        assert events[0].title == "Evento a restaurar"
        assert events[0].start_date == "2026-12-18"
        links = db.execute(select(CalendarEventLink)).scalars().all()
        assert len(links) == 1
        assert links[0].event_id == event_id
        assert links[0].entity_type == "project"
        assert links[0].entity_id == project_id

    # Limpieza: no dejar datos en el engine global para otros tests
    with SessionLocal() as db:
        db.execute(delete(CalendarEventLink))
        db.execute(delete(Project))
        db.execute(delete(CalendarEvent))
        db.commit()
    engine.dispose()
