# CAL-002 — Handoff (Stage 2: núcleo funcional del Calendar Engine)

**Estado:** REVIEW — QA propia; pendiente de aceptación del PO.
**Rama:** `product/lifeos-evolution` (sin cambio de rama ni de worktree)
**Base:** `92441d0` — **sin commit ni push** (la entrega queda en el working tree, por instrucción expresa del PO).
**Alcance:** Stage 2 del Calendar Engine propio (diseño aprobado en `docs/factory/work/CAL-002/DESIGN_TASK.md` y `API_CONTRACTS.md`, ADR-004). **Stage 3+ sin implementar.**

---

## 1. Qué se entregó

- **Migración `0007_calendar_core`** (`backend/migrations/versions/0007_calendar_core.py`): tablas `calendars`, `calendar_events`, `calendar_event_links`, con `CHECK` de integridad temporal, FK (`calendars` → `calendar_events` → `calendar_event_links`) y siembra del calendario local `Local` (`00000000-0000-4000-8000-000000000001`). Aplicada **solo** en la base de Evolution (`%LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db`, `alembic current` → `0007_calendar_core (head)`, una sola cabeza). **La base de Mind no se leyó ni se modificó.** No se creó `0011_merge_calendar_mind`.
- **Módulo `backend/app/modules/calendar/`**: `models.py` (ORM con los mismos `CHECK` que la migración), `schemas.py` (validación Pydantic), `repository.py`, `service.py` (CRUD, normalización DST, PATCH sobre estado final, `changed_fields`), `projection.py` (`/range` unificado y filtrado de vínculos huérfanos) y `links.py` (seam de purga transaccional **sin imports** de los módulos dueños).
- **Router `backend/app/api/v1/calendar.py`**, registrado en `backend/app/main.py`:
  `GET /api/v1/calendar/range` · `GET /api/v1/calendar/calendars` · `GET /api/v1/calendar/events` · `POST /api/v1/calendar/events` · `GET|PATCH|DELETE /api/v1/calendar/events/{id}`.
- **Purga transaccional de vínculos**: `tasks`/`projects`/`habits` llaman a `calendar.links.purge_entity_links` en la **misma transacción** que el borrado y el evento de actividad.
- **UI** `frontend/assets/js/calendar.js` + `frontend/assets/css/calendar.css`, enlazada en `frontend/index.html` (`#/calendar`, mes por defecto; `#/calendar/day`; `#/calendar/week`): vistas día/semana/mes, CRUD de eventos, estados carga/vacío/error/éxito, foco atrapado y restaurado en los modales, navegación por teclado, ARIA en celdas y eventos, y adaptación responsive (en móvil el mes degrada a lista de días).
- **Exportación JSON v3**: `EXPORT_FORMAT_VERSION = 3` con `calendars`, `calendar_events` y `calendar_event_links` (FR-CAL-07).
- **Tooling de aislamiento**: `scripts/evolution.ps1` (fija la base de Evolution, **nunca** la de Mind, y restaura las variables al terminar).
- **Documentación alineada**: `DATABASE.md`, `REQUIREMENTS.md`, `docs/factory/decisions/ADR-004-calendar-engine.md`, `docs/factory/decisions/log.md`, `docs/factory/work/WORK_QUEUE.md`, `DESIGN_TASK.md` y `API_CONTRACTS.md`.

### Semántica fijada en Stage 2 (documentada en los contratos)

| Tema | Decisión |
|---|---|
| Recurrencia (`rrule`) | La columna existe desde `0007`, pero **el servicio rechaza** cualquier regla enviada (POST y PATCH) con `400 Regla de recurrencia no soportada`: la API no puede expandirla y no debe perder la intención en silencio. |
| Cancelación | Se expresa con `status="cancelled"`; `is_cancelled`/`is_recurring` siguen siendo `false` en Stage 2 (§2 del diseño). |
| `dst_adjustment` | El backend **aplica** la política DST (`gap_forward` / `ambiguous_first`), pero **el valor informado es siempre `null`**: se informa por ocurrencia desde Stage 3 (`0007` no tiene columna que lo persista). |
| `changed_fields` | Reporta los campos **persistidos** (`title`, `starts_at_utc`, `links`…), no las claves del request (`local_start`). Un PATCH que no cambia nada no escribe ni registra actividad. |
| Hora local | El cliente envía el **juego local** (`local_start`/`local_end`/`timezone`) y resuelve el offset iterando hasta punto fijo, de modo que el offset enviado siempre es aceptado por el backend; **el instante final y la política DST los decide el backend** (FR-CAL-04). |
| `GET /calendar/events` | Superficie de Stage 2 (§9 del diseño): regla de solapamiento §7.4, solo calendarios visibles y vínculos resueltos en lote (sin N+1). |

---

## 2. Archivos

**Backend — nuevos**

- `backend/app/modules/calendar/__init__.py`
- `backend/app/modules/calendar/models.py`
- `backend/app/modules/calendar/schemas.py`
- `backend/app/modules/calendar/repository.py`
- `backend/app/modules/calendar/service.py`
- `backend/app/modules/calendar/projection.py`
- `backend/app/modules/calendar/links.py`
- `backend/app/api/v1/calendar.py`
- `backend/migrations/versions/0007_calendar_core.py`
- `backend/tests/test_calendar.py` (74 pruebas)

