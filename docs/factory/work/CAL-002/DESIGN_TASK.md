# CAL-002 — Diseño arquitectónico y funcional del Calendar Engine

**Fecha:** 2026-12-02 (Stage 2 implementado y verificado el 2026-12-03)
**Estado:** **Stage 2 (núcleo funcional) IMPLEMENTADO y en REVIEW** — PO aprobó D1–D3 (2026-12-02) y el plan de corrección de la revisión técnica; ADR-004 aceptada · P2 aplicado (FR-CAL-01..07) · P8 realizada (APPROVED WITH OBSERVATIONS + remediación) · migración `0007` creada, verificada y aplicada en la base de Evolution (2026-12-03) · **Stage 3+ sin implementar (requiere autorización propia).**
**Referencia:** `docs/research/CAL-001-calendar-audit.md` · `docs/factory/decisions/ADR-004-calendar-engine.md` · `docs/factory/work/CAL-002/API_CONTRACTS.md` · `docs/factory/work/CAL-002/HANDOFF.md`
**Rama:** `product/lifeos-evolution`
**Relacionado con:** `ARCHITECTURE.md`, `DATABASE.md`, `REQUIREMENTS.md`, `VISION.md`, `ROADMAP.md`

> **Este documento nació como diseño (Stage 1) y ahora describe el Stage 2 implementado.** Las secciones normative (modelo, contratos, semántica) siguen siendo la referencia; el estado de avance y la evidencia están en §18 y en `HANDOFF.md`. Cada etapa posterior con migración requiere autorización explícita del Product Owner.

---

## 1. Contexto y objetivo

LifeOS no tiene calendario: solo existe la cuadrícula de consistencia de hábitos (Fase 7, `habits/service.py::calendar()` y `week()`) y `tasks.due_date` como fecha local sin hora. La auditoría CAL-001 determinó que ninguno de los cuatro repositorios evaluados (mitra, keeper.sh, luna, fullcalendar) se adapta a la arquitectura vigente sin introducir dependencias prohibidas, procesos residentes, licencias incompatibles (AGPL-3.0 en mitra y keeper.sh; sin licencia en luna) o reemplazar el modelo de datos.

Este diseño propone un **Calendar Engine** como sistema temporal transversal que:

- Unifica eventos propios, vencimientos de tareas y días programados de hábitos en una sola vista, **sin duplicar datos**.
- Mantiene una fuente de verdad por módulo y separa vencimientos de bloques de trabajo.
- Respeta la arquitectura vigente: monolito modular, SQLite, SQLAlchemy síncrono, API `/api/v1`, frontend nativo sin build.
- Se extiende a ICS y Google Calendar mediante puertos, sin acoplar el núcleo a proveedores.

---

## 2. Decisiones aprobadas por el Product Owner (2026-12-02)

| ID | Decisión | Contenido |
|---|---|---|
| **D1** | Alcance funcional **FULL** | Eventos de día completo; eventos con hora de inicio y duración; bloques de trabajo asociados a tareas; vistas **diaria, semanal y mensual**; eventos independientes y vinculados a entidades; proyección unificada; arquitectura preparada para integraciones. Navegación principal `#/calendar` como sección independiente, sin impedir vistas contextuales desde Home, Tasks y Projects. |
| **D2** | Sincronización **ICS + Google** | Prioridad: (1) motor interno, (2) importación ICS de solo lectura, (3) Google Calendar. **CalDAV y Microsoft quedan fuera de la prioridad inicial** y requieren decisión posterior. No implementar ahora ningún adaptador. La arquitectura define puertos y contratos. Credenciales, OAuth y secretos → **Phase 14** con análisis de seguridad. |
| **D3** | Recurrencias en **Stage 3** | Subconjunto RRULE: `FREQ` (DAILY, WEEKLY, MONTHLY, YEARLY), `INTERVAL`, `BYDAY`, `BYMONTHDAY`, `COUNT`, `UNTIL`. Excepciones, exclusiones, modificación de ocurrencias individuales, expansión por rango, zonas horarias, DST y límites de expansión. No ampliar el estándar sin justificación. |

**Decisiones complementarias aprobadas:** navegación `#/calendar`; vistas diaria/semanal/mensual en alcance completo; bloques temporales y duración en alcance completo; widget `calendar_week` en **Stage 3**; ventana máxima de consulta **366 días**; ICS antes que Google; CalDAV y Microsoft fuera de la prioridad inicial; gestión avanzada de secretos en **Phase 14**.

### 2.1 Decisiones de producto aplicadas en esta revisión (P3, P5, P6, P7)

| ID | Decisión | Estado | Aplicación en el diseño |
|---|---|---|---|
| **P3** | Google Calendar **solo lectura** en Stage 5 | **Aprobada** | `SourceCapabilities.write=False` para Google; los puertos conservan interfaces extensibles para una futura sincronización bidireccional, que **no está aprobada** ni implementada. |
| **P5** | Eliminación transaccional de referencias huérfanas | **Aprobada** | Ver §11: seam `calendar/links.py` invocado por `tasks`/`projects`/`habits` en la misma transacción. Deja de ser opcional. |
| **P6** | Vista agenda | **Diferida** | No se incorpora ni se descarta formalmente; no bloquea el motor de calendario. |
| **P7** | CalDAV y Microsoft | **Diferida** | Mantenidos como extensiones futuras; fuera de alcance actual; sin dependencias ni diseño específico en esta etapa. |

Las decisiones **pendientes** (P1 y P4) se mantienen como tal; **P2 quedó aplicada** y **P8 quedó resuelta** (revisión 2026-12-03, veredicto APPROVED WITH OBSERVATIONS + remediación); ver §19.2.

---

## 3. Contradicciones detectadas entre la propuesta original y las decisiones del PO

Se documentan explícitamente; en todos los casos prevalece la decisión del PO.

| # | Propuesta original (CAL-002 v1 / CAL-001) | Decisión del PO | Resolución adoptada |
|---|---|---|---|
| C1 | §6.4 incluía una cuarta **vista agenda** (Etapa 3) | D1 aprueba solo diaria, semanal y mensual; P6 difiere el destino de agenda | **Vista agenda diferida.** No se diseña ni implementa en esta etapa, pero la decisión no se cierra formalmente: queda documentada como diferida (P6) y no bloquea el motor de calendario. |
| C2 | Etapa 5 = CalDAV; Etapa 6 = Google + Microsoft | D2: ICS (Stage 4) y Google (Stage 5); CalDAV y Microsoft fuera de prioridad | **Se elimina la etapa de CalDAV.** Stage 5 = Google. Los puertos conservan capacidad para CalDAV/Microsoft como extensión futura sin etapa asignada. |
| C3 | Etapa 2 solo vista mes y semana "sin drag&drop"; vista día quedaba como pregunta abierta | D1 + complementarias: vistas diaria, semanal y mensual en alcance completo; Stage 2 las incluye | **Las tres vistas se implementan en Stage 2.** El "sin drag&drop" inicial se mantiene como simplificación de Stage 2 (interacción de creación por formulario/click), no como exclusión de alcance. |
| C4 | Google Calendar en "Fase 14+" (ADR-004 v1, CAL-001 §9) | D2 crea Stage 5 para Google, pero difiere credenciales/secretos a Phase 14 | **Coexisten:** Stage 5 es la etapa de producto para Google; su implementación queda **bloqueada** hasta que exista el diseño de seguridad de Phase 14 y se actualice `REQUIREMENTS.md` §6. |
| C5 | `REQUIREMENTS.md` §6 excluye "Calendario sincronizado con terceros" e "Integraciones Gmail, Calendar…" (líneas 225–227) | D2 aprueba ICS y Google como stages futuros; P2 amplía el prerrequisito de requisitos a Stage 2 | **No se modifica `REQUIREMENTS.md` en CAL-002.** P2 es ahora **prerrequisito de Stage 2** (no solo de Stage 4/5): los FR propuestos y los ajustes de §6 se documentan en §19.3 y deben autorizarse antes de implementar el núcleo. *Resuelto 2026-12-03: P2 aplicada por autorización del PO (FR-CAL-01 a FR-CAL-07 en §3.10 + ajuste de §6).* |
| C6 | Modelo original: `calendar_events.source_type` con valores `local, task,habit, ics, caldav, google, microsoft` | Principio aprobado: una fuente de verdad por módulo; no duplicar tareas ni hábitos | **Corregido:** `source_type` en `calendar_events` solo admite `local`, `ics`, `google` (reservados `caldav`, `microsoft`) y coincide con `calendars.kind` (invariante de escritura). Los valores `task`/`habit` pertenecen al **ítem de proyección**: en `/range` el campo de ítem se renombra a **`item_type`** (`calendar_event`, `task_due`, `habit_scheduled`) y la procedencia del evento se expone como **`event_source`** (`local`, `ics`, `google`, `null` para los ítems derivados), eliminando la sobrecarga de nombres. |
| C7 | Etapa 2 creaba la tabla `calendar_event_links` pero la funcionalidad de vínculos estaba en Etapa 3 | D1 incluye "eventos vinculados a entidades" en el alcance FULL | **Vínculos suben a Stage 2** (schema + API + visualización en detalle): crear la tabla sin API durante un stage generaría un estado intermedio innecesario. Stage 3 queda para recurrencia + widget. |
| C8 | Modelo original incluía columna `rdate` (fechas extra) | D3 lista exclusiones (`exdate` implícito) y excepciones; "no ampliar sin justificación" | **Se elimina `rdate`.** `exdate` (exclusiones) + `calendar_occurrence_overrides` (excepciones por ocurrencia) cubren lo aprobado. Reintroducir `rdate` exige nueva decisión. |
| C9 | §7.3 proponía tabla `calendar_sync_runs` para historial de sync | Arquitectura vigente: `activity_events` como historial complementario, sin duplicar | **Se descarta `calendar_sync_runs`.** Los refrescos se registran como `calendar_source.refreshed` en `activity_events` con métricas en metadata. |
| C10 | Propuesta v1: purga de vínculos **opcional** (P5 pendiente) y red de seguridad por lectura | P5 **aprobada**: eliminación transaccional | **Purga obligatoria y transaccional** vía seam `calendar/links.py` (§11). La omisión de huérfanos en lectura se conserva solo como red de seguridad secundaria. |
| C11 | Stage 5 decía "alcance de escritura según decisión P3" (pendiente) | P3 **aprobada**: Google **solo lectura** | **Stage 5 es de solo lectura** (`SourceCapabilities.write=False`); la escritura bidireccional queda como extensión futura no aprobada (§13.3). |
| C12 | Modelo con `calendar_events.source_id` + tabla `calendar_external_refs` (dos mecanismos de identidad remota) | A4: una sola identidad remota | **Se elimina `calendar_events.source_id`.** La identidad remota vive únicamente en `calendar_external_refs` (Stage 4/5); `source_type` conserva solo la procedencia. |

---

## 4. ADR-004 — cierre

El ADR completo está en **`docs/factory/decisions/ADR-004-calendar-engine.md`**, registrado en `docs/factory/decisions/log.md`. Su estado se distingue en cuatro planos:

- **Decisión arquitectónica aceptada por el PO** (2026-12-02: D1–D3 + complementarias).
- **Diseño técnico consolidado** (este documento + `API_CONTRACTS.md`, tras la revisión técnica).
- **Revisión independiente (P8) realizada** (2026-12-03: APPROVED WITH OBSERVATIONS; hallazgos P1/P2 remediados en `scripts/evolution.ps1`, `backend/tests/conftest.py`, `backend/tests/test_habits.py` y documentación — ver `docs/factory/decisions/log.md`).
- **Stage 2 implementado (2026-12-03):** autorización del PO para completar el Stage 2 y migración `0007` creada, verificada en base temporal y aplicada en la base de Evolution. Estado **REVIEW** (aceptación pendiente del PO); evidencia en `HANDOFF.md`.

Resumen: construir el Calendar Engine propio en `app/modules/calendar/` con proyección unificada, cero dependencias nuevas en el núcleo (stdlib: `datetime`, `zoneinfo`) y puertos para ICS/Google; alternativas descartadas: mitra (AGPL, Node), keeper.sh (AGPL, Postgres+Redis), fullcalendar (bundler+Preact), luna (sin licencia), no construir calendario.

---

## 5. Arquitectura de módulos y responsabilidades

