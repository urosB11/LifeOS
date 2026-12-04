# Registro de decisiones — Life OS Factory

**Propósito:** Histórico de decisiones arquitectónicas y de producto.
**Mantenimiento:** Agregar una entrada por cada ADR aceptado.

---

## Formato de entrada

```
### ADR-XXX: [Título]
- **Fecha:** YYYY-MM-DD
- **Estado:** Aceptada / Rechazada / Reemplazada
- **Decidido por:** [Product Owner]
- **Archivo:** [link al ADR completo]
- **Resumen:** [una línea]
```

---

## Decisiones registradas

### ADR-001: Dirección visual Phase 8 (dark como identidad principal)
- **Fecha:** 2026-11-17
- **Estado:** Aceptada
- **Decidido por:** Product Owner
- **Archivo:** (documentada en AGENTS.md §2 y VISION.md)
- **Resumen:** Dark theme como identidad visual principal, con soporte para light y system.

### ADR-002: Estructura factory para coordinación de trabajo
- **Fecha:** 2026-11-20
- **Estado:** Aceptada
- **Decidido por:** Product Owner
- **Archivo:** docs/factory/README.md
- **Resumen:** Sistema de roles, flujos y plantillas para coordinar trabajo entre agentes. Agentes identificados por función, no por modelo.

---

### ADR-003: Grid persistente para la personalización de Home
- **Fecha:** 2026-11-22
- **Estado:** Aceptada
- **Decidido por:** Product Owner
- **Archivo:** docs/factory/decisions/ADR-003-home-widget-grid-layout.md
- **Resumen:** Extender las preferencias de widgets con spans validados y orden global en un grid responsive, manteniendo SQLite/API/exportación como fuentes persistentes.

### ADR-004: Calendar Engine propio de LifeOS
- **Fecha:** 2026-12-02
- **Estado:** Aceptada (arquitectura aprobada; diseño técnico consolidado tras revisión independiente con hallazgos P1–P3 incorporados en documentación; **Stage 2 implementado el 2026-12-03 y en REVIEW**)
- **Decidido por:** Product Owner
- **Archivo:** docs/factory/decisions/ADR-004-calendar-engine.md
- **Resumen:** Calendario como módulo propio con proyección unificada sin duplicar tareas/hábitos; alcance FULL (D1), sync ICS + Google **solo lectura** (P3) con CalDAV/Microsoft diferidos (P7), recurrencias en Stage 3 (D3); purga transaccional de vínculos (P5); plan Stage 1–5 con migraciones sujetas a aprobación. P2/P8 resueltas; P1 (Stage 4) y P4 (Phase 14) pendientes; P6 diferida; **Stage 2 implementado (2026-12-03) y en REVIEW**; Stage 3+ bloqueado por autorización propia.
- **Revisión de diseño CAL-002 (2026-12-02):** veredicto **APROBADO CON OBSERVACIONES**, cero P0. Hallazgos P1-1…P1-6, P2-1…P2-11 y P3-1…P3-4 incorporados en `DESIGN_TASK.md`, `API_CONTRACTS.md` y este ADR (CHECK constraints, `sequence INTEGER`, SHA-256, redirect URI fija, semántica COUNT/EXDATE RFC 5545, alternativa `local_start`/`local_end` completa, catálogo `import_warnings`, `errors` vs `warnings[]`, metadata de `activity_events`, prefijo `/api/v1`, secuencia de `EXPORT_FORMAT_VERSION` **2 → 3 → 4 → 5**). Solo documentación: sin código, migraciones ni habilitación de Stage 2. **P8 (revisión independiente formal) sigue pendiente.**
- **Verificación P2-11 (2026-12-02):** confirmada `EXPORT_FORMAT_VERSION = 2` como versión vigente pre-Stage 2 (en `backend/app/modules/data_service.py`, con cabecera `X-LifeOS-Format-Version` y `test_export.py` coherentes) y documentada la secuencia **2 (actual) → 3 (Stage 2) → 4 (Stage 3) → 5 (Stage 4/5)** en `DESIGN_TASK.md` §17, `API_CONTRACTS.md` §13 y este ADR. El cambio de la constante y de `verify_acceptance.py` / `test_export.py` queda explícitamente asignado a la implementación de cada etapa; **no se ejecuta en CAL-002**. Se documenta además una deriva preexistente: `verify_acceptance.py` aún afirma `format_version == 1` (valor previo al bump `1 → 2` de `18e1d3c`), a alinear en la implementación de Stage 2. **Sin cambios de código, migraciones, commits ni push; Stage 2 sigue bloqueado.**