**Backend — modificados**

- `backend/app/main.py` (registro del router)
- `backend/app/modules/data_service.py` (exportación v3)
- `backend/app/modules/tasks/service.py`, `backend/app/modules/projects/service.py`, `backend/app/modules/habits/service.py` (purga transaccional)
- `backend/tests/conftest.py`, `backend/tests/test_export.py`, `backend/tests/test_backup.py`, `backend/tests/test_habits.py`
- `backend/verify_migrations.py`, `backend/verify_acceptance.py`

**Frontend**

- `frontend/assets/js/calendar.js` (nuevo), `frontend/assets/css/calendar.css` (nuevo)
- `frontend/assets/js/app.js` (toast con `textContent`; fin de la inyección de HTML del backend), `frontend/index.html` (enlace `#/calendar`)

**Tooling y documentación**

- `scripts/evolution.ps1` (nuevo)
- `DATABASE.md`, `REQUIREMENTS.md`
- `docs/factory/decisions/ADR-004-calendar-engine.md` (nuevo), `docs/factory/decisions/log.md`
- `docs/factory/work/CAL-002/DESIGN_TASK.md` (nuevo), `docs/factory/work/CAL-002/API_CONTRACTS.md` (nuevo), `docs/factory/work/CAL-002/HANDOFF.md` (este archivo)
- `docs/factory/work/WORK_QUEUE.md`
- `docs/research/CAL-001-calendar-audit.md` (auditoría previa, sin cambios)

---

## 3. Validación

### Comandos exactos (todos con `scripts/evolution.ps1`)

| Comando | Resultado |
|---|---|
| `& .\scripts\evolution.ps1 pytest -q` | **218 passed**, 2 warnings (Deprecation de Starlette/FastAPI, preexistentes) |
| `& .\scripts\evolution.ps1 pytest tests/test_calendar.py -q` | **74 passed** |
| `& .\scripts\evolution.ps1 pytest tests/test_export.py tests/test_backup.py -q` | **6 passed** |
| `& .\scripts\evolution.ps1 ruff check app/modules/calendar app/api/v1/calendar.py app/main.py app/modules/data_service.py app/modules/habits/service.py app/modules/projects/service.py app/modules/tasks/service.py tests/conftest.py tests/test_backup.py tests/test_export.py tests/test_habits.py tests/test_calendar.py migrations/versions/0007_calendar_core.py verify_acceptance.py verify_migrations.py` | 1 solo hallazgo **preexistente** (`verify_acceptance.py:83` UP031, línea idéntica a `HEAD`, no tocada por CAL-002). El módulo nuevo, la migración y las pruebas no tienen hallazgos. |
| `& .\scripts\evolution.ps1 ruff check .` | 29 hallazgos, **todos preexistentes** en `migrations/env.py` y `migrations/versions/0001…0005` (archivos no modificados) más el UP031 de arriba. |
| `& .\scripts\evolution.ps1 -Root node --check <cada .js de frontend/assets/js>` | **9/9 OK** (`app.js`, `calendar.js`, `habit-entry.js`, `habits.js`, `home.js`, `notes.js`, `projects.js`, `settings.js`, `tasks.js`) |
| `& .\scripts\evolution.ps1 python verify_migrations.py` | **TODAS LAS VERIFICACIONES PASARON** (vacío → head, downgrade/upgrade hasta `0001`, `0007 → 0006 → 0007` con borrado de tablas y re-siembra de `Local`, `integrity_check=ok`, `foreign_key_check=0`) |
| `& .\scripts\evolution.ps1 python verify_acceptance.py` | **TODAS LAS VERIFICACIONES DE ACEPTACIÓN PASARON** (29 comprobaciones, incluido el flujo de calendario: calendario sembrado, CRUD, `/range`, export v3, delete, reinicio) |
| `git diff --check` | OK (sin errores de whitespace) |

### Cobertura añadida en esta iteración

`rrule` rechazada en POST y PATCH; `timezone` inválida en PATCH all-day → `400`; `changed_fields` con nombres persistidos; PATCH sin cambios reales sin evento de actividad; `GET /calendar/events` con la regla de solapamiento §7.4, exclusión de no solapados, exclusión de calendarios no visibles y `from > to` → `400`; `is_cancelled=false` con `status="cancelled"`; **rollback de la purga** (si el borrado falla después de purgar, los vínculos y la entidad siguen ahí); exportación v3 con evento **y** vínculo; backup/restore con evento **y** vínculo.

### Revisión visual (Edge headless + CDP, base temporal y servidor `127.0.0.1:8010`)