Sigue el patrón de los módulos existentes (`tasks`, `habits`, `projects`): paquete con models/schemas/repository/service + router API + vista JS nativa.

```text
backend/app/modules/calendar/
├── __init__.py
├── models.py          # SQLAlchemy: Calendar, CalendarEvent, CalendarEventLink
│                      #   (+ CalendarOccurrenceOverride desde Stage 3)
├── schemas.py         # Pydantic: creación/actualización/respuesta, validaciones
├── repository.py      # Consultas SQLAlchemy síncrono (CRUD + solapamiento por rango)
├── service.py         # Casos de uso; registra activity_events en la MISMA transacción
├── projection.py      # Proyección unificada: eventos + tareas + hábitos (solo lectura)
├── links.py           # Seam de purga de vínculos huérfanos; SIN imports de otros módulos (§11)
├── recurrence.py      # Stage 3: parseo y expansión del subconjunto RRULE (stdlib)
└── ports.py           # Contrato CalendarSource (Stage 1 como diseño; sin implementar)
    # adapters/        # Stage 4: ics.py · Stage 5: google.py  (carpeta vacía hasta autorización)

backend/app/api/v1/calendar.py     # Router; se registra en app/main.py (include_router)
frontend/assets/js/calendar.js     # Vistas día/semana/mes, JS nativo sin build
```

**Responsabilidades y fronteras:**

| Componente | Responsabilidad | No hace |
|---|---|---|
| `service.py` | CRUD de eventos y calendarios; validación de negocio; `record_event` atómico | No muta `tasks` ni `habits` |
| `links.py` | `purge_entity_links(db, entity_type, entity_id)` → `DELETE` de `calendar_event_links` para una entidad; **invocado por los servicios dueños** (`tasks`/`projects`/`habits`) dentro de su propia transacción | No importa `tasks`, `projects`, `habits` ni `projection`; no decide si la entidad puede borrarse |
| `projection.py` | Leer `tasks` (por `due_date`) y `habits` (vía `scheduling.is_scheduled`) para el rango, y combinarlos con eventos | No escribe en esos módulos; no persiste la proyección |
| `recurrence.py` | Parsear `rrule` (subconjunto D3) y expandir ocurrencias dentro de una ventana | No materializa ocurrencias en tablas (principio "proyectar, no duplicar" de `habits/scheduling.py`) |
| `ports.py` | Contrato `CalendarSource` + tipos `RemoteEvent`/`SourceCapabilities` | No contiene lógica de red ni dependencias externas |
| `calendar.js` | Renderizar `/calendar/range` en día/semana/mes; estados de UI | No calcula recurrencias ni zonas horarias en el cliente (usa `local_start`/`local_end` del backend) |

**Dirección de dependencias (A1/P5):** `tasks`/`projects`/`habits` → `calendar.links` (solo el seam); `calendar.projection` → `tasks.repository` (solo lectura). Para que no haya ciclo de importación, `calendar/__init__.py` permanece vacío y `links.py` no importa `projection.py` ni a los servicios dueños. Cada servicio dueño invoca `purge_entity_links` en la **misma sesión** que usa para borrar la entidad: `get_db()` (`app/db/session.py`) hace commit/rollback único por request, por lo que la purga, el borrado y el `activity_event` se confirman o deshacen juntos.

**Integración con lo existente:**

- Router: registro en `app/main.py` junto a los existentes (`health`, `projects`, `tasks`, …), bajo `settings.api_v1_prefix`.
- Navegación: enlace `#/calendar` en `frontend/index.html` (junto a Hábitos) y rama en `route()` de `frontend/assets/js/app.js`.
- Zona horaria: reutiliza `app/core/clock.py` (`get_timezone`, `local_today`); nunca se confía al reloj del navegador.
- Widget: entrada `calendar_week` en `WIDGET_CATALOG` (`dashboard/service.py`) desde Stage 3; los defaults del catálogo se aplican sin migración de `widget_preferences` (patrón ADR-003).
- Exportación: alta de tablas nuevas en `app/modules/data_service.py::build_export` y bump de `EXPORT_FORMAT_VERSION` (**2 → 3 → 4 → 5** por etapa; secuencia y responsabilidad de implementación en §17, P2-11). El cambio de código ocurre **solo en la implementación de cada etapa**, no en CAL-002.

---

## 6. Modelo de datos y relaciones

### 6.1 Entidades y esquema (creado en `0007_calendar_core`, 2026-12-03)

#### `calendars` — calendario lógico (Stage 2)

| Campo | Tipo lógico | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4 (36 chars). En la fila sembrada: UUID fijo constante para tests/export. |
| `name` | TEXT | Obligatorio, no vacío tras trim. |
| `color` | TEXT | Hex `#RRGGBB`. Default `#3A9B8C` (token `--accent` de `vars.css`). |
| `kind` | TEXT | `local`, `ics`, `google` (+ reservados `caldav`, `microsoft`). Default `local`. **CHECK** en migración `0007`: `kind IN ('local','ics','google','caldav','microsoft')` (P1-1). |
| `is_visible` | BOOLEAN | Default `true`; filtra la proyección. |
| `is_read_only` | BOOLEAN | Default `false`; `true` para suscripciones ICS (Stage 4). |
| `created_at` / `updated_at` | TEXT | Instante UTC ISO 8601 con `Z` (formato canónico backend). |

La migración siembra **un calendario `Local`** con UUID fijo; todo evento creado en Stage 2 pertenece a él.

#### `calendar_events` — evento temporal propio (Stage 2)

| Campo | Tipo lógico | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `calendar_id` | TEXT | FK → `calendars.id`, `ON DELETE RESTRICT`. Index. |
| `title` | TEXT | Obligatorio, no vacío tras trim (max 200, coherente con `tasks.title`). |
| `description` | TEXT | Opcional, texto plano (tratado como texto, nunca HTML). Max 2000. |
| `location` | TEXT | Opcional. Max 200. |
| `all_day` | BOOLEAN | `true` = día completo. |
| `start_date` | TEXT | `YYYY-MM-DD` local, **solo si `all_day=true`**; NOT NULL condicional. |
| `end_date` | TEXT | `YYYY-MM-DD` local **inclusive**, solo si `all_day=true`. |
| `starts_at_utc` | TEXT | Instante UTC ISO 8601 canónico `YYYY-MM-DDTHH:MM:SSZ`, solo si `all_day=false`. |
| `ends_at_utc` | TEXT | Idem; estrictamente posterior a `starts_at_utc`. |
| `timezone` | TEXT | IANA del evento (para timed y recurrencia); default = zona del usuario al crear. |
| `rrule` | TEXT | Nullable. Subconjunto D3 (lógica desde Stage 3; columna creada en Stage 2 para evitar ALTER posterior). **En Stage 2 la columna existe pero el servicio rechaza cualquier regla enviada** (`400 Regla de recurrencia no soportada`): la API no puede expandirla y no debe perder la intención en silencio. El subconjunto solo se valida desde Stage 3 (P2-1). |
| `exdate` | TEXT | Nullable. JSON array de fechas locales `YYYY-MM-DD` excluidas (Stage 3). Como `rrule`: columna presente desde `0007`, lógica solo desde Stage 3 (P2-1). |
| `status` | TEXT | `confirmed` (default), `tentative`, `cancelled`. |
| `source_type` | TEXT | `local` (default), `ics`, `google` (+ reservados `caldav`, `microsoft`). **Ver C6.** Invariante: coincide con `calendars.kind` del calendario contenedor (validado en `service.py`). **CHECK** en migración `0007`: `source_type IN ('local','ics','google','caldav','microsoft')` (P1-1). |
| `import_warnings` | TEXT | Nullable (JSON array). Columna **agregada en la migración `0009`** vía `ALTER TABLE` (no existe en `0007`; P2-8). Solo eventos importados ICS/Google desde Stage 4; advierte de componentes no soportados (§13.2.3, catálogo de códigos en §13.2.5). |
| `created_at` / `updated_at` | TEXT | Instante UTC backend. |

**Identidad de eventos externos (A4, C12):** `calendar_events` **no** tiene columna `source_id`. La identidad remota vive únicamente en `calendar_external_refs` (Stage 4/5): `(source_id → calendar_sources.id, remote_uid, sequence, etag, content_hash)`, única por `(source_id, remote_uid)` y con FK a `calendar_events` `ON DELETE CASCADE`. `sequence` es **`INTEGER`** (numérico per RFC 5545: la comparación debe ser aritmética, no lexicográfica — P1-4); `content_hash` es **SHA-256 hex de 64 caracteres** del cuerpo VEVENT normalizado (P2-5). `source_type`/`event_source` expresan solo la procedencia; no son un mecanismo de identidad.

**Integridad de pares temporales** (CHECK en SQLite + revalidación en `schemas.py`):

- `all_day=1` → `start_date`/`end_date` NOT NULL y `starts_at_utc`/`ends_at_utc` NULL.
- `all_day=0` → `starts_at_utc`/`ends_at_utc` NOT NULL y `start_date`/`end_date` NULL.
- `end_date >= start_date`; `ends_at_utc > starts_at_utc` (la validación de orden se hace en servicio por legibilidad del error; el CHECK cubre presencia/ausencia).

**Índices:** `(calendar_id)`, `(starts_at_utc)`, `(ends_at_utc)`, `(start_date)`, `(end_date)`. (`tasks.due_date` ya está indexado; hábitos se calculan, no se consultan por fecha.)

#### `calendar_event_links` — vinculación a otros módulos (Stage 2)

| Campo | Tipo lógico | Regla |
|---|---|---|
| `event_id` | TEXT | Parte de PK; FK → `calendar_events.id`, `ON DELETE CASCADE`. |
| `entity_type` | TEXT | `task`, `project`, `habit` (CHECK). Parte de PK. |
| `entity_id` | TEXT | UUID de la entidad destino. Parte de PK. |
| `created_at` | TEXT | Instante UTC. |

- **Referencia polimórfica sin FK** a `tasks`/`projects`/`habits`: una FK múltiple no es posible y una tabla intermedia por tipo duplicaría estructura. La existencia se valida en `service.py` al crear/modificar.
- **Eliminación transaccional de referencias (A1, P5):** al borrar una entidad dueña, su servicio invoca `calendar.links.purge_entity_links` **en la misma transacción** antes de eliminar la fila (§5, §11). Así no pueden quedar referencias huérfanas por camino alguno; el filtrado defensivo en lectura queda solo como red de seguridad secundaria.
- **Índice:** `(entity_type, entity_id)` para búsquedas inversas ("eventos de esta tarea").

#### `calendar_occurrence_overrides` — excepciones de recurrencia (Stage 3, migración separada)

| Campo | Tipo lógico | Regla |
|---|---|---|
| `event_id` | TEXT | PK compuesta; FK → `calendar_events.id`, `ON DELETE CASCADE`. |
| `occurrence_date` | TEXT | `YYYY-MM-DD` **local, en la zona del evento**, de la fecha de inicio original de la ocurrencia. PK compuesta. |
| `is_cancelled` | BOOLEAN | `true` = la ocurrencia se omite. |
| `new_starts_at_utc` / `new_ends_at_utc` | TEXT | Nullable; nuevo rango (evento timed). |
| `new_start_date` / `new_end_date` | TEXT | Nullable; nuevo rango (evento all-day). **Extensión respecto del modelo v1** para poder mover ocurrencias de día completo. |
| `created_at` / `updated_at` | TEXT | Instante UTC. |

CHECK: la fila es o bien cancelación (`is_cancelled=1` y sin nuevos rangos) o bien movimiento (`is_cancelled=0` y al menos un campo nuevo presente).

**Cross-validación por tipo de evento (A3):** el CHECK de la fila no puede ver `calendar_events`, así que `service.py` valida además que el juego de campos nuevo coincida con el tipo del evento: `all_day=false` → `new_starts_at_utc`/`new_ends_at_utc` (y `new_*_date` deben ser `null`); `all_day=true` → `new_start_date`/`new_end_date` (y los campos UTC `null`). Juegos mezclados o de tipo opuesto → `400`.

### 6.2 Relaciones