*(Agregar nuevas entradas debajo de esta línea)*

### CAL-002 iteración 2026-12-03: P2 + migración `0007` + wrapper de aislamiento (sin módulo)
- **Fecha:** 2026-12-03
- **Estado:** Completada la porción autorizada por el PO; Stage 2 (módulo) **sin implementar**
- **Decidido por:** Product Owner ("Autorizar P2 + migración, dejar P8"; "Script wrapper en el repo")
- **Alcance ejecutado:**
  - **P2 aplicado:** `REQUIREMENTS.md` ahora define **FR-CAL-01 a FR-CAL-07** (nueva §3.10) y §6 deja de excluir el calendario local (siguen fuera ICS/Google/terceros hasta Stage 4/5).
  - **Migración `0007_calendar_core` creada y verificada:** tablas `calendars` (con fila sembrada `Local` de UUID fijo `00000000-0000-4000-8000-000000000001`), `calendar_events` (columnas `rrule`/`exdate` presentes y NULL; `import_warnings` se agrega en `0009`) y `calendar_event_links`, con CHECK constraints obligatorios (`kind`, `source_type`, `status`, par temporal, `entity_type`) y FKs `RESTRICT`/`CASCADE`. Verificada en base temporal: vacía → `0007`, CHECK rechazados, FK RESTRICT/CASCADE, downgrade/upgrade, `integrity_check`/`foreign_key_check` limpios (`backend/verify_migrations.py`, actualizado a `HEAD = 0007_calendar_core`).
  - **Wrapper de aislamiento:** `scripts/evolution.ps1` fija `LIFEOS_DATABASE_URL`/`LIFEOS_DATA_DIR` hacia `%LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db`, verifica que la URL no sea la de Mind y ejecuta `alembic`/`pytest`/app/tests sobre la base correcta. `DATABASE.md` §10 documenta el procedimiento. Verificado: `alembic current` → `0006_home_widget_grid (head)` sobre la base de Evolution.
  - **`DATABASE.md` actualizado en la misma tarea:** §2, §3.3, §5.13–§5.15, §6, §7, §9.1 y §10.
- **Calidad:** `pytest` 143/144 (el fallo `test_habit_calendar_month` es **preexistente y dependiente de la fecha**: asume que hoy cae en 2026-11); `ruff check` sin errores en los archivos tocados (los 29 errores del repo son preexistentes en HEAD); `node --check` OK en los 8 JS del frontend.
- **Pendientes que siguen abiertos:** **P8** (revisión independiente formal), **aprobación registrada de la migración `0007`**, y la implementación del módulo Stage 2 (models/service/projection/links/router/`calendar.js`/nav) que queda **detenida hasta que P8 se complete** por decisión del PO. Sin commits ni push en esta iteración.

---

### CAL-002 — Remediación P8 (2026-12-03): hallazgos P1/P2 resueltos antes de Stage 2
- **Fecha:** 2026-12-03
- **Estado:** Completada; **P8 resuelta** (veredicto previo APPROVED WITH OBSERVATIONS). Stage 2 sigue **sin implementar** (falta aprobación formal de `0007` + autorización del PO).
- **Alcance:** solo los hallazgos P1/P2 del informe P8; sin cambios de funcionalidad ajena.
- **P1-1 (aislamiento) — resuelto:**
  - `scripts/evolution.ps1`: `LIFEOS_DATABASE_URL`/`LIFEOS_DATA_DIR` se capturan antes y se **restauran en un `finally`** (incluye la ruta `-Verify` con `exit`); documentado en el help (`.DESCRIPTION` + sección `.USING PYTEST`).
  - `backend/tests/conftest.py`: `os.environ.pop("LIFEOS_DATABASE_URL", None)` antes de importar la app **más verificación ruidosa** (`RuntimeError`) de que la URL resuelta contenga el directorio temporal.
  - Evidencia: (a) wrapper con env no definida → sigue no definida; (b) con `SENTINEL_*` → restaurada en las ramas `-Verify`, comando real y `pytest`; (c) `pytest` ejecutado **sin wrapper y con `LIFEOS_DATABASE_URL` apuntando a la DB real de Evolution** → `1 passed` y la DB **sin cambios** (192.512 bytes, mtime idéntico).