- **Sin overflow horizontal** en las 9 combinaciones de vista × viewport (`document.documentElement.scrollWidth == clientWidth` y lista de elementos desbordantes vacía): `#/calendar`, `#/calendar/day`, `#/calendar/week` × 1440×900, 768×1024, 390×844.
- **Flujo E2E por la UI real: 18/18 PASS** — carga de la vista, alta de evento, toast «Evento creado», evento visible, detalle, edición, toast «Evento actualizado», confirmación de borrado, toast «Evento eliminado», navegación de periodo (siguiente/anterior/Hoy) y renderizado de las vistas semanal y diaria.
- **Modal en móvil: 12/12 PASS** — el modal cabe en el viewport (311 px de 375), el foco entra al abrir, la trampa de foco lo mantiene dentro tras 25 `Tab`, **ESC cierra** y **el foco vuelve al botón que lo abrió** (`#cal-new-btn`).
- **Estados: 6/6 PASS** — con la API bloqueada por CDP aparece el estado de error con `role="alert"` y botón «Reintentar» (no una lista vacía); al reintentar vuelve el contenido; en un período sin datos aparece el estado vacío «Sin eventos en este período» con la acción «Nuevo evento»; **0 excepciones de página y 0 errores de consola**.
- Las capturas se guardaron **solo en local** (`%TEMP%\opencode\lifeos_shots`); no se adjuntan ni se solicitan.

### Aislamiento de datos

- `pytest` usa `LIFEOS_DATA_DIR` temporal (`backend/tests/conftest.py`); `verify_migrations.py` y `verify_acceptance.py` usan directorios temporales propios y **eliminan `LIFEOS_DATABASE_URL`** del entorno de sus subprocesos.
- **Base de Mind intacta**: `%LOCALAPPDATA%\LifeOS\lifeos.db` → `alembic_version = 0010_repair_mind_canvas_schema`, **sin** tabla `calendars`, `LastWriteTime` anterior a esta tarea.
- **Base de Evolution**: `alembic_version = 0007_calendar_core`, una sola fila (`Local`), sin datos de prueba residuales, `integrity_check=ok`, `foreign_key_check` sin hallazgos.

---

## 4. Incidente corregido durante la verificación final

**Síntoma:** `verify_acceptance.py` fijaba `LIFEOS_DATA_DIR` a un directorio temporal pero **no eliminaba `LIFEOS_DATABASE_URL`**, que `app/core/config.py` prioriza sobre `LIFEOS_DATA_DIR`. Ejecutado a través de `scripts/evolution.ps1` (que sí define esa variable), el servidor de la verificación escribía sus datos de prueba en la **base de Evolution** en lugar de la temporal.

**Corrección:** `ENV.pop("LIFEOS_DATABASE_URL", None)` en `backend/verify_acceptance.py` (igual que ya hacía `verify_migrations.py`). Reejecutada la verificación: verde y **sin escribir en la base de Evolution** (mtime sin cambios).

**Limpieza:** las dos ejecuciones anteriores habían dejado en la base de Evolution 2 proyectos, 2 tareas, 2 hábitos, 2 entradas, 16 eventos de actividad y la preferencia de tema — **todas filas de los fixtures de aceptación** (verificado por nombre y marca de tiempo). Se hizo una copia de seguridad (`lifeos_evolution.db.pre-cleanup-20261203-202820.bak`, fuera del repositorio) y se eliminaron esas filas; la base queda con la única fila sembrada `Local`.

---

## 5. Límites, riesgos y pendientes

- **Aceptación del PO pendiente**: la tarea queda en **REVIEW**. Esta es QA propia (mismo agente que implementó), no revisión independiente.
- **Stage 3+ sin implementar y con autorización propia**: recurrencia (`rrule`), `dst_adjustment` por ocurrencia, `warnings[]`, módulo `recurrence.py`, widget `calendar_week`, ICS y Google (solo lectura). `0011_merge_calendar_mind` **no** se creó (queda para la integración con `product/mind-core`).
- **Sin UI para crear/quitar vínculos**: la API los soporta (POST/PATCH con `links`) y la UI los muestra en el detalle y navega a la entidad vinculada, pero **no hay todavía un control de UI para añadirlos o quitarlos**. Impacto: un usuario no puede vincular un evento desde la interfaz.
- **Sin rutas por entidad para tareas y hábitos**: el salto a entidad existe para proyectos (`#/projects/:id`); para tareas y hábitos la API expone `href` (`#/tasks`, `#/habits`) sin destino por id. Contextual y deep-links desde tareas/hábitos son Stage 3 (FR-CAL-06).
- **`RangeResponse.items` no tiene modelo tipado**: la respuesta de `/range` se serializa sin un modelo Pydantic propio; el contrato sí está documentado.
- **N+1 residual mínimo**: `_link_outs` de un evento individual hace una consulta (aceptable); el listado y la proyección resuelven los vínculos **en lote**.
- **`dst_adjustment` siempre `null`** en Stage 2 (por diseño; se informa por ocurrencia en Stage 3).
- **Ruff**: los 29 hallazgos del chequeo general son **preexistentes** en archivos no modificados; no se corrigieron para no mezclar un cambio ajeno a CAL-002.
- **Revisión visual en dispositivo táctil físico** no realizada (solo emulación por CDP).
- **Sin commits ni push**: por instrucción del PO, la entrega queda en el working tree de `product/lifeos-evolution` para revisión. Los ficheros modificados y los nuevos están sin seguimiento o modificados respecto de `92441d0`.