```text
projects 1 ────────── N tasks                 (existente)
habits   1 ────────── N habit_entries         (existente)

calendars 1 ───────── N calendar_events       (RESTRICT)
calendar_events 1 ──── N calendar_event_links (CASCADE)
calendar_events 1 ──── N calendar_occurrence_overrides (CASCADE, Stage 3)

tasks    ◄── entity_id ── calendar_event_links ──► (sin FK: referencia polimórfica)
projects ◄── entity_id ── calendar_event_links ──►
habits   ◄── entity_id ── calendar_event_links ──►
```

Al eliminar una fila de `tasks`, `projects` o `habits`, el servicio dueño purga `calendar_event_links` en la misma transacción (§11), manteniendo la referencia polimórfica sin huérfanos.

### 6.3 Principio de no duplicación (aprobado)

- **Tareas:** se proyectan por `tasks.due_date`; jamás se copian a `calendar_events`. La proyección usa `item_type="task_due"`.
- **Hábitos:** se proyectan con `habits/scheduling.py::is_scheduled()` y `scheduled_days()`; jamás se copian. `item_type="habit_scheduled"`.
- **Eventos propios:** única fuente de verdad de citas, reuniones y bloques de trabajo.

### 6.4 Separación vencimiento vs bloque de trabajo (D1)

| Concepto | Fuente | Representación temporal | En la vista |
|---|---|---|---|
| Vencimiento de tarea | `tasks.due_date` (fecha local) | Sin hora ni duración | Marcador/badge en el día |
| Bloque de trabajo | `calendar_events` con `all_day=false` | Rango UTC + IANA + duración | Barra en la rejilla horaria |
| Día de hábito | `habits` + `is_scheduled` | Día entero, sin hora | Badge en el día |
| Evento de día completo | `calendar_events` con `all_day=true` | Fechas locales (fin inclusive) | Franja superior del día |

Un "bloque de trabajo asociado a una tarea" es un `calendar_event` timed con un `calendar_event_link` a `task`; el vencimiento de la tarea sigue siendo `due_date` y se proyecta aparte. Ambos pueden coexistir el mismo día sin conflicto (son ítems distintos de la proyección).

### 6.5 Migraciones (`0007` creada y verificada en DB temporal; `0008`/`0009` propuestas)

`0007_calendar_core` fue creada el 2026-12-03 (autorización del PO), verificada en base temporal y **aplicada en la base de Evolution** (única base con datos habilitada: `%LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db`). La base de **Mind no se toca**. Próximos números: `0008` (Stage 3) y `0009` (Stage 4). La numeración `0007` ya está en uso en `product/mind-core` (`0007_mind_canvas_edges`) con **ID de revisión distinto**: Alembic no tiene conflicto y no se renumera.

| Archivo propuesto | Stage | Contenido |
|---|---|---|
| `backend/migrations/versions/0007_calendar_core.py` | 2 | Tablas `calendars` (+ fila sembrada `Local` con UUID fijo) con `CHECK (kind IN ('local','ics','google','caldav','microsoft'))`, `calendar_events` (con columnas `rrule`/`exdate` ya presentes, NULL; `CHECK (source_type IN ('local','ics','google','caldav','microsoft'))` y CHECKs de pares temporales de §6.1), `calendar_event_links`; índices de §6.1. **CHECK constraints obligatorios** (P1-1): no basta la validación en `service.py`. |
| `backend/migrations/versions/0008_calendar_recurrence.py` | 3 | Tabla `calendar_occurrence_overrides`. |
| `backend/migrations/versions/0009_calendar_sources.py` | 4 | Tablas `calendar_sources` (provider **con `CHECK (provider IN ('ics','google','caldav','microsoft'))`**, account_ref/url, last_sync_at, is_enabled — P2-6) y `calendar_external_refs` (`calendar_event_id` ↔ `(source_id, remote_uid)` con `sequence` **`INTEGER`** (P1-4), `etag`, `content_hash` **SHA-256 hex 64 chars** (P2-5); única por `(source_id, remote_uid)`) + `ALTER TABLE calendar_events ADD COLUMN import_warnings` (P2-8; la columna **no** existe en `0007`) (A4/B4). |

Cada migración exige: aprobación explícita del PO, ejecución solo en base temporal (`LIFEOS_DATA_DIR`) antes de aplicarse a la base con datos, actualización de `DATABASE.md` en la misma tarea de implementación, y pruebas de migración desde base vacía y desde la versión previa. **Estado actual:** `0007` creada, verificada en base temporal y **aplicada en la base de Evolution** (2026-12-03, con `verify_migrations.py` cubriendo vacío → head y `0007 → 0006 → 0007`); `0008`/`0009` siguen sin crear. **Ninguna migración se ejecutó sobre la base de Mind.** **Integración con `product/mind-core`:** prevista la revisión de merge `0011_merge_calendar_mind` (`down_revision = ("0007_calendar_core", "0010_repair_mind_canvas_schema")`), sin crear todavía — reglas completas en `DATABASE.md` §10 (P8 P1-2).

---

## 7. Semántica temporal: fechas, horas, UTC e IANA

Convención central (coherente con `DATABASE.md` §3.2 y `app/core/clock.py`):

1. **Fechas de calendario local** (`due_date`, `start_date`/`end_date` de all-day, `occurrence_date`, `exdate`): `YYYY-MM-DD`, sin conversión UTC. Comparables lexicográficamente.
2. **Instantes** (`starts_at_utc`, `ends_at_utc`, `created_at`, …): UTC en formato **canónico fijo** `YYYY-MM-DDTHH:MM:SSZ` (20 chars, generado con `strftime` como `utc_now()`). El backend **normaliza** cualquier entrada (`+00:00`, con milisegundos) a este formato antes de persistir; al ser longitud fija, la comparación lexicográfica de strings equivale a la comparación cronológica (clave para las consultas por rango en SQLite).
3. **Zona del evento:** cada evento timed guarda `timezone` IANA. Es la zona en que se **expande la recurrencia** (hora de pared) y la referencia del evento; la UI muestra en la **zona del usuario** (`user_preferences.timezone`) usando `local_start`/`local_end` calculados en backend.
4. **Zona del usuario:** la define `get_timezone()`; si es inválida se usa `DEFAULT_TIMEZONE` sin sobrescribir la preferencia (comportamiento existente).
5. **DST:** manejado por `zoneinfo` (stdlib, con `tzdata` ya incluido en dependencias). **No se asume que `zoneinfo` aplica reglas de negocio**: las siguientes reglas se implementan y prueban explícitamente en `recurrence.py`/`service.py`:
   - Un evento conserva su instante UTC aunque cambie el horario de verano; su duración nominal puede diferir de la duración en tiempo real si cruza una transición.
   - **Detección de hora inexistente** (transición "adelante"): se construye la hora naive en la zona del evento con `fold=0` y `fold=1`; si las conversiones a UTC producen instantes distintos **y** el round-trip UTC → zona → hora de pared no devuelve la hora original, el instante no existe en la zona (p. ej. `02:30` en `America/Santiago` durante el salto a `03:00`).
   - **Detección de hora ambigua** (transición "atrás"): ambos `fold` producen instantes distintos **pero** ambos round-trips devuelven la misma hora de pared (p. ej. `01:30` en el regreso de horario).
   - **Política en hora inexistente:** se desplaza al **primer instante válido posterior conservando los minutos** (`02:30` → `03:30`), es decir, aplicando el offset posterior a la transición. La ocurrencia **nunca se descarta en silencio**.
   - **Política en hora ambigua:** se usa `fold=0` (el **primer offset**, la hora "temprana"), estable y determinista.
   - **Reporte al cliente:** cada ocurrencia expandida incluye `dst_adjustment` (`null` | `gap_forward` | `ambiguous_first`); la UI lo muestra como aviso en el detalle. El endpoint nunca devuelve la ocurrencia sin indicar que fue ajustada.
   - Las reglas se verifican con tests en zonas con DST real (`America/Santiago`, `Europe/Madrid`) y con `America/Argentina/Cordoba` (sin DST) como control, además de un evento que **cruza** la transición (conserva su instante UTC).
6. **Los timestamps se generan en backend**; el navegador nunca aporta `created_at`/`updated_at`.

### 7.1 Eventos de día completo (`all_day=true`)

- Fechas locales `start_date`/`end_date`; **`end_date` es inclusive** (1–3 de marzo ⇒ `2026-03-01` a `2026-03-03`).
- Sin campos UTC (evita corrimientos de zona). En la vista: franja superior.
- Recurrencia all-day (Stage 3): se expande por aritmética de fechas en la fecha local, sin `zoneinfo`.

### 7.2 Eventos con horario (`all_day=false`)

- `starts_at_utc < ends_at_utc` (validación de servicio, mensaje `400`).
- Duración = `ends_at_utc − starts_at_utc` (diferencia de instantes; estable ante DST).
- En la vista: barra posicionada por `local_start` y duración, en la columna/zona del usuario.

### 7.3 Límites de ventana de consulta

- `GET /calendar/range` exige `from`/`to` (`YYYY-MM-DD`), `from <= to`, ventana **≤ 366 días** (decisión aprobada); si no, `400`.
- Para recurrencias: se expande hasta `min(to, until)`; reglas sin fin se recortan en la ventana; `COUNT` se cuenta desde `DTSTART` (inclusivo).
- **Guardas anticonsulta costosa** (Stage 3, ver §12.4).

### 7.4 Consulta de solapamiento (esquema de filtro)

- **Timed:** convertir `from`/`to` a instantes UTC en la zona del usuario (`from_start_utc`, `to_end_utc`) y filtrar `starts_at_utc < to_end_utc AND ends_at_utc > from_start_utc` (solapamiento estricto; un evento que termina exactamente a medianoche del `from` no incluye).
- **All-day:** `start_date <= to AND end_date >= from` (fin inclusive).

### 7.5 Entrada de eventos con horario: alternativa `local_start`/`local_end` (P2-9)

`POST`/`PATCH` aceptan **dos juegos completos y mutuamente excluyentes** para eventos `all_day=false`:

| Juego | Campos | Reglas |
|---|---|---|
| **UTC (canónico)** | `starts_at_utc` + `ends_at_utc` | Instantes ISO 8601 terminados en `Z`. `timezone` opcional (se valida si llega; si falta, se mantiene la actual o el default al crear). |
| **Local (alternativa completa)** | `local_start` + `local_end` + **`timezone` obligatorio** | Hora de pared ISO 8601 con offset (`2026-12-15T11:00:00-03:00`) en la zona IANA indicada. El backend la **normaliza** a `starts_at_utc`/`ends_at_utc` con `zoneinfo` y persiste `timezone`. |

- **Rechazos → `400`:** juego local incompleto (falta `timezone` o falta uno de `local_start`/`local_end`); mezcla de juegos (UTC + algún campo local); `local_start`/`local_end` con offset contradictorio a `timezone` (se valida contra la zona: el offset enviado debe coincidir con alguno de los dos válidos de esa hora de pared). Mensajes: `Campos locales incompletos: se requiere local_start, local_end y timezone` / `Campos de fecha incompatibles con el tipo de evento` / `El offset de local_start/local_end no coincide con la zona indicada`.
- **DST (reglas ya aprobadas, §7):** en hora inexistente (gap) se desplaza al primer instante válido posterior conservando minutos (`gap_forward`); en hora ambigua se usa el primer offset (`fold=0`, `ambiguous_first`). La **política la aplica siempre el backend**; `dst_adjustment` informa el ajuste aplicado y **en Stage 2 vale siempre `null`** (se informa por ocurrencia desde Stage 3, §18: `0007` no tiene columna que lo persista).
- **All-day no usa esta alternativa:** `start_date`/`end_date` son fechas puras sin zona.
- El frontend envía hora de pared + zona del usuario; **ningún escenario asume conversión en cliente** (riesgo R10, §19.1). En la implementación, el cliente **serializa** el offset de la hora de pared (exigido por el contrato) iterando hasta punto fijo, de modo que el offset enviado siempre es uno de los válidos para esa hora en esa zona; el **instante final y la política DST los decide el backend**. Para `PATCH`, las mismas reglas de §14 aplican sobre el estado final.

---

## 8. Diseño de la proyección unificada (`projection.py`)

**Entrada:** `from`, `to`, filtros opcionales. **Salida:** lista ordenada de ítems heterogéneos (contrato completo en `API_CONTRACTS.md` §2).

**Algoritmo:**