- **P1-2 (integración Alembic) — documentado sin crear:** revisión prevista **`0011_merge_calendar_mind`** con `down_revision = ("0007_calendar_core", "0010_repair_mind_canvas_schema")` y reglas de resolución de conflictos en `DATABASE.md` §10 (cabeza única post-merge, `shutil.which`, `ENV.pop`, tablas calendario + mind), con referencias en `DESIGN_TASK.md` §6.5, `ADR-004` (plan de etapas + notas) y el docstring de `backend/verify_migrations.py`. **No se creó ni ejecutó `0011`.**
- **P2-1/P2-2/P2-3 (documentación) — resueltos:** eliminadas las contradicciones en `DESIGN_TASK.md` (líneas de estado, §4, §6.1, §6.5, §19.1-C5, §18, §19.2-P2/P8, §19.3), `API_CONTRACTS.md` (estado, §1, §13) y `ADR-004` (cabecera, tabla de planos, plan de etapas, checklist de Autorización, Notas, Riesgos, C5). Estados coherentes: **P2 aplicada · P8 resuelta · `0007` creada/verificada con aprobación formal pendiente · módulo sin implementar.**
- **P2-4 (test con dependencia de fecha) — resuelto:** `test_habit_calendar_month` ahora compara `data["today"]` con la fecha local real (`datetime.now(ZoneInfo(DEFAULT_TIMEZONE))`) en lugar de asumir `2026-11`; sin eliminar ni cuarentenar el test.
- **P2-5 (uso del wrapper) — documentado:** ayuda de `scripts/evolution.ps1` (`.USING PYTEST`) y `DATABASE.md` §10 indican `scripts/evolution.ps1 pytest` como único camino soportado y prohíben `python -m pytest`/`pytest` a secas con la variable exportada.
- **Validación:** `pytest` **144/144** (antes 143+1); `ruff check` y AST OK en `conftest.py`, `test_habits.py`, `verify_migrations.py`; `verify_migrations.py` completo en verde (base temporal); `alembic current` → `0006_home_widget_grid` sobre Evolution (**sin migraciones ejecutadas sobre Evolution ni Mind**); DB de Evolution sin cambios (192.512 bytes, mtime 10:11:47) y DB de Mind intacta (1.011.712 bytes, `0010_repair_mind_canvas_schema`, mtime 2026-12-02, solo lectura).
- **Pendientes (P3, fuera de este alcance):** aserción de borrado de tablas de calendario en `verify_migrations.py` (P3-1), `UnicodeEncodeError` en consola cp1252 (P3-2), referencia cruzada FR-CAL-05/06 en `REQUIREMENTS.md:243` (P3-3), numeración `0007` duplicada con mind-core — IDs distintos, sin conflicto (P3-4), defaults/CHECKs menores de `0007` (P3-5), estilo `op.f()` en índices (P3-6), guards menores del wrapper (P3-7). Además siguen abiertos: aprobación formal de `0007`, P1 (Stage 4), P4 (Phase 14). Sin commits ni push.

---

### CAL-002 Stage 2 — Implementación del núcleo funcional (2026-12-03)
- **Fecha:** 2026-12-03
- **Estado:** **Completada** — Stage 2 implementado y verificado; **en REVIEW** (aceptación del PO pendiente)
- **Decidido por:** Product Owner (autorización explícita para completar CAL-002 Stage 2, incluida la migración `0007`)
- **Alcance ejecutado:**
  - **Migración `0007_calendar_core` aplicada** en la base de Evolution (`%LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db`, `alembic current` → `0007_calendar_core (head)`, una sola cabeza). **La base de Mind no se leyó ni se modificó.** No se creó `0011_merge_calendar_mind` (queda para la integración con `product/mind-core`).
  - **Módulo `backend/app/modules/calendar/`**: `models.py` (con los mismos CHECK que la migración), `schemas.py`, `repository.py`, `service.py`, `projection.py` y `links.py` (seam de purga sin imports de los módulos dueños).
  - **Router** `backend/app/api/v1/calendar.py` registrado en `main.py`: `GET /calendar/range`, `GET /calendar/calendars`, `GET|POST /calendar/events`, `GET|PATCH|DELETE /calendar/events/{id}`.
  - **Purga transaccional** de vínculos al borrar tarea/proyecto/hábito (`tasks`/`projects`/`habits` → `calendar.links.purge_entity_links`), en la misma transacción que el borrado y el evento de actividad.
  - **UI** `frontend/assets/js/calendar.js` + `frontend/assets/css/calendar.css`: `#/calendar` (mes por defecto), `#/calendar/day`, `#/calendar/week`; CRUD de eventos; estados carga/vacío/error/éxito; foco atrapado y restaurado en los modales; teclado (←/→/PageUp/PageDown); ARIA en celdas y eventos; responsive 1440/768/390.
  - **Exportación v3**: `EXPORT_FORMAT_VERSION = 3` con `calendars`, `calendar_events` y `calendar_event_links`; `verify_acceptance.py` y `test_export.py` alineados (se corrige además la deriva preexistente que afirmaba `format_version == 1`).
  - **Documentación alineada**: `DATABASE.md` (exportación v3, cadena de migraciones), `DESIGN_TASK.md` (§4, §7.5, §17, §18, §20), `API_CONTRACTS.md` (§1, §2, §3, §3.5, §5, §13), este ADR y `REQUIREMENTS.md`.