1. Validar ventana (≤ 366 días) → `400` si falla.
2. **Eventos:** `repository` consulta `calendar_events` de calendarios visibles con el filtro de §7.4. (Stage 3: antes de devolver, `recurrence.py` expande cada `rrule` dentro de la ventana y aplica `exdate` + overrides; una ocurrencia cancelada se omite y una movida usa sus nuevos campos.)
3. **Tareas:** leer `tasks` con `due_date` entre `from` y `to` (ambos inclusive), cualquier `status`; el ítem incluye `status` para que la UI atenúe las completadas. Fuente: `TaskRepository` (consulta existente por rango; no se agrega persistencia).
4. **Hábitos:** para cada hábito `active`, calcular `scheduled_days(habit, from, to)` con `habits/scheduling.py` y cruzar con `habit_entries` del rango para `entry_status`/`entry_value`. Hábitos `paused`/`archived` no se proyectan.
5. **Vínculos:** resolver `calendar_event_links` → títulos (`title` de la entidad); los vínculos cuya entidad ya no exista se **omiten del ítem** por la purga transaccional (§11); si aun así quedara alguno, se omite como red de seguridad secundaria.
6. **Combinar, ordenar** (fecha local → all-day primero → hora de inicio → `item_type` → título) y devolver con `range` eco y `warnings[]` (expansiones truncadas por guardas, §12.4).
7. **Nombres de campos (C6/A4):** el tipo de ítem sale como `item_type` (`calendar_event` | `task_due` | `habit_scheduled`) y la procedencia del evento como `event_source` (`local` | `ics` | `google` | `null` para los derivados). No se usa `source_type` en la respuesta.

**Propiedades:**

- **Solo lectura:** el calendario nunca escribe en `tasks` ni `habits`; las acciones sobre esos ítems delegan a sus endpoints (`href` en el ítem aplica a la vista dueña).
- **Sin duplicación:** nada de lo devuelto está materializado en tablas del calendario salvo los eventos propios.
- **Rendimiento:** una consulta por fuente + expansión acotada; presupuesto < 100 ms para un mes con 1.000 eventos sintéticos (criterio de aceptación de Stage 3). Sin consultas N+1: los vínculos y los entries se cargan por lote.

---

## 9. Contratos de API

La especificación completa (endpoints, ejemplos request/response, validaciones, códigos de error, eventos de actividad) está en **`docs/factory/work/CAL-002/API_CONTRACTS.md`** — entregable independiente para no duplicar documentación. Resumen de superficie:

- **Stage 2:** `GET /calendar/range`, `GET|POST /calendar/events`, `GET|PATCH|DELETE /calendar/events/{id}`, `GET /calendar/calendars`.
- **Stage 3:** `POST /calendar/events/{id}/occurrences/{date}/cancel|move`.
- **Stage 4/5 (contrato previo, no implementable hasta requisitos+seguridad):** gestión de calendarios, `POST /calendar/sources/ics`, `POST /calendar/sources/{id}/refresh`, `POST /calendar/sources/google/auth` y **`GET /calendar/sources/google/callback`** (A5, §13.3).

---

## 10. Diseño funcional de vistas (día, semana, mes)

Rutas de hash: `#/calendar` (mes, por defecto), `#/calendar/day`, `#/calendar/week`, `#/calendar/month`. Sin vista agenda (C1).

### 10.1 Vista día

- **Desktop (1440px):** rejilla horaria 00:00–23:59 en incrementos de 30 min; eventos timed posicionados por `local_start` y duración; all-day en franja superior; badges de vencimientos (`task_due`) y hábitos (`habit_scheduled`) en la cabecera del día.
- **Tablet (768px):** misma estructura, columnas más angostas.
- **Móvil (390px):** lista vertical por hora (sin rejilla completa); detalle con tap.

### 10.2 Vista semana

- **Desktop:** 7 columnas lunes–domingo con la misma rejilla horaria; all-day en fila superior; timed en su columna y franja.
- **Tablet:** columnas angostas; scroll horizontal si hace falta.
- **Móvil:** un día a la vez con navegación lateral (decisión de detalle de UX en Stage 2, dentro del alcance aprobado).

### 10.3 Vista mes

- **Desktop:** rejilla 7×6; por día: número, hasta 3 badges de eventos con "+N más", marcador de vencimientos, indicadores de hábitos.
- **Tablet:** rejilla compacta, badges truncados.
- **Móvil:** lista de días con conteos; tap → vista día.

### 10.4 Estados, navegación y accesibilidad

- Estados: carga (spinner), vacío ("Sin eventos en este período"), error (mensaje + reintento), éxito (toasts CRUD).
- Accesibilidad: contraste WCAG AA (tokens de `vars.css`), foco visible, navegación por teclado (flechas cambian período), ARIA en celdas y eventos, targets táctiles ≥ 44px en móvil.
- **Creación de eventos en Stage 2:** por click en la rejilla / botón "Nuevo evento" con formulario (all-day o con hora). Drag & drop de existentes no es criterio de Stage 2 (simplificación documentada en C3); puede agregarse después sin cambiar contratos.

### 10.5 Widget `calendar_week` (Stage 3)

- Entrada en `WIDGET_CATALOG`: `widget_id="calendar_week"`, `default_visible=true`, `default_position=5`, `default_column_span=6`, `default_row_span=1` (misma fila que `habits_week`, posición 4).
- Muestra la semana actual vía `GET /calendar/range` con el rango lunes–domingo.
- Sin migración de `widget_preferences`: los defaults se aplican cuando no hay fila guardada (patrón ADR-003); el backend ya valida `column_span` 2–6 y `row_span` 1–3.
- Vistas contextuales (no bloqueadas por `#/calendar`): enlaces desde Home (el widget), detalle de tarea/proyecto/hábito hacia `#/calendar` con fecha preseleccionada, en Stage 2 como enlace simple.

---

## 11. Vinculación con tareas, proyectos y hábitos

- **Alta:** `POST/PATCH /calendar/events` acepta `links: [{entity_type, entity_id}]`; el servicio valida tipo (3 valores) y existencia de la entidad (`400` si falta). Se resuelven en la respuesta con `title`.
- **Visualización:** en el detalle del evento y en los ítems de `/range` (`links[]`); la UI ofrece salto a la entidad (`href` de la vista dueña).
- **Borrado de la entidad destino (A1, P5 aprobada):** sin FK, por diseño. Mecanismo explícito y transaccional:

  1. **Quién ejecuta:** cada servicio dueño —`TaskService.delete`, `ProjectService.delete`, `HabitService.delete`— llama `calendar.links.purge_entity_links(db, entity_type, entity_id)` **antes** de eliminar la fila, en la misma sesión.
  2. **Cómo se garantiza la integridad:** `get_db()` (`app/db/session.py`) es la frontera transaccional de la request: commit al finalizar la ruta y rollback si algo falla. Por lo tanto la purga, el borrado de la entidad y el `activity_event` se confirman o deshacen **atómicamente**; no puede quedar una entidad borrada con sus vínculos, ni los vínculos borrados sin la entidad.
  3. **Sin dependencias circulares:** la dependencia es unidireccional `tasks/projects/habits → calendar.links`. `links.py` no importa a los módulos dueños ni a `projection.py`, y `calendar/__init__.py` permanece vacío. `calendar.projection → tasks.repository` es de solo lectura y no crea ciclo.
  4. **Al borrar el evento**, sus vínculos se borran en la misma transacción (`CASCADE` hacia `calendar_event_links`).
  5. **Red de seguridad secundaria:** al **leer**, los vínculos a entidades inexistentes (si alguna vez los hubiera) se omiten del ítem; no se muestra un enlace roto. Esta filtración **no sustituye** a la purga.
  6. **Pruebas (§16):** borrar tarea/proyecto/hábito con vínculos ⇒ 0 filas en `calendar_event_links`; rollback de la transacción ⇒ los vínculos permanecen; borrar evento ⇒ sus vínculos desaparecen; borrar proyecto con tareas y hábito con registros ⇒ sigue restringido (sin purga necesaria).
- **El calendario nunca muta** tareas ni hábitos: completar una tarea desde el calendario se hace `POST /tasks/{id}/complete` (endpoint existente), no desde el módulo calendario.

---

## 12. Diseño de recurrencias (Stage 3, D3)

### 12.1 Subconjunto soportado

| Parte | Valores | Notas |
|---|---|---|
| `FREQ` | `DAILY`, `WEEKLY`, `MONTHLY`, `YEARLY` | Obligatoria. |
| `INTERVAL` | entero ≥ 1 | Default 1. |
| `BYDAY` | lista `MO,TU,WE,TH,FR,SA,SU` | **Solo con `WEEKLY`** (relativa a la semana de `DTSTART`). |
| `BYMONTHDAY` | 1–31 y negativos (−1 = último día) | **Solo con `MONTHLY`**; días inexistentes en un mes se **omiten** (p. ej. 31 en abril). |
| `COUNT` | entero ≥ 1 | Incluye `DTSTART`. Máximo 10.000 (rechazo `400` al guardar). |
| `UNTIL` | fecha `YYYY-MM-DD` o instante UTC | Inclusivo. **Exclusivo con `COUNT`** (rechazo `400` si ambos). |

**`YEARLY`:** aniversario del `DTSTART` (mes/día) cada `INTERVAL` años; 29 de febrero se omite en años no bisiestos. **Sin `BY*` en YEARLY.**

**Fuera de subconjunto (rechazo `400` con motivo claro):** `BYSETPOS`, `BYYEARDAY`, `BYWEEKNO`, `BYHOUR`, `BYMINUTE`, `BYSECOND`, `EXRULE`, `WKST` con efecto distinto del default, y `rdate` (C8). Ampliar exige justificación y decisión del PO (D3).

### 12.2 Parseo y expansión (`recurrence.py`, stdlib)

- Parser propio de `clave=valor;…` sobre el subconjunto; sin dependencias externas (`dateutil`/`icalendar` no se usan en el núcleo).
- **Expansión en la zona del evento** (hora de pared): generar ocurrencias locales desde `DTSTART` y convertir cada una a UTC con `zoneinfo` (reglas DST de §7). All-day: aritmética de fechas pura.
- **Salto eficiente a la ventana (B1):** no se itera desde `DTSTART` hasta la ventana. Se calcula directamente el primer período que intersecta el rango, en aritmética de fechas de la zona del evento:
  - `DAILY`: `k = max(0, (from − DTSTART).days // INTERVAL)`; candidato = `DTSTART + k·INTERVAL días`; si queda antes de `from`, avanza un período más.
  - `WEEKLY`: semanas relativas a la semana de `DTSTART` (inicio lunes, `WKST` default `MO`); salta `weeks_between // INTERVAL` semanas completas y emite solo los `BYDAY` (o el día de `DTSTART`) dentro de la ventana.
  - `MONTHLY`: salta `month_delta // INTERVAL` meses; resuelve `BYMONTHDAY` positivo/negativo por mes y **omite** días inexistentes (p. ej. 31 en abril).
  - `YEARLY`: salta `year_delta // INTERVAL` años; aniversario; 29 de febrero se omite en años no bisiestos.
- **Semántica COUNT/EXDATE (P1-6, RFC 5545 §3.8.5.2):** el orden es **primero generar, después excluir**. `COUNT` limita las **ocurrencias generadas por la `RRULE` desde `DTSTART`** (inclusivo), **sin considerar `exdate`**: `exdate` se aplica **después** sobre ese conjunto y **nunca reduce ni amplía** el presupuesto de `COUNT` (p. ej. `DAILY COUNT=5` genera 5 ocurrencias aunque `exdate` remueva algunas de ellas). `UNTIL` es inclusivo y, como `COUNT`, limita la generación (exclusivo con `COUNT`). `exdate` excluye por fecha local de inicio; `overrides` se aplican en último lugar (cancelar omite; mover reemplaza rango).
- **Algoritmo de salto con `COUNT` (corrección P1-6):** para reglas con `COUNT` se calcula el **offset** iterando por **períodos** (días/semanas/meses/años) desde `DTSTART` hasta el período de la ventana —nunca por ocurrencias individuales—, acumulando **solo ocurrencias generadas** por período **sin filtrar `exdate`** (el filtrado ocurre después, al emitir). La iteración se detiene al alcanzar el límite de `COUNT` o el período de la ventana, lo que ocurra primero; si el presupuesto de `COUNT` se agota antes de la ventana, la serie no produce ocurrencias en el rango (sin error). Nunca se salta directamente a un período sin consumir el presupuesto previo: la ventana puede quedar vacía pero nunca aparecen ocurrencias de más.
- **`DTSTART` es la primera ocurrencia** aunque la regla teóricamente no lo incluya (convención RFC 5545); las ocurrencias anteriores a `DTSTART` se descartan.