- **Correcciones de la auditoría de implementación (read-only, dos revisores):**
  - Frontend: la edición de un evento **all-day** fallaba al leer `local_start` ausente; el cliente calculaba el instante UTC en el navegador (prohibido por FR-CAL-04) → ahora envía el **juego local** (`local_start`/`local_end`/`timezone`) y resuelve el offset iterando hasta punto fijo, de modo que el offset enviado siempre es uno de los válidos para esa hora en esa zona (verificado contra `zoneinfo` en 13 casos de zona/DST); el backend sigue siendo la autoridad del instante y de la política DST.
  - Backend: los vínculos huérfanos se omitían con título vacío → ahora se omiten; `source_type` se derivaba del calendario contenedor; `timezone` inválida en un PATCH all-day se aceptaba en silencio → ahora `400`; una `rrule` enviada se perdía en silencio → ahora `400 Regla de recurrencia no soportada`; `changed_fields` informaba claves del request → ahora informa los campos **persistidos**; `GET /calendar/events` ahora aplica la regla de solapamiento §7.4, filtra calendarios no visibles y evita N+1.
  - Tooling: `scripts/evolution.ps1` devolvía código de salida 1 cuando el comando escribía en stderr (p. ej. warnings de pytest) → ahora devuelve el estado real; `verify_migrations.py` fallaba con `UnicodeEncodeError` en consola cp1252 → se fuerza UTF-8; se añade la verificación de **downgrade `0007 → 0006 → 0007`** (borra las tablas y vuelve a sembrar `Local`), que era el P3-1 pendiente.
  - **Aislamiento de `verify_acceptance.py` (encontrado durante la verificación final):** el script fijaba `LIFEOS_DATA_DIR` a un directorio temporal pero **no eliminaba `LIFEOS_DATABASE_URL`**, que `config.py` prioriza sobre `LIFEOS_DATA_DIR`. Ejecutado a través de `scripts/evolution.ps1` (que sí define esa variable), el servidor de la verificación escribía sus datos de prueba en la **base de Evolution** en lugar de la temporal → ahora hace `ENV.pop("LIFEOS_DATABASE_URL", None)`, igual que `verify_migrations.py`. Los datos de prueba que las dos ejecuciones anteriores habían dejado en la base de Evolution (2 proyectos, 2 tareas, 2 hábitos, 2 entradas, 16 eventos de actividad y la preferencia de tema, todos con los nombres de los fixtures) se **eliminaron** tras hacer una copia de seguridad (`lifeos_evolution.db.pre-cleanup-20261203-202820.bak`, fuera del repositorio). La base de Evolution queda con solo la fila sembrada `Local`; `integrity_check=ok` y `foreign_key_check` sin hallazgos. Reejecutada la verificación de aceptación con el arreglo: verde y **sin escribir en la base de Evolution** (mtime sin cambios).
- **Calidad:** `pytest` **218/218** (suite completa, base temporal); `ruff check` en verde sobre los archivos del módulo; `node --check` en verde en todos los JS del frontend; `verify_migrations.py` completo en verde; `verify_acceptance.py` completo en verde (incluye el nuevo flujo de calendario); revisión visual en navegador (Edge headless/CDP) en 1440×900, 768×1024 y 390×844 sin overflow horizontal.
- **Pendientes / límites:** la **aceptación del PO** sobre el Stage 2 (la tarea queda en REVIEW); Stage 3+ (recurrencia, `dst_adjustment` por ocurrencia, `warnings[]`, widget `calendar_week`, ICS, Google) **sin implementar** y con autorización propia; `0011_merge_calendar_mind` sin crear; **sin commits ni push** (la entrega queda en el working tree).