### 12.3 Excepciones y exclusiones

- **Exclusión masiva:** columna `exdate` (JSON de fechas locales).
- **Excepción individual:** fila en `calendar_occurrence_overrides` — cancelar (`is_cancelled`) o mover (nuevos campos; para all-day usa `new_start_date`/`new_end_date`, ver §6.1). Endpoints idempotentes (`API_CONTRACTS.md` §7).
- La expansión verifica `exdate` y overrides antes de devolver cada ocurrencia; nunca se materializa nada.

### 12.4 Límites y prevención de consultas costosas

- Ventana de consulta ≤ 366 días (validado en el endpoint).
- **Guarda de materialización:** máximo **10.000 ocurrencias emitidas por evento dentro de la ventana** de la consulta. Al alcanzarla se trunca el resultado de ese evento, se registra en logging local **y** se agrega una entrada a `warnings[]` de la respuesta (`{event_id, reason: "recurrence_truncated"}`); nunca se trunca en silencio ni se falla la consulta.
- **Guarda de períodos:** máximo **100.000 períodos recorridos** al calcular el offset de `COUNT` (iteración por días/semanas/meses/años, §12.2). Protege de `COUNT`/series patológicas; no penaliza recurrencias históricas válidas (una serie diaria de 20 años son 7.300 períodos y, para reglas sin `COUNT`, el salto es O(1) sin iteración).
- **Recurrencias históricas (B1):** el salto directo a la ventana permite consultar series antiguas (desde 2010) sin truncar; el límite de 10.000 solo aplica a ocurrencias materializadas dentro de la ventana (≤ 366 por evento al día).
- `COUNT > 10.000` se rechaza al guardar (`400`).
- Reglas sin `COUNT` ni `UNTIL` se recortan en `to`; no se generan ocurrencias fuera de la ventana.
- Presupuesto: < 100 ms para `/range` de un mes con 1.000 eventos sintéticos (criterio de Stage 3).

---

## 13. Puertos y adaptadores: ICS y Google Calendar (D2)

### 13.1 Contrato `ports.py` (diseño; sin código hasta autorización)

```python
# Contrato propuesto — NO implementado (Stage 4/5)
class SourceCapabilities(NamedTuple):
    read: bool            # ICS: True · Google: True
    write: bool           # ICS: False (solo lectura) · Google: False (P3, solo lectura)
    recurrence: bool      # ambos: True
    auth: str             # "none" | "oauth2"

class RemoteEvent(NamedTuple):
    remote_uid: str; sequence: str | None; etag: str | None
    payload: dict         # campos normalizados (title, all_day, start/end, rrule, exdate…)

class CalendarSource(Protocol):
    capabilities: SourceCapabilities
    def fetch(self, since: str | None) -> list[RemoteEvent]: ...
    def refresh(self, source_id: str) -> RefreshStats: ...   # imported/updated/removed/errors/warnings
```

- El núcleo (`service.py`/`projection.py`) **no importa adaptadores**: se cargan solo si existe una fuente configurada (Stage 4+). `ports.py` define tipos, no red.
- `RemoteEvent` normaliza el remoto a la misma semántica temporal local (UTC canónico + fechas locales), de modo que el módulo de eventos no distingue proveniencia salvo por `event_source`/`external_refs`.

### 13.2 Adaptador ICS (Stage 4 — importación de solo lectura)

- **Transporte:** `GET` del feed con `httpx` (ya está como dependencia; ver P1 sobre dependencias) o `urllib` stdlib — decisión al aprobar el Stage 4.
- **Parseo:** dependencia `icalendar` **requiere aprobación explícita (P1, pendiente)**; alternativa sin dependencia: parser mínimo de VEVENT para el subconjunto de campos usados (más riesgo de casos borde con feeds reales).

#### 13.2.1 Controles SSRF (B3)

La URL del feed es entrada del usuario y el contenido remoto es **no confiable**. Controles obligatorios en la descarga:

| Control | Regla |
|---|---|
| Esquemas | Solo `http` y `https`. `file:`, `ftp:`, `gopher:`, `data:` y demás → rechazo `400` |
| Redirecciones | **Sin seguimiento por defecto** (`follow_redirects=False`); si se habilita, máximo 3 saltos revalidando esquema e IP en cada hop |
| Resolución DNS | Resolver con `socket.getaddrinfo` y validar **todas** las direcciones devueltas |
| IPs bloqueadas | Loopback, privadas (10/8, 172.16/12, 192.168/16), link-local (169.254/16, incl. metadatos cloud `169.254.169.254`), reservadas, multicast, unspecified, IPv4-mapped IPv6, `::1` — vía `ipaddress` stdlib |
| Servicios internos | Cualquier host que resuelva a rangos privados queda bloqueado, incluidos nombres internos |
| DNS rebinding | **Pinar la IP validada**: una vez validada, la conexión se abre contra esa IP (transporte propio con `Host`/SNI originales); no se vuelve a resolver entre validación y conexión |
| Límites | Timeout de conexión 5 s y de lectura 15 s; tamaño máximo de cuerpo 5 MB; máximo 10.000 eventos por feed; contenido cortado → `400` sin escritura |
| Seguridad | La URL se trata como **secreto**: no aparece en logs ni en `activity_events` (suele llevar tokens en la query). El contenido del feed no se ejecuta ni se renderiza como HTML |

#### 13.2.2 Mapeo y dedupe

- `VEVENT` → evento con `event_source="ics"` (invariante con `calendars.kind`), `calendar` de la suscripción, `is_read_only=true` en el calendario.
- `UID`+`SEQUENCE` → dedupe vía `calendar_external_refs` (única por `(source_id, remote_uid)`); `SEQUENCE` mayor reemplaza; `STATUS:CANCELLED` elimina o cancela localmente. `EXDATE` → columna `exdate`.
- **No se promete compatibilidad total con ICS:** solo el subconjunto documentado (§12.1 + `EXDATE`).

#### 13.2.3 Componentes externos no soportados (B4)

| Caso en el feed | Política |
|---|---|
| `RRULE` con partes fuera del subconjunto (`BYSETPOS`, `BYWEEKNO`, `EXRULE`, `BYHOUR`…) | **Importar solo `DTSTART` como evento simple** (sin recurrencia), registrar `import_warnings=["unsupported_rrule:…"]` y mostrar badge en la UI; el resto del feed continúa |
| `RECURRENCE-ID` (overrides externos) | No soportado en Stage 4: **omitir el componente** con warning, sin romper la serie base |
| `TZID` IANA conocido por `zoneinfo` | Usar esa zona |
| `VTIMEZONE`/`TZID` desconocido | **Omitir el evento** con warning. **Nunca reinterpretar la hora como UTC** |
| Componente inválido (sin `UID`/`DTSTART`, fechas ilegibles, `UNTIL`+`COUNT`) | **Omitir el evento**, contar error y continuar con el feed |
| `RDATE` | No soportado (C8): omitir con warning |
| Feed entero ilegible | `400` "feed inválido", **sin escritura parcial** (se descarga y parsea antes de persistir) |

Las advertencias se persisten en `calendar_events.import_warnings` (migración `0009`) y el refresh devuelve `warnings[]` además de `imported/updated/removed/errors`.

**Definición `errors` vs `warnings[]` (P2-7):**

- **`errors`** = **fallo que impide procesar el evento**: feed ilegible (todo o nada), componente inválido sin `UID`/`DTSTART` o fechas ilegibles. El evento **no se importa** ni se persiste; se cuenta y el resto del feed continúa.
- **`warnings[]`** = **evento procesado con limitaciones**: se importó (o se emitió en `/range`) pero con componentes omitidos o simplificados (`unsupported_rrule`, `unsupported_recurrence_id`, `unsupported_rdate`, `unknown_tzid`, truncado por guardas). Cada entrada lleva `{code, detail?, event_id?}` según el caso (catálogo §13.2.5).
- Un mismo refresh puede tener ambos: `errors` cuenta eventos perdidos; `warnings[]` describe eventos presentes con degradación o omitidos por política de warning. Los códigos que no tienen fila donde persistirse se reportan en el refresh: `unknown_tzid` en `warnings[]` (política de §13.2.3) e `invalid_component` en `errors` (§13.2.3).

#### 13.2.4 Solo lectura y almacenamiento

- **Solo lectura:** nunca `PUT`/`POST` remoto. Refresco **manual** (botón); sin planificador residente (restricción de arquitectura).
- **Almacenamiento:** el feed se refleja en `calendar_events`/`calendar_external_refs` como copia local consultable por la proyección normal (los ítems de ICS aparecen en `/range` como `calendar_event` con `event_source="ics"`; la UI los muestra como solo-lectura).

#### 13.2.5 Catálogo de códigos de `import_warnings` (P2-2)

`import_warnings` es un JSON array de **códigos con prefijo** (`"<código>:<detalle>"` o `"<código>"`). Este catálogo es **cerrado**: la UI mapea cada código a un mensaje localizado; un código desconocido se muestra genérico (nunca se rompe la lectura). Nuevos códigos exigen actualizar este catálogo y la UI en la misma tarea.

| Código | Detalle | Origen | Significado |
|---|---|---|---|
| `unsupported_rrule` | parte fuera del subconjunto (`BYSETPOS`, `BYWEEKNO`, `EXRULE`…) | §13.2.3 | El evento se importó **solo con `DTSTART`** (sin recurrencia) |
| `unsupported_recurrence_id` | — | §13.2.3 | Componente `RECURRENCE-ID` omitido; la serie base se conserva |
| `unsupported_rdate` | — | §13.2.3 | Componente `RDATE` omitido (C8) |
| `unknown_tzid` | zona IANA desconocida | §13.2.3 | **El evento entero se omitió** (nunca se reinterpreta como UTC) |
| `invalid_component` | motivo (`sin UID`, `DTSTART ilegible`, `UNTIL+COUNT`) | §13.2.3 | Componente inválido omitido (además cuenta en `errors` del refresh) |

- **Persistencia:** solo en eventos que **sí se importaron** con limitaciones (`unsupported_rrule`, `unsupported_recurrence_id`, `unsupported_rdate`); los códigos de evento omitido no tienen fila donde persistirse: `unknown_tzid` se reporta en `warnings[]` del refresh y `invalid_component` cuenta en `errors` (políticas §13.2.3, P2-7).
- **Ejemplo:** `["unsupported_rrule:BYSETPOS"]` → el evento existe, la UI muestra badge "recurrencia simplificada".

### 13.3 Adaptador Google Calendar (Stage 5 — bloqueado)

- **Alcance (P3, aprobada):** **solo lectura** (`calendar.events.readonly`). No se habilita escritura hacia Google en esta etapa; `SourceCapabilities.write=False`. Los puertos conservan interfaces extensibles para una futura sincronización bidireccional, que **no está aprobada** ni diseñada (los conflictos solo se diseñarían si el PO la aprueba explícitamente).
- **Auth:** OAuth2 PKCE con `redirect_uri` **fija pre-registrada** en Google Cloud Console: `http://127.0.0.1:8000/api/v1/calendar/sources/google/callback` (P1-5). El servidor **debe escuchar en `127.0.0.1:8000`** para que la URI registrada coincida; no se usan puertos dinámicos. `state` anti-CSRF de un solo uso.

#### 13.3.1 Flujo y callback (A5 — definido para la etapa, no implementado)

1. **Inicio:** `POST /calendar/sources/google/auth` genera `code_verifier` + `challenge` (PKCE), registra un `state` de **un solo uso con TTL de 10 minutos** ligado a ese flujo, y devuelve `{"authorize_url", "state"}`.
2. **Callback:** `GET /api/v1/calendar/sources/google/callback?code=...&state=...` (o `?error=access_denied&state=...`).
3. **Validación de `state`:** se verifica firma/frescura y unicidad (se consume al usarlo). Inválido o expirado → `400` con página HTML "Estado OAuth inválido". `error=access_denied` → redirección de denegación.
4. **Intercambio del código:** el backend llama al token endpoint de Google con `code`, `redirect_uri` **fija pre-registrada** `http://127.0.0.1:8000/api/v1/calendar/sources/google/callback` (P1-5), `client_id`/`client_secret` (de Phase 14) y `code_verifier`. El navegador nunca ve tokens.
5. **Persistencia segura:** access/refresh token cifrados en reposo (mecanismo Phase 14, P4), nunca en logs, ni en `activity_events`, ni en exportación JSON en claro. Se crea/actualiza la fila `calendar_sources` (`kind=google`, `is_enabled`) y `calendar_external_refs`.
6. **Éxito:** `302` a `http://127.0.0.1:8000/#/calendar?source=connected`; si la petición viene con `Accept: application/json`, `200` JSON en lugar de redirección.
7. **Errores:** `400` con página HTML `Estado OAuth inválido` (state inválido/expirado/reutilizado) · `302 ?source=denied` (usuario rechazó) · `502` con mensaje genérico (fallo del intercambio de token: Google no responde o devuelve error). Sin códigos de error semánticos, consistente con §14. Nunca se reflejan `code`, tokens ni `error_description` en la URL ni en logs.

#### 13.3.2 Restricciones hasta Phase 14 (P4)

- Sin almacenamiento de secretos: la infraestructura de claves/cifrado existe recién en Phase 14.
- Hasta entonces el Stage 5 permanece **bloqueado**: no se implementa OAuth, no se guardan tokens, no se crea el callback.
- **Bloqueos previos acumulados:** P2 (`REQUIREMENTS.md` actualizado) + Phase 14 (modelo de amenazas y almacenamiento de secretos aprobados).
- **No webhooks** (loopback no es alcanzable): solo refresco manual o al abrir el calendario (polling bajo demanda), sin proceso residente.

### 13.4 Descartado para sync: `calendar_sync_runs` (C9)

El historial de refrescos usa `activity_events` con `event_type="calendar_source.refreshed"` y metadata `{imported, updated, removed, errors, warnings}`. Sin tabla nueva.

---

## 14. Manejo de errores, validaciones y conflictos

- **Forma:** `{"detail": "mensaje en español"}` vía `HTTPException`, idéntico a `habits.py`/`dashboard.py`. Sin sistema de códigos semánticos nuevo.
- **Códigos:** `400` regla de negocio (rangos, recurrencia, vínculos, zona, presencia condicional en PATCH, juego local incompleto/mezclado de §7.5, `state` OAuth inválido); `404` entidad inexistente; `409` integridad (calendario con eventos, fuente deshabilitada); `422` validación Pydantic; **`502`** solo Stage 5 (fallo del intercambio OAuth, §13.3.1). **Excepción al envoltorio:** el callback OAuth (§13.3.1) responde con redirecciones `302` o una página HTML de error, no con `{"detail"}` — el navegador es el destinatario.
- **Validación en dos capas:** `schemas.py` (tipos, trim, longitudes; en POST también la presencia condicional por `all_day`) y `service.py` (orden de fechas, existencia de entidades, subconjunto RRULE, ventana).
- **Semántica de PATCH (A2):** actualización parcial validada sobre el **estado final completo**:
  1. `estado_final = recurso_persistido ← campos_recibidos` (los campos ausentes conservan el valor actual; `null` explícito limpia `description`/`location`; `links` se reemplaza como conjunto, `[]` lo vacía).
  2. Se ejecutan **todas** las validaciones sobre `estado_final`, no sobre el payload parcial.
  3. **Cambio de `all_day`:** el juego de campos debe ser completo y del tipo destino — `true` exige `start_date`/`end_date` (y el servidor anula `starts_at_utc`/`ends_at_utc`); `false` exige `starts_at_utc`/`ends_at_utc` (y anula `start_date`/`end_date`). Enviar ambos pares → `400 Campos de fecha incompatibles con el tipo de evento`. Al validar sobre el estado final, un PATCH que solo cambia `title` en un evento all-day no exige campos UTC. **`timezone` al cambiar de tipo (P1-2):** al pasar a `all_day=true` el servidor **descarta** `timezone` (no se persiste con fechas locales); al pasar a `all_day=false` si el payload no trae `timezone`, el servidor la fija en **`get_timezone(db)`** (zona del usuario). Enviar `timezone` explícita en un `PATCH` que no cambia `all_day` se valida y persiste normalmente.
  4. **Bloqueo de cambio de `timezone` con overrides (P1-3):** si el evento tiene filas en `calendar_occurrence_overrides`, un `PATCH` que **cambie** `timezone` → `400 No se puede cambiar la zona: el evento tiene ocurrencias modificadas` (la `occurrence_date` de cada override está anclada a la zona original; cambiarla reinterpretería las claves). Si `timezone` llega con el mismo valor actual, se acepta como no-op. Cancelar/mover todas las overrides no desbloquea retroactivamente: el bloqueo aplica mientras exista al menos una fila.
  5. **Errores de presencia condicional en PATCH → `400`** (no `422`): el modelo parcial de Pydantic no puede exigirlos, así que `service.py` los emite con mensaje legible (p. ej. `Faltan campos de inicio y fin para un evento con horario`). El `422` queda para tipos/campos mal formados.
  6. PATCH vacío → `200` con el recurso actual y **sin** evento de actividad. El resto registra `calendar_event.updated` con los campos cambiados.
- **Conflictos:**
  - Escritura a calendario `is_read_only` → `409`.
  - Borrar calendario con eventos → `409` (FK `RESTRICT`).
  - Overrides idempotentes (repetir cancel/move = mismo estado).
  - Concurrencia: sin bloqueo optimista; última escritura gana (consistente con la API actual; un solo usuario en loopback).
  - Borrado en cascada: evento → links + overrides en la misma transacción.
- **Atomicidad:** todo cambio de dominio + `record_event` en la **misma transacción** (patrón `app/db/activity.py`); un fallo posterior revierte ambos.
- **Metadata de `activity_events` (P2-10):** `entity_type="calendar_event"` (o `calendar_source` en Stage 4+); por `event_type`: `calendar_event.created` → `{all_day, has_links}`; `calendar_event.updated` → `{changed_fields: [...]}`; `calendar_event.deleted` → `{}`; `calendar_occurrence.cancelled`/`moved` → `{occurrence_date}`; `calendar_source.refreshed` → `{imported, updated, removed, errors, warnings}` (§13.4). **Nunca** `description`, `location` ni contenido de notas (regla `activity_events`). Tabla completa en `API_CONTRACTS.md` §10.

---

## 15. Seguridad y tratamiento futuro de credenciales

- **Stage 2–3:** sin nueva superficie de red (solo loopback, ya existente). `description`/`location` son texto plano (regla "las notas son texto": sin render HTML/JS). Sin datos sensibles en `activity_events`. Validación de entrada en backend (no se confía al cliente).
- **Stage 4 (ICS):** salida HTTPS hacia el feed → consideraciones `SECURITY.md`/SSRF: solo `http`/`https` (prohibido `file:`), límite de tiempo y de tamaño de respuesta, sin seguimiento de redirecciones a esquemas no permitidos, URL del feed tratada como **secreto** (no se registra en logs ni en `activity_events`; los feeds suelen llevar tokens en la query). Contenido remoto **no confiable**: parseado estricto, sin ejecución ni render del contenido del feed.
- **Stage 5 (Google):** OAuth2 PKCE + `state`; tokens cifrados en reposo (diseño Phase 14, P4); scopes mínimos; sin webhooks; sin telemetría. La exportación JSON **excluye** campos de credenciales; el backup SQLite (copia de archivo) contendrá tokens cifrados — consecuencia documentada que Phase 14 debe resolver (clave fuera del archivo de base).
- **Ninguna credencial ni secreto** se versiona; sin transmisión externa salvo los hosts explícitos de ICS/Google cuando el usuario los habilite.
- **Google hasta Phase 14 (P4):** sin OAuth, sin tokens y sin callback mientras no exista la infraestructura de secretos; ver restricciones en §13.3.2.
- Los Stage 4 y 5 exigen **revisión de seguridad previa** (checklist de ADR-004) además de la aprobación del PO.

---

## 16. Estrategia de pruebas

**Regla general:** nunca usar la base personal; `LIFEOS_DATA_DIR` temporal (AGENTS.md). Sin dependencias nuevas de testing.

| Nivel | Cubre | Ejemplos concretos |
|---|---|---|
| **Unitarias** (`recurrence.py`, `projection.py`, `schemas.py`) | Parseo y expansión RRULE; salto a ventana; conversión temporal; validaciones; orden de la proyección | Freqs × INTERVAL; BYDAY semanal; BYMONTHDAY negativo y omisión de días inexistentes; COUNT vs UNTIL exclusivos; UNTIL inclusivo; exdate; **caso RFC 5545 P1-6**: `DTSTART 2026-01-01 DAILY COUNT=5` + `EXDATE 2026-01-03` ⇒ genera 5 (1–5 enero) y emite **4** (1,2,4,5): `exdate` no reduce el presupuesto de `COUNT`; **salto directo histórico**: DAILY desde 2010 (con y sin COUNT), WEEKLY `BYDAY` desde 2015, MONTHLY día 31 desde 2010 cruzando febrero, YEARLY 29-feb, UNTIL anterior a la ventana; offset de COUNT por períodos **sin filtrar exdate**; ventana posterior al agotamiento de COUNT ⇒ vacía sin error; guardas 10.000 ocurrencias / 100.000 períodos + `warnings[]`; pares all-day/timed inválidos; `end_date` inclusive |
| **DST** (unitarias) | Detección y política de §7 | Detección por `fold=0/1` + round-trip; hora inexistente desplazada (`America/Santiago` primavera) y ambigua con `fold=0` (otoño); `dst_adjustment` informado; control sin DST (`America/Argentina/Cordoba`); evento que cruza transición conserva instante UTC |
| **Purga de vínculos** (integración, A1/P5) | §11 | Borrar tarea/proyecto/hábito con vínculos ⇒ 0 filas huérfanas; rollback ⇒ los vínculos permanecen; borrar evento ⇒ CASCADE; proyecto con tareas y hábito con registros siguen restringidos; `links.py` sin imports de módulos dueños |
| **PATCH estado final** (integración, A2) | §14 | Merge sobre estado final; cambio `all_day` con juego completo y anulación del par opuesto; ambos pares ⇒ 400; presencia condicional ausente ⇒ 400 (no 422); `links` reemplazado por conjunto; PATCH vacío ⇒ 200 sin evento de actividad |
| **Ocurrencias** (integración, A3) | §12.3, §7 | Cancelar/mover idempotentes; move timed con pares UTC y all-day con fechas locales; juego mezclado ⇒ 400; `occurrence_date` fuera de la serie ⇒ 400; respuesta con `all_day` y campos correctos |
| **SSRF ICS** (unitaria, B3) | §13.2.1 | Esquemas no permitidos; IPs loopback/privadas/link-local/metadatos/IPv4-mapped; redirecciones; rebinding (IP validada); timeouts y tamaño; URL ausente de logs |
| **Componentes ICS no soportados** (unitaria/integración, B4) | §13.2.3 | RRULE no soportada ⇒ 1ª ocurrencia + `import_warnings`; RECURRENCE-ID y RDATE omitidos; TZID desconocido ⇒ evento omitido; componente inválido ⇒ error parcial sin romper el feed; feed ilegible ⇒ 400 sin escritura |
| **Callback OAuth** (integración, A5 — Stage 5) | §13.3.1 | `state` inválido/expirado/reutilizado ⇒ 400; `access_denied` ⇒ redirección; éxito ⇒ 302 `source=connected` o JSON; tokens/código ausentes de URLs y logs |
| **Ventana/límites** (unitaria + API) | §7.3–§7.4 | `from > to`; ventana de 367 días → `400`; evento exacto en `from`/`to`; evento que termina a medianoche del `from`; recurrencia que empieza antes de la ventana y `COUNT` parcial |
| **Integración API** (pytest + httpx, patrón existente) | Endpoints Stage 2/3 | CRUD completo; `404`/`400`/`409`/`422` de §14; `/range` devuelve los tres `item_type` ordenados, con `event_source` correcto; vínculos resueltos y huérfanos imposibles; cancel/move idempotentes; evento de actividad atómico (fallo posterior → rollback sin fila de actividad) |
| **Migraciones** | `0007`–`0009` (cuando se aprueben) | Base vacía → última; base `0006` → `0007`; `PRAGMA foreign_keys=ON` + `foreign_key_check`; fila sembrada `Local` presente |
| **Exportación/backup** | `data_service` | Tablas nuevas incluidas; `format_version` correcto por etapa (**3** en Stage 2, **4** en Stage 3, **5** en Stage 4/5; §17, P2-11); backup + restore de base con eventos |
| **Rendimiento** | Presupuesto Stage 3 | 1.000 eventos sintéticos, `/range` de un mes < 100 ms |
| **Frontend** | `node --check` + revisión visual | 1440×900, 768×1024, 390×844 sin overflow; estados carga/vacío/error/éxito; teclado y ARIA; contraste AA |
| **Regresión** | Suite completa | `pytest` completo, `Ruff`, `node --check` — sin cambios en los 143 tests existentes salvo los de exportación por bump de versión |

---

## 17. Compatibilidad y migración con datos existentes

- **Migración puramente aditiva:** no se modifican ni renombran tablas existentes (`projects`, `tasks`, `notes`, `habits`, `habit_entries`, `widget_preferences`, `user_preferences`, `activity_events`, …). Cero backfill: no hay datos que transformar.
- **Datos existentes aparecen solos en la proyección:** las tareas con `due_date` y los hábitos `active` se derivan en cada consulta; no se copian.
- **Exportación JSON** (`data_service.build_export`): la **versión vigente antes de Stage 2 era `2`** — `EXPORT_FORMAT_VERSION = 2` en `backend/app/modules/data_service.py` (commit `18e1d3c`, UX-WIDGETS-003), expuesta en el payload (`format_version`) y en la cabecera `X-LifeOS-Format-Version` de `GET /api/v1/export`. Cada alta de tabla del calendario **cambia la forma** de la exportación, por lo que la versión sube **una unidad por etapa**:

| Estado | `EXPORT_FORMAT_VERSION` | Contenido añadido a la exportación |
|---|---|---|
| **Pre-Stage 2** | **2** | Versión vigente antes de CAL-002: `projects`, `tasks`, `notes`, `note_*_links`, `tags`, `note_tags`, `habits`, `habit_entries`, `widget_preferences`, `user_preferences`, `activity_events` — **sin tablas de calendario** |
| **Stage 2 (vigente desde 2026-12-03)** (migración `0007`) | **3** | `calendars`, `calendar_events`, `calendar_event_links` |
| **Stage 3** (migración `0008`) | **4** | `calendar_occurrence_overrides` |
| **Stage 4 / Stage 5** (migración `0009`) | **5** | `calendar_sources`, `calendar_external_refs` y la columna `import_warnings` (A4/B4). **Stage 5 no añade tablas nuevas: mantiene la 5** |

- **Responsabilidad de implementación (P2-11):** el cambio de la constante en `data_service.py` y la actualización de `verify_acceptance.py` (`check("exportacion JSON versionada", …)`) y de `backend/tests/test_export.py` **corresponden a la tarea de implementación de cada etapa** (v3 en Stage 2 — **aplicado**, v4 en Stage 3, v5 en Stage 4).
- **Deriva preexistente (P2-11, colateral):** `verify_acceptance.py` afirmaba `format_version == 1` (valor anterior al bump `1 → 2` de `18e1d3c`). **Corregida en Stage 2** junto con la constante: ambos quedaron alineados a **3** y el smoke verifica además que la exportación incluye `calendars` y `calendar_events`.
- La eliminación de `source_id` no afecta la exportación: la columna nunca existió en una versión publicada.
- **Restauración:** el backup es copia consistente de SQLite (`sqlite3.backup`); las tablas nuevas viajan dentro del archivo sin cambios de procedimiento. Una base respaldada en v2 restaurada en una versión con `0007`+ pasa la migración y conserva todo.
- **Preferencias de widgets:** `calendar_week` entra al catálogo en código (Stage 3); sin migración de `widget_preferences` (defaults aplicados, ADR-003).
- **Contratos existentes intactos:** ningún endpoint actual cambia de forma. Los puntos de contacto son el enlace de navegación `#/calendar` y la llamada a `calendar.links.purge_entity_links` desde el borrado de `tasks`, `projects` y `habits` (**P5 aprobada**, §11) — cambios de servicio internos sin variar sus contratos HTTP.
- **Requisitos:** **P2 aplicada (2026-12-03, autorización del PO):** `REQUIREMENTS.md` define FR-CAL-01 a FR-CAL-07 (§3.10) y §6 ya no excluye el calendario local (§19.3).

---

## 18. Plan de implementación por etapas y criterios de aceptación

### Stage 1 — Diseño detallado y contratos (este documento)

- **Alcance:** ADR-004 cerrado; diseño detallado (este doc); contratos API; modelo de datos y migraciones propuestas (sin ejecutar); plan por etapas.
- **Criterios de aceptación:**
  - [x] ADR-004 en `docs/factory/decisions/` con estado *Aceptada* (hoy *Stage 2 implementado y en REVIEW*) y registrado en `docs/factory/decisions/log.md`.
  - [x] Decisiones D1–D3 y complementarias reflejadas; contradicciones C1–C12 documentadas con resolución.
  - [x] Correcciones de la revisión técnica aplicadas: A1–A5 y B1–B4; P3/P5 aplicadas, P6/P7 diferidas (§2.1).
  - [x] Contratos API completos con ejemplos (`API_CONTRACTS.md`).
  - [x] Esquema de entidades, relaciones y migraciones propuestas documentados sin ejecutar.
  - [x] Sin cambios de código, esquemas, migraciones ni dependencias; git sin commits.

### Stage 2 — Núcleo funcional (P2, P8 y creación de `0007` resueltos 2026-12-03; **implementado y en REVIEW**)

- **Prerrequisitos acumulados:** ~~**P2**~~ resuelto 2026-12-03 · ~~**P8**~~ resuelta 2026-12-03 (APPROVED WITH OBSERVATIONS + remediación) · migración `0007` **creada, verificada en DB temporal y aplicada en la base de Evolution** (2026-12-03) · **autorización explícita de implementación del Stage 2 registrada por el PO** (2026-12-03; ver `docs/factory/decisions/log.md`).
- **Alcance:** migración `0007`; módulo `calendar` (models/schemas/repository/service/projection/**links**); router + registro en `main.py`; endpoints de §9 Stage 2; `calendar.js` con vistas día/semana/mes; enlace `#/calendar`; alta de tablas en exportación (v3); llamada a `purge_entity_links` desde `tasks`/`projects`/`habits` (P5).
- **Criterios de aceptación:**
  - [x] P2 resuelto: `REQUIREMENTS.md` actualizado con los FR de calendario (FR-CAL-01 a FR-CAL-07, §3.10) y ajustes de §6 autorizados por el PO (2026-12-03; §19.3).
  - [x] Migración `0007_calendar_core` creada, verificada en base temporal y **aplicada en la base de Evolution** (2026-12-03: vacía → `0007`, CHECK/FK, `0007 → 0006 → 0007` con re-siembra de `Local`).
  - [x] `DATABASE.md` actualizado en la misma tarea (tablas §5.13–§5.15, exportación v3, cadena de migraciones).
  - [x] Purga transaccional probada: sin referencias huérfanas tras borrar tarea/proyecto/hábito (§16), red de seguridad secundaria en lectura y **rollback ⇒ los vínculos permanecen**; sin ciclo de importación.
  - [x] `pytest` completo (218 tests), `node --check` en verde en todos los JS del frontend y `Ruff` **sin hallazgos en los archivos de CAL-002** (los 29 del chequeo general de `backend/` son preexistentes en `migrations/env.py`, `migrations/versions/0001…0005` y una línea no modificada de `verify_acceptance.py`).
  - [x] `/calendar/range` devuelve eventos + tareas + hábitos ordenados según §8 con `item_type`/`event_source`; ventana > 366 días → `400`.
  - [x] CRUD con validaciones §14, incluida la semántica de PATCH sobre estado final; evento de actividad atómico (test de rollback).
  - [x] Exportación **v3** (`EXPORT_FORMAT_VERSION` 2 → 3) con `calendars`/`calendar_events`/`calendar_event_links`; `verify_acceptance.py` y `test_export.py` alineados a 3; backup/restore OK (con evento y vínculo); migración desde vacío y desde `0006` OK.
  - [x] Vistas día/semana/mes en 1440×900, 768×1024, 390×844 sin overflow; estados carga/vacío/error/éxito; teclado/ARIA.
  - [x] Sin cambios en contratos existentes; sin tablas duplicadas (revisión de diff).
  - [ ] **Aceptación del PO** (la tarea queda en REVIEW hasta entonces).

### Stage 3 — Recurrencia, vínculos ampliados y widget (requiere autorización)

- **Alcance:** migración `0008`; `recurrence.py` (parseo, salto a ventana, guardas, DST); `rrule`/`exdate` activados; endpoints de ocurrencia (cancel/move, §7 de contratos); entrada `calendar_week` en `WIDGET_CATALOG` + vista del widget; `dst_adjustment` y `warnings[]` en `/range`.
- **Criterios de aceptación:**
  - [ ] Expansión correcta en bordes de ventana, `COUNT`/`UNTIL`, BYDAY/BYMONTHDAY y DST (tests de §16).
  - [ ] **Recurrencias históricas sin truncado:** DAILY/WEEKLY/MONTHLY antiguos (2010–2015) consultados en 2026 devuelven las ocurrencias correctas; guardas 10.000/100.000 y `warnings[]` probadas.
  - [ ] Presupuesto de rendimiento: `/range` de un mes con 1.000 eventos sintéticos < 100 ms.
  - [ ] DST: hora inexistente desplazada, ambigua con `fold=0`, `dst_adjustment` informado al cliente.
  - [ ] Cancelar/mover ocurrencia persiste, es idempotente y respeta `exdate`/overrides; sin ocurrencias duplicadas; respuesta coherente con `all_day` (A3).
  - [ ] Widget visible con datos reales; spans validados 2–6 × 1–3 sin migración de preferencias.
  - [ ] Exportación **v4** (`EXPORT_FORMAT_VERSION` 3 → 4) con `calendar_occurrence_overrides`; `verify_acceptance.py` y `test_export.py` alineados a 4; suite completa en verde.

### Stage 4 — Importación ICS de solo lectura (bloqueado por P1 + P2)

- **Alcance:** migración `0009` (`calendar_sources`, `calendar_external_refs`, `import_warnings`); fuente ICS manual; dedupe UID+SEQUENCE; refresh manual; `is_read_only` en calendarios suscritos; controles SSRF de §13.2.1; política de componentes no soportados de §13.2.3.
- **Criterios de aceptación:**
  - [ ] P1 resuelto: dependencia de parseo aprobada (o parser propio justificado); P2 ya resuelto en Stage 2 (§19.3).
  - [ ] Fixtures de Google/Outlook/Apple parseados; `SEQUENCE` reemplaza; `EXDATE` manejado; política B4 aplicada (`import_warnings` en el evento).
  - [ ] **Nunca** se interpreta una hora desconocida como UTC; TZID desconocido ⇒ evento omitido con warning.
  - [ ] Controles SSRF probados: esquemas, IPs privadas/loopback/metadatos, redirecciones, rebinding, timeouts y tamaño (§16).
  - [ ] Exportación **v5** (`EXPORT_FORMAT_VERSION` 4 → 5) con `calendar_sources`/`calendar_external_refs`/`import_warnings`; `verify_acceptance.py` y `test_export.py` alineados a 5.
  - [ ] Fallo de red o feed inválido aislado (no rompe `/range`); sin escritura remota; URL del feed ausente de logs y actividad.
  - [ ] Revisión de seguridad ICS/SSRF aprobada.

### Stage 5 — Google Calendar (bloqueado por P2 + Phase 14)

- **Alcance:** OAuth PKCE loopback con callback (§13.3.1); `calendar_sources`/`calendar_external_refs` para Google; refresh manual; **solo lectura** (P3, aprobada). La escritura bidireccional **no está aprobada**.
- **Criterios de aceptación:**
  - [ ] Phase 14: modelo de amenazas aprobado y mecanismo de secretos disponible; tokens cifrados; sin secretos en logs, exportación ni repo.
  - [ ] P2 ya resuelto en Stage 2; callback validado (`state` de un solo uso) y flujo completo probado (§16).
  - [ ] Scopes de solo lectura (`calendar.events.readonly`); sin webhooks (polling manual); revocación de token soportada; suite completa en verde.
  - [ ] Exportación **sin bump**: permanece en **v5** (Stage 5 no añade tablas nuevas); el token cifrado **nunca** aparece en la exportación JSON (§15).

---

## 19. Riesgos, decisiones pendientes y alternativas descartadas

### 19.1 Riesgos

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Complejidad DST en recurrencias | Alto | Detección explícita `fold`/round-trip y política escrita §7; `dst_adjustment` informado; tests en zonas con DST y control sin DST |
| Salto a ventana incorrecto (`COUNT`/`BY*`) | Alto | Algoritmo por período documentado §12.2; tests históricos 2010–2015; guardas separadas + `warnings[]` |
| Ambigüedad fecha-local vs instante UTC en el equipo | Medio | Convención §7 escrita; formato canónico `Z` de longitud fija; validación en dos capas |
| **R10:** entrada timed exige UTC y el frontend nativo no calcula zonas | Medio | **Resuelto en contrato (P2-9):** alternativa completa `local_start`/`local_end` + `timezone` obligatorio con normalización en backend y reglas DST §7.5; sin conversión asumida en cliente |
| Rendimiento de expansión por ventana | Medio | Ventana 366 + guarda 10.000 ocurrencias / 100.000 períodos + presupuesto < 100 ms con teste sintético |
| Referencias huérfanas en `calendar_event_links` | Bajo | Purga transaccional aprobada (§11) + tests de purga/rollback; red de seguridad en lectura; residuo: un call site olvidado — mitigado por la cobertura de §16 |
| Contaminación AGPL si alguien copia código de mitra/keeper | Alto | Prohibido por ADR-004; solo referencias de diseño, nunca código |
| Alcance creciente (sync, notificaciones) | Alto | Etapas estrictas; Stage 4/5 bloqueados por P1/P2/Phase 14; cada etapa requiere autorización |
| Dependencia de parseo ICS no aprobada | Medio | P1 explícita (pendiente); alternativa parser propio documentada con su riesgo |
| Compatibilidad ICS parcial (feeds reales) | Medio | Política B4 explícita §13.2.3 + `import_warnings`; sin promesa de compatibilidad total |
| DNS rebinding en descargas ICS | Alto | IP validada y **pineada** antes de conectar (§13.2.1); tests con resolver simulado |
| `REQUIREMENTS.md` §6 desalineado con D1/D2 | Medio | **P2 es prerrequisito de Stage 2**; propuesta de FR documentada en §19.3; CAL-002 no lo modifica |
| Tokens Google sin infraestructura de secretos | Alto | **P4/Phase 14**: Stage 5 bloqueado hasta que exista el mecanismo (§13.3.2) |

### 19.2 Decisiones del PO: estado tras la revisión técnica

| ID | Decisión | **Estado** | Detalle |
|---|---|---|---|
| **P1** | Dependencia de parseo ICS (`icalendar` vs parser propio) | **Pendiente** | Se evalúa **al implementar Stage 4**; no se agrega ninguna dependencia ahora. |
| **P2** | Actualizar `REQUIREMENTS.md` | **Aplicada (2026-12-03, autorización del PO)** | FR-CAL-01 a FR-CAL-07 en §3.10 y ajuste de §6 (el calendario local sale de la exclusión). Propuesta original en §19.3. |
| **P3** | Alcance de escritura en Google | **Aprobada (solo lectura)** | Stage 5 es de solo lectura; puertos extensibles; escritura bidireccional **no aprobada**. |
| **P4** | Almacenamiento de secretos (OS keyring vs archivo cifrado) | **Pendiente — Phase 14** | Sin mecanismos ni dependencias nuevas ahora; Stage 5 bloqueado hasta entonces (§13.3.2). |
| **P5** | Purga de referencias huérfanas | **Aprobada (transaccional)** | Seam `calendar/links.py` en la misma transacción de borrado (§11). |
| **P6** | Vista agenda | **Diferida** | No se incorpora ni se descarta formalmente; no bloquea el motor (C1). |
| **P7** | CalDAV y Microsoft | **Diferida** | Extensiones futuras; fuera de alcance; sin dependencias ni diseño específico (C2). |
| **P8** | Revisión independiente del ADR-004 y este diseño | **Resuelta (2026-12-03): APPROVED WITH OBSERVATIONS; remediación P1/P2 aplicada** | Veredicto con hallazgos P1-1/P1-2/P2-1…P2-5; correcciones en `scripts/evolution.ps1`, `conftest.py`, `test_habits.py` y documentación (ver `docs/factory/decisions/log.md`). |

**Resumen:** aprobadas **P3** y **P5**; diferidas **P6** y **P7**; aplicada **P2** y resuelta **P8** (ambas 2026-12-03); pendientes **P1** (Stage 4) y **P4** (Phase 14), más la aprobación formal de la migración `0007` y la autorización de implementación. La migración `0007` está creada y verificada; su aprobación formal sigue pendiente.

### 19.3 P2 — requisitos propuestos para Stage 2 (**aplicados el 2026-12-03**)

**Requisitos funcionales a incorporar:**

- **FR-CAL-01:** crear, editar y eliminar eventos de día completo y con horario, con validación de rangos y zona horaria.
- **FR-CAL-02:** consulta por rango con proyección unificada de eventos + vencimientos de tareas + días programados de hábitos, **sin duplicar** datos de tareas ni hábitos.
- **FR-CAL-03:** vincular eventos a tareas, proyectos y hábitos, con eliminación transaccional de referencias al borrar la entidad.
- **FR-CAL-04:** vistas diaria, semanal y mensual con navegación principal `#/calendar`, utilizables en escritorio, tablet y móvil.
- **FR-CAL-05** (Stage 3): recurrencia con el subconjunto RRULE documentado, exclusiones y modificación de ocurrencias individuales.
- **FR-CAL-06:** widget de semana en Home (Stage 3) y visualización de eventos contextuales desde tareas/proyectos/hábitos.
- **FR-CAL-07:** exportación JSON y backup/restauración incluyen las tablas del calendario.

**Ajustes a §6 "Fuera de alcance" (líneas 225 y 227), a autorizar:**

- Mantener **fuera de alcance** "Calendario sincronizado con terceros" (Stage 4/5) mientras P1/P4/Phase 14 estén pendientes; el **calendario local** sale de la exclusión implícita al listarse como FR.
- Mantener fuera de alcance "Integraciones Gmail, Calendar, Telegram, GitHub u otros servicios" hasta la autorización del Stage 4/5; ICS y Google quedarían habilitados por FR específico solo entonces.

No se tocan requisitos no relacionados. `REQUIREMENTS.md` permanece intacto hasta que el PO apruebe estos cambios.

### 19.4 Alternativas descartadas (síntesis de ADR-004 y CAL-001)

| Alternativa | Razón |
|---|---|
| Adoptar mitra como base | AGPL-3.0, runtime Node/esbuild, reemplaza el modelo existente, pre-1.0 |
| Integrar keeper.sh como servicio | AGPL-3.0, Postgres+Redis+Caddy+4-5 servicios, incompatible con el monolito |
| Usar fullcalendar para UI | Requiere bundler + Preact; solo renderizado; plugins premium aparte |
| Adoptar luna | Sin licencia (todos los derechos reservados); recurrencia incompleta; Go+Postgres |
| Materializar ocurrencias en tablas | Duplica datos; el patrón "proyectar, no duplicar" (hábitos) es el estándar de la casa |
| Unificar tareas y eventos en una tabla | Viola una fuente de verdad por módulo; complica export y migraciones |
| Guardar todo como fechas locales (sin UTC) | Imposible para timed con zona horaria; DST inmanejable |
| Vista agenda en el alcance inicial | Diferida por P6 (C1); fuera de D1, se rediseña si se reincorpora |
| Tabla `calendar_sync_runs` | Duplica `activity_events` (C9) |
| Triggers SQLite para purgar vínculos | Lógica de negocio oculta en la DB; el repo no usa triggers; menos testeable (A1) |
| Reemplazar `calendar_event_links` por tres tablas tipadas con FK | Cambia modelo, API y export; el seam transaccional resuelve el mismo problema sin churn (A1) |
| Mantener `calendar_events.source_id` junto a `calendar_external_refs` | Dos mecanismos ambiguos de identidad remota (A4/C12) |
| Interpretar `TZID` desconocido como UTC | Silenciosamente incorrecto; se omite el evento con warning (B4) |
| Escritura bidireccional a Google en Stage 5 | No aprobada (P3); requiere diseño de conflictos propio |

---

## 20. Verificación de restricciones de esta tarea

> Este bloque se redactó para **Stage 1 (diseño)**. Con el Stage 2 implementado, su contenido se actualiza a continuación; la lista original se conserva como registro histórico de las restricciones de la etapa de diseño.

### 20.1 Stage 1 (diseño) — restricciones cumplidas

- ✅ Solo documentación: no se creó ni modificó código de aplicación, modelos SQLAlchemy, esquemas Pydantic, endpoints, servicios, HTML, CSS ni JavaScript.
- ✅ No se crearon ni ejecutaron migraciones; no se alteró la base de datos.
- ✅ No se modificó `DATABASE.md` ni `REQUIREMENTS.md`; no se instalaron dependencias.
- ✅ No se crearon adaptadores funcionales ni integraciones externas; el callback OAuth de §13.3.1 es especificación para Stage 5, no implementación.
- ✅ No se realizaron commits ni push; no se cambió de rama (`product/lifeos-evolution`).
- ✅ Las decisiones D1–D3 del PO se reflejan sin cambios; las decisiones complementarias P3/P5 se aplican y P6/P7 quedan diferidas (§2.1); las contradicciones con la propuesta original están documentadas en §3 con resolución explícita.
- ✅ Stage 2 permaneció **bloqueado** al cierre del diseño: P2 aplicada, **P8 resuelta** y `0007` creada/verificada (2026-12-03); faltaban aprobación formal de la migración + autorización de implementación (§18).
- ✅ Nada de este documento se presentó como implementado: todo el contenido era diseño pendiente de autorización.

### 20.2 Stage 2 (implementación, 2026-12-03) — restricciones cumplidas

- ✅ **Autorización:** el PO autorizó completar el Stage 2 (incluida la migración `0007`); registro en `docs/factory/decisions/log.md`.
- ✅ **Sin dependencias nuevas**: solo stdlib (`datetime`, `zoneinfo`) y las dependencias ya presentes (FastAPI, SQLAlchemy, Pydantic). Sin bundler, sin frameworks, sin Redis, sin colas.
- ✅ **Sin cambios en contratos existentes**: los puntos de contacto son el enlace de navegación `#/calendar` y la llamada a `calendar.links.purge_entity_links` desde el borrado de `tasks`/`projects`/`habits`.
- ✅ **Aislamiento de datos**: todo el trabajo y las pruebas usaron `LIFEOS_DATA_DIR` temporal y `scripts/evolution.ps1`; la base de **Mind no se leyó ni se modificó** (verificado con `alembic_version` y la ausencia de tablas de calendario).
- ✅ **Una sola migración** (`0007_calendar_core`), aplicada en la base de Evolution; **no** se creó `0011_merge_calendar_mind` (queda para la tarea de integración).
- ✅ **Stage 3+ sin implementar**: sin `recurrence.py`, sin `ports.py`, sin endpoints de ocurrencias, sin widget `calendar_week`, sin ICS/Google.
- ✅ **Rama y commits**: se trabajó en `product/lifeos-evolution`; **sin commits ni push** (la entrega queda en el working tree para revisión del PO).

---

**Estado:** Stage 2 implementado, verificado y **en REVIEW** (aceptación del PO pendiente). Evidencia, comandos y resultados en `docs/factory/work/CAL-002/HANDOFF.md`.

**Siguiente paso:** aceptación del PO sobre el Stage 2 y, con autorización propia, Stage 3 (recurrencia + widget, migración `0008`). P1 se resuelve al implementar Stage 4 y P4/Phase 14 bloquea Stage 5. El aislamiento de bases está resuelto con `scripts/evolution.ps1` (`DATABASE.md` §10) y el plan de integración con `product/mind-core` (revisión `0011_merge_calendar_mind`) está documentado en `DATABASE.md` §10.
