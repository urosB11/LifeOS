# Life OS — Diseño de base de datos

**Estado:** línea base de datos del MVP 0.1 y de la Fase 7 (Hábitos)
**Versión:** 0.4
**Fecha:** 18 de noviembre de 2026
**Relacionado con:** `VISION.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md` y `SECURITY.md`

> Este documento define el modelo lógico del MVP. La implementación SQL concreta se realizará con SQLAlchemy 2.x y migraciones Alembic. Las tablas de dominio son la fuente de verdad; `activity_events` conserva historial complementario, no reemplaza el estado actual.

## 1. Objetivo

Conservar tareas, proyectos, notas, etiquetas, hábitos, sus registros diarios, preferencias y eventos con integridad referencial, respaldo y exportación documentada. El modelo debe ser suficiente para la primera versión y permitir agregar módulos futuros sin crear anticipadamente tablas vacías.

## 2. Entidades

| Tabla | Propósito |
|---|---|
| `projects` | Proyectos y su ciclo de vida. |
| `tasks` | Tareas, con proyecto opcional. |
| `notes` | Notas de texto independientes o vinculadas. |
| `note_project_links` | Relación muchos-a-muchos nota/proyecto. |
| `note_task_links` | Relación muchos-a-muchos nota/tarea. |
| `tags` | Catálogo compartido de etiquetas. |
| `note_tags` | Asignaciones muchos-a-muchos nota/etiqueta. |
| `widget_preferences` | Visibilidad, orden y dimensiones lógicas de los widgets. |
| `user_preferences` | Preferencias básicas de la instalación. |
| `activity_events` | Historial de cambios relevantes. |
| `habits` | Hábitos con frecuencia, estado y objetivo opcional (Fase 7). |
| `habit_entries` | Registro diario de un hábito por fecha (Fase 7). |
| `calendars` | Calendario lógico; el local se siembra en la migración `0007` (CAL-002). |
| `calendar_events` | Eventos temporales propios: día completo o con horario (CAL-002). |
| `calendar_event_links` | Vinculación de un evento a tarea, proyecto o hábito (CAL-002). |

No crear tablas para Work, Business, Finance, integraciones o agentes hasta que sus requisitos estén definidos. Mind se cubre por ahora con notas y hábitos; áreas sin requisitos definidos no crean tablas vacías. Las tablas de sincronización con terceros (`calendar_sources`, `calendar_external_refs`) y las excepciones de recurrencia (`calendar_occurrence_overrides`) se crean solo cuando sus etapas estén autorizadas (CAL-002 §6.5).

## 3. Convenciones

### 3.1 Identificadores

Usar UUIDv4 como identificador de las entidades de dominio, almacenado como texto canónico de 36 caracteres (`TEXT`). Python genera los UUID mediante su biblioteca estándar. Los IDs son estables para exportación/importación futura y no dependen del orden de inserción.

Las tablas de unión usan claves primarias compuestas cuando corresponde. `widget_preferences.widget_id` y `user_preferences.key` son claves naturales estables.

### 3.2 Fechas y horas

- Instantes: UTC en ISO 8601 normalizado, con `Z` final.
- Fechas de vencimiento: `YYYY-MM-DD` de calendario local, sin conversión UTC.
- Zona horaria inicial de presentación: `America/Argentina/Cordoba`, configurable.
- Usar `created_at`, `updated_at`, `completed_at` y `archived_at` cuando correspondan.
- Los timestamps deben generarse en backend, no confiarse al reloj del navegador.

### 3.3 Valores controlados

- Task status: `pending`, `completed`.
- Task priority: `low`, `normal`, `high` o `NULL` si no se asignó.
- Project status: `active`, `completed`, `archived`.
- Habit status: `active`, `paused`, `archived`.
- Habit frequency type: `daily`, `weekly_days`.
- Habit entry status: `pending`, `completed`, `skipped`.
- Calendar kind y calendar event source_type: `local`, `ics`, `google`, `caldav`, `microsoft` (los tres últimos reservados; restricción `CHECK` en `0007`).
- Calendar event status: `confirmed`, `tentative`, `cancelled`.
- Calendar event link entity_type: `task`, `project`, `habit` (restricción `CHECK` en `0007`).
- Guardar valores estables en inglés en la base; localizar etiquetas solo en interfaz.
- No almacenar valores calculables salvo que sean necesarios para preservar un evento histórico.

## 4. Relaciones

```text
projects 1 ───────── N tasks

notes N ──────────── N projects  (note_project_links)
notes N ──────────── N tasks     (note_task_links)
notes N ──────────── N tags      (note_tags)

habits 1 ─────────── N habit_entries

calendars 1 ───────── N calendar_events   (RESTRICT)
calendar_events 1 ─── N calendar_event_links (CASCADE)

tasks    ◄── entity_id ── calendar_event_links ──►  (sin FK: referencia polimórfica)
projects ◄── entity_id ── calendar_event_links ──►
habits   ◄── entity_id ── calendar_event_links ──►

widget_preferences  (catálogo de widgets definido en código)
user_preferences    (preferencias simples)
activity_events     (historial complementario)
```

Una nota puede tener cero vínculos y cero etiquetas. No se fuerza una clasificación. Una nota puede asociarse con varios proyectos y varias tareas, evitando duplicar contenido. Un hábito puede tener cero registros (aún no se registró ningún día).

`calendar_event_links` referencia tareas, proyectos y hábitos por UUID **sin clave foránea**: una FK múltiple no es posible y una tabla intermedia por tipo duplicaría estructura. La existencia se valida en `service.py` al crear o modificar, y la eliminación de la entidad dueña purga sus vínculos en la misma transacción (CAL-002 §11), de modo que no quedan referencias huérfanas.

## 5. Tablas

Los tipos son lógicos; la migración definirá las columnas SQLAlchemy y las restricciones concretas.

### 5.1 `projects`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `name` | TEXT | Obligatorio, no vacío después de normalizar espacios. |
| `description` | TEXT | Opcional. |
| `status` | TEXT | `active`, `completed` o `archived`; default `active`. |
| `created_at` | TEXT | Instante UTC obligatorio. |
| `updated_at` | TEXT | Instante UTC obligatorio. |
| `completed_at` | TEXT | Nullable; momento en que pasó a completado. |
| `archived_at` | TEXT | Nullable; momento en que se archivó. |

Al reabrir un proyecto completado se vuelve a `active` y se limpia `completed_at`. Al archivar se establece `archived_at`; al restaurar se vuelve a `active` y se limpia `archived_at`.

### 5.2 `tasks`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `project_id` | TEXT | FK nullable a `projects.id`, `ON DELETE RESTRICT`. |
| `title` | TEXT | Obligatorio, no vacío. |
| `description` | TEXT | Opcional. |
| `status` | TEXT | `pending` o `completed`; default `pending`. |
| `priority` | TEXT | Nullable; `low`, `normal`, `high`. |
| `due_date` | TEXT | Nullable; `YYYY-MM-DD`. |
| `created_at` | TEXT | Instante UTC obligatorio. |
| `updated_at` | TEXT | Instante UTC obligatorio. |
| `completed_at` | TEXT | Nullable. |

Completar establece `completed_at`; reabrir limpia el valor actual, sin borrar el evento histórico. Una tarea asociada a un proyecto completado puede seguir consultándose y editándose; completar o reabrir una tarea no cambia automáticamente el estado del proyecto.

### 5.3 `notes`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `title` | TEXT | Obligatorio, no vacío. |
| `content` | TEXT | Texto plano; puede estar vacío. |
| `created_at` | TEXT | Instante UTC obligatorio. |
| `updated_at` | TEXT | Instante UTC obligatorio. |

Las notas no tienen una FK directa a proyectos o tareas. Sus relaciones se almacenan en tablas de unión. La búsqueda inicial es por coincidencia parcial en título y contenido, sin FTS ni búsqueda semántica.

### 5.4 `note_project_links`

| Campo | Tipo | Regla |
|---|---|---|
| `note_id` | TEXT | FK a `notes.id`, parte de PK compuesta. |
| `project_id` | TEXT | FK a `projects.id`, parte de PK compuesta. |
| `created_at` | TEXT | Instante UTC obligatorio. |

PK compuesta (`note_id`, `project_id`) para evitar duplicados. La eliminación de una nota o proyecto elimina la fila de vínculo mediante cascada, pero nunca elimina el contenido de la otra entidad.

### 5.5 `note_task_links`

| Campo | Tipo | Regla |
|---|---|---|
| `note_id` | TEXT | FK a `notes.id`, parte de PK compuesta. |
| `task_id` | TEXT | FK a `tasks.id`, parte de PK compuesta. |
| `created_at` | TEXT | Instante UTC obligatorio. |

PK compuesta (`note_id`, `task_id`). La eliminación de una nota o tarea elimina únicamente la fila de vínculo. La nota permanece si se elimina la tarea.

### 5.6 `tags`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `name` | TEXT | Nombre visible obligatorio. |
| `normalized_name` | TEXT | Nombre normalizado, UNIQUE. |
| `created_at` | TEXT | Instante UTC obligatorio. |

Normalización: eliminar espacios externos, colapsar secuencias de espacios, normalizar Unicode y aplicar `casefold` para comparar sin distinguir mayúsculas/minúsculas. Se conserva en `name` la primera forma visible introducida. En el MVP no se requiere renombrar ni eliminar etiquetas desde la interfaz; pueden reutilizarse en distintas notas.

### 5.7 `note_tags`

| Campo | Tipo | Regla |
|---|---|---|
| `note_id` | TEXT | FK a `notes.id`, parte de PK compuesta. |
| `tag_id` | TEXT | FK a `tags.id`, parte de PK compuesta. |
| `created_at` | TEXT | Instante UTC obligatorio. |

PK compuesta (`note_id`, `tag_id`). Eliminar una nota elimina sus asignaciones, no el registro compartido de la etiqueta. Quitar una etiqueta de una nota no elimina ni la nota ni la etiqueta.

### 5.8 `widget_preferences`

| Campo | Tipo | Regla |
|---|---|---|
| `widget_id` | TEXT | PK; ID estable del catálogo en código. |
| `is_visible` | INTEGER/BOOLEAN | Obligatorio. |
| `position` | INTEGER | Obligatorio, no negativo; orden global de auto-colocación. |
| `column_span` | INTEGER | Obligatorio; entero validado entre 2 y 6. |
| `row_span` | INTEGER | Obligatorio; entero validado entre 1 y 3. |
| `config_json` | TEXT | Nullable; solo opciones validadas del widget. |
| `updated_at` | TEXT | Instante UTC obligatorio. |

IDs del catálogo MVP: `upcoming_tasks`, `active_projects`, `quick_add_task`, `quick_add_note`, `habits_today` y `habits_week`. Los defaults de spans son específicos del catálogo. La migración transforma el orden anterior por zonas intercalando cada widget de `main` con el grupo Captura rápida y luego el siguiente widget de `main`; conserva el orden relativo previo dentro de cada zona y coloca `full` al final. El orden relativo y la visibilidad de las acciones del grupo Captura rápida se conservan. Si no existe preferencia guardada, se utilizan los defaults del catálogo.

### 5.9 `user_preferences`

| Campo | Tipo | Regla |
|---|---|---|
| `key` | TEXT | PK. |
| `value` | TEXT | Valor serializado y documentado. |
| `updated_at` | TEXT | Instante UTC obligatorio. |

Preferencias iniciales posibles: `timezone` y `theme` (`system`, `light`, `dark`). No guardar contraseñas, tokens, claves API ni rutas a secretos.

### 5.10 `activity_events`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `event_type` | TEXT | Tipo estable y documentado. |
| `entity_type` | TEXT | `task`, `project`, `note`, `tag` o `habit` cuando corresponda. |
| `entity_id` | TEXT | ID de la entidad; referencia polimórfica. |
| `occurred_at` | TEXT | Instante UTC obligatorio. |
| `metadata_json` | TEXT | Opcional; metadatos pequeños, validados y no sensibles. |
| `schema_version` | INTEGER | Versión del formato de metadatos. |

Eventos mínimos:

- `task.created`, `task.updated`, `task.completed`, `task.reopened`, `task.deleted`;
- `project.created`, `project.updated`, `project.completed`, `project.reopened`, `project.archived`, `project.restored`, `project.deleted`;
- `note.created`, `note.updated`, `note.deleted`;
- `tag.created`;
- `habit.created`, `habit.updated`, `habit.status_changed`, `habit.entry_created`, `habit.entry_updated`.

Los cambios de vínculos o etiquetas actualizan `notes.updated_at` y generan `note.updated`; los metadatos indican el tipo de cambio, nunca el cuerpo de la nota, título privado u otro contenido sensible. El evento y el cambio de dominio se confirman en una misma transacción. Los eventos son append-only desde la aplicación.

`entity_type` + `entity_id` es una referencia polimórfica y no puede implementarse como FK convencional. La lógica de aplicación valida la entidad al crear el evento. Los eventos de eliminación conservan la referencia histórica.

### 5.11 `habits`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `name` | TEXT | Obligatorio, no vacío después de normalizar espacios. |
| `description` | TEXT | Opcional. |
| `category` | TEXT | Opcional; clasificación libre (ej. "Salud"). |
| `color` | TEXT | Nullable; color del sistema (hex o token) para la tarjeta. |
| `frequency_type` | TEXT | `daily` o `weekly_days`; default `daily`. |
| `frequency_days` | TEXT | Nullable; JSON con la lista de días `0-6` (0=lunes … 6=domingo) solo para `weekly_days`. `NULL` en `daily`. |
| `start_date` | TEXT | `YYYY-MM-DD` local obligatorio; días anteriores no son programados. |
| `target_value` | REAL | Nullable; objetivo numérico (hábito cuantificable). `NULL` = binario. |
| `target_unit` | TEXT | Nullable; unidad del objetivo ("km", "paginas", "min"). |
| `status` | TEXT | `active`, `paused` o `archived`; default `active`. |
| `position` | INTEGER | Orden personalizable, no negativo. |
| `created_at` | TEXT | Instante UTC obligatorio. |
| `updated_at` | TEXT | Instante UTC obligatorio. |

`frequency_days` es JSON porque SQLite no tiene arrays; la validación de formato y de rango 0-6 ocurre en backend. Los hábitos no se eliminan físicamente mientras tengan registros (se archivan); eliminar un hábito sin registros requiere confirmación, igual que proyectos. El progreso del día se determina por los días programados según la frecuencia vigente **y** `start_date`: no se recalculan los días ya pasados cuando cambia la frecuencia.

### 5.12 `habit_entries`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `habit_id` | TEXT | FK a `habits.id`, `ON DELETE RESTRICT`. |
| `entry_date` | TEXT | `YYYY-MM-DD` local obligatorio. |
| `value` | REAL | Nullable; cantidad registrada (hábitos cuantificables). |
| `status` | TEXT | `pending`, `completed` o `skipped`; default `pending`. |
| `note` | TEXT | Nullable; texto breve del registro. |
| `created_at` | TEXT | Instante UTC obligatorio. |
| `updated_at` | TEXT | Instante UTC obligatorio. |

Restricción `UNIQUE(habit_id, entry_date)`: un solo registro por hábito y fecha. `status` es la única fuente de verdad del cumplimiento; `value` es dato y no recalcula el estado almacenado (se deriva el estado únicamente al escribir). Semántica de un día para un hábito:

- **programado**: aplica ese día según `frequency_type`, `frequency_days` y `start_date`;
- **no programado**: no aplica; no cuenta como pendiente;
- **no registrado**: programado sin fila en `habit_entries`; cuenta como pendiente;
- **omitido**: fila con `status = skipped`.

Los registros existentes se conservan con su fecha y estado aunque después cambie la frecuencia o la configuración del hábito.

### 5.13 `calendars`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4 (36 caracteres). |
| `name` | TEXT | Obligatorio, no vacío tras trim. |
| `color` | TEXT | Hex `#RRGGBB`; default `#3A9B8C`. |
| `kind` | TEXT | `local`, `ics`, `google`, `caldav` o `microsoft`; default `local`. Restricción `CHECK`. |
| `is_visible` | BOOLEAN | Default `true`; filtra la proyección. |
| `is_read_only` | BOOLEAN | Default `false`; `true` para suscripciones ICS. |
| `created_at` | TEXT | Instante UTC obligatorio. |
| `updated_at` | TEXT | Instante UTC obligatorio. |

La migración `0007` siembra un único calendario `Local` con UUID fijo `00000000-0000-4000-8000-000000000001`; todo evento creado en Stage 2 pertenece a él. El UUID fijo hace estables los tests y las exportaciones.

### 5.14 `calendar_events`

| Campo | Tipo | Regla |
|---|---|---|
| `id` | TEXT | PK UUIDv4. |
| `calendar_id` | TEXT | FK a `calendars.id`, `ON DELETE RESTRICT`. |
| `title` | TEXT | Obligatorio, no vacío tras trim (máx. 200). |
| `description` | TEXT | Nullable; texto plano (máx. 2000), nunca HTML. |
| `location` | TEXT | Nullable (máx. 200). |
| `all_day` | BOOLEAN | `true` = día completo. |
| `start_date` | TEXT | Nullable; `YYYY-MM-DD` local, **solo si `all_day=true`**. |
| `end_date` | TEXT | Nullable; `YYYY-MM-DD` local **inclusive**, solo si `all_day=true`. |
| `starts_at_utc` | TEXT | Nullable; instante UTC canónico `YYYY-MM-DDTHH:MM:SSZ`, solo si `all_day=false`. |
| `ends_at_utc` | TEXT | Nullable; ídem, estrictamente posterior al inicio. |
| `timezone` | TEXT | Nullable; zona IANA del evento (timed y recurrencia). |
| `rrule` | TEXT | Nullable; subconjunto RRULE. Columna presente desde `0007` pero **sin lógica hasta Stage 3**. |
| `exdate` | TEXT | Nullable; JSON array de fechas locales excluidas. Igual que `rrule`: sin lógica hasta Stage 3. |
| `status` | TEXT | `confirmed`, `tentative` o `cancelled`; default `confirmed`. |
| `source_type` | TEXT | Mismo catálogo que `calendars.kind`; default `local`. Restricción `CHECK`. |
| `created_at` | TEXT | Instante UTC obligatorio. |
| `updated_at` | TEXT | Instante UTC obligatorio. |

**Integridad de pares temporales** (restricción `CHECK` en `0007`, revalidada en `service.py`): `all_day=true` exige `start_date`/`end_date` presentes y `starts_at_utc`/`ends_at_utc` nulos; `all_day=false` exige lo contrario. El orden (`end_date >= start_date`, `ends_at_utc > starts_at_utc`) se valida en servicio por legibilidad del error. Los modelos ORM (`backend/app/modules/calendar/models.py`) declaran las mismas restricciones `CHECK` que la migración, de modo que el esquema creado por `create_all()` en los tests coincide con el de `0007`. `import_warnings` **no existe** en `0007`: se agrega por `ALTER TABLE` en `0009` (CAL-002 P2-8). No hay columna `source_id`: la identidad remota vive en `calendar_external_refs` (Stage 4/5).

### 5.15 `calendar_event_links`

| Campo | Tipo | Regla |
|---|---|---|
| `event_id` | TEXT | Parte de la PK; FK a `calendar_events.id`, `ON DELETE CASCADE`. |
| `entity_type` | TEXT | `task`, `project` o `habit`. Parte de la PK. Restricción `CHECK`. |
| `entity_id` | TEXT | UUID de la entidad destino. Parte de la PK. |
| `created_at` | TEXT | Instante UTC obligatorio. |

Clave primaria compuesta `(event_id, entity_type, entity_id)`. Referencia polimórfica **sin FK** a las tablas dueñas: la existencia se valida en `service.py` y la purga es transaccional desde el servicio dueño (§6). Un evento puede vincularse a la misma entidad solo una vez.

## 6. Integridad y eliminación

- `tasks.project_id` usa `ON DELETE RESTRICT`: no se puede eliminar físicamente un proyecto que conserve tareas.
- Archivar un proyecto es la operación preferida; no elimina ni desvincula tareas ni notas.
- Si un proyecto no tiene tareas, puede eliminarse con confirmación. Sus filas en `note_project_links` se eliminan, y las notas quedan intactas.
- Eliminar una tarea requiere confirmación; sus filas en `note_task_links` se eliminan, y las notas quedan intactas.
- Eliminar una nota elimina sus filas en `note_project_links`, `note_task_links` y `note_tags`; no elimina etiquetas compartidas.
- `habit_entries.habit_id` usa `ON DELETE RESTRICT`: no se puede eliminar físicamente un hábito que conserve registros; archivar es la operación preferida.
- `calendar_events.calendar_id` usa `ON DELETE RESTRICT`: no se puede eliminar un calendario que conserve eventos.
- `calendar_event_links.event_id` usa `ON DELETE CASCADE`: borrar un evento borra sus vínculos.
- Las referencias de `calendar_event_links` a `tasks`/`projects`/`habits` no tienen FK; el servicio dueño purga los vínculos en la misma transacción antes de eliminar la entidad (CAL-002 §11), de modo que no puede quedar ninguna referencia huérfana por camino alguno.
- No hay cascadas desde Projects a Tasks ni desde Habits a HabitEntries.
- Activar `PRAGMA foreign_keys = ON` por cada conexión SQLite.
- Las operaciones relacionadas y el evento correspondiente forman una única transacción.

## 7. Índices

Crear índices para consultas reales del MVP:

- `tasks(status)`, `tasks(due_date)`, `tasks(project_id)`;
- `projects(status)`;
- `notes(updated_at)`;
- `note_project_links(project_id)`, `note_task_links(task_id)`;
- `tags(normalized_name)` UNIQUE;
- `note_tags(tag_id)`;
- `habits(status)`, `habits(start_date)`, `habits(position)`;
- `habit_entries(habit_id, entry_date)` y `habit_entries(entry_date)`;
- `habit_entries UNIQUE(habit_id, entry_date)` (restricción, no índice adicional);
- `activity_events(entity_type, entity_id, occurred_at)`;
- `activity_events(event_type, occurred_at)`;
- `calendar_events(calendar_id)`, `calendar_events(starts_at_utc)`, `calendar_events(ends_at_utc)`;
- `calendar_events(start_date)`, `calendar_events(end_date)`;
- `calendar_event_links(entity_type, entity_id)`.

La migración debe evitar índices duplicados ya creados por restricciones o claves primarias.

## 8. Métricas básicas

Las métricas del MVP se calculan en consultas; no se guardan agregados duplicados.

| Métrica | Fórmula / regla | Fuente |
|---|---|---|
| Pendientes | Conteo de tasks con `status = pending`. | `tasks` |
| Completadas | Conteo de tasks con `status = completed`. | `tasks` |
| Vencidas | Tareas `pending` con `due_date` anterior a la fecha local actual. | `tasks` + zona horaria |
| Proyectos activos | Conteo de projects con `status = active`. | `projects` |
| Avance de proyecto | `completed tasks / all tasks * 100`; si total es cero, mostrar “Sin tareas”. | `tasks` |

Son indicadores del estado actual, no análisis de rendimiento histórico. `activity_events` prepara informes temporales futuros. No presentar métricas de finanzas u otras áreas hasta que sus módulos existan y sus fórmulas estén definidas.

### 8.1 Métricas de hábitos (Fase 7)

Se calculan en consultas desde `habits` + `habit_entries`; no se guardan agregados. El período se determina con la zona horaria del usuario (fechas de calendario local) y **solo cuentan los días programados** como denominador:

| Métrica | Fórmula / regla | Denominador y tratamiento de faltantes |
|---|---|---|
| Racha actual | Mayor cantidad de días consecutivos con `status = completed` que termina en el día local actual. | Si hoy no está completado (y es programado), la racha es 0. Días no programados no interrumpen la racha. |
| Mejor racha | Mayor cantidad de días consecutivos con `status = completed` en todo el historial. | Igual tratamiento de días no programados. |
| Cumplimiento semanal | `entradas completed en la semana / días programados en la semana * 100`. | Semana = lunes a domingo local. Días programados sin entrada cuentan en el denominador y no en el numerador. |
| Cumplimiento mensual | `entradas completed en el mes / días programados en el mes * 100`. | Mes calendario local. Mismo tratamiento. |
| Consistencia | `entradas (completed + skipped) / días programados * 100` en el período. | Incluye omitidos como registrados; los no registrados restan. |
| Progreso vs objetivo | `value / target_value` por día; se considera completado al registrar `value >= target_value`. | Solo hábitos con `target_value`; si no hay objetivo, se usa `status` directamente. |

Si el denominador es cero (sin días programados en el período), mostrar “Sin datos” y no 0 %. Los días no programados no entran en ningún denominador. `status = completed` de la entrada es siempre la fuente de verdad; ninguna métrica lo recalcula.

## 9. Exportación, backup y restauración

### 9.1 Exportación JSON

La exportación incluye `format_version`, `exported_at`, `projects`, `tasks`, `notes`, `note_project_links`, `note_task_links`, `tags`, `note_tags`, `habits`, `habit_entries`, `calendars`, `calendar_events`, `calendar_event_links`, `widget_preferences`, `user_preferences` y `activity_events`. Se define de manera independiente del ORM y conserva IDs, relaciones y preferencias `position`, `column_span` y `row_span`. El cambio de forma incrementa `format_version`.

`format_version` vigente: **3** (CAL-002 Stage 2, 2026-12-03). Las tablas de calendario ya se exportan: `calendars`, `calendar_events` y `calendar_event_links` viajan con sus IDs y relaciones (FR-CAL-07). La secuencia prevista es **4** en Stage 3 (`calendar_occurrence_overrides`) y **5** en Stage 4 (`calendar_sources`, `calendar_external_refs`, `import_warnings`). Secuencia completa en `DESIGN_TASK.md` §17.

No se implementa importación de JSON desde la interfaz en el MVP.

### 9.2 Backup SQLite

Generar la copia con la API de backup de SQLite (`sqlite3.Connection.backup`) o mecanismo equivalente que garantice una copia consistente, no mediante copia directa del archivo mientras hay escrituras activas. Guardar fuera del repositorio.

### 9.3 Restauración

Antes de restaurar, crear una copia adicional de la base actual. Validar que el backup se abre y pasa `PRAGMA integrity_check`; detener el servidor; reemplazar la base mediante procedimiento controlado; iniciar la aplicación y comprobar migraciones e integridad. La restauración debe documentarse y probarse con una base temporal.

## 10. Migraciones

SQLAlchemy 2.x gestiona modelos y sesiones; Alembic gestiona cambios versionados de esquema. Cada cambio de esquema requiere migración, pruebas sobre base temporal y actualización de este documento. No usar `create_all()` como sustituto de migraciones en entornos con datos existentes.

Migraciones existentes: `0001_initial_schema` → `0002_notes_tags` → `0003_dashboard_settings` → `0004_widget_boolean` → `0005_habits` → `0006_home_widget_grid` → `0007_calendar_core`. La verificación (`backend/verify_migrations.py`) cubre base vacía → head, downgrade/upgrade a versiones previas (incluido `0007 → 0006 → 0007`, que comprueba que las tablas de calendario se eliminan y que la fila sembrada `Local` se vuelve a crear), integridad y la fila sembrada `Local`.

**Integración prevista con `product/mind-core` (CAL-002 P8, P1-2):** esa rama mantiene una cadena paralela `0006_mind → 0007_mind_canvas_edges → 0008_mind_canvas_history`, unida a `0006_home_widget_grid` por `0009_merge_evolution_mind` y cerrada en `0010_repair_mind_canvas_schema`. Tras el merge de ramas, Alembic quedaría con **dos cabezas** (`0007_calendar_core` y `0010_repair_mind_canvas_schema`) y `alembic upgrade head` fallará (sin pérdida de datos: Alembic se niega a avanzar con cabezas múltiples) hasta crear la revisión de merge prevista **`0011_merge_calendar_mind`** con `down_revision = ("0007_calendar_core", "0010_repair_mind_canvas_schema")`. **`0011` no existe todavía: se crea y ejecuta solo en la tarea de integración, con aprobación explícita.** Reglas de resolución de conflictos en esa tarea:

- `backend/verify_migrations.py`: conservar el fix `shutil.which("alembic")` (mind-core aún tiene la ruta rota `sys.executable/alembic.exe`) y `ENV.pop("LIFEOS_DATABASE_URL")`; unificar `HEAD = "0011_merge_calendar_mind"`; combinar las verificaciones de ambas ramas (tablas de calendario + tablas mind + aserción de **una única cabeza** con `alembic heads`).
- `DATABASE.md` (este archivo): combinar de forma aditiva las secciones de calendario (§5.13–§5.15) y las de mind; actualizar §10 con la cadena completa `0001 … 0011`.
- Numeración: conviven `0007_calendar_core` y `0007_mind_canvas_edges` con **IDs de revisión distintos** (Alembic no tiene conflicto); no renumerar ninguna de las dos.

**Aislamiento de bases (Evolution / Mind):** sin `LIFEOS_DATABASE_URL`, la configuración por defecto resuelve `%LOCALAPPDATA%\LifeOS\lifeos.db`. Cada rama debe apuntar a su propia base; usar `scripts/evolution.ps1` para fijar la URL de Evolution (`%LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db`) antes de ejecutar `alembic` o la aplicación. El wrapper **restaura** `LIFEOS_DATABASE_URL` y `LIFEOS_DATA_DIR` a sus valores previos al terminar (`finally`), para que la sesión del llamador no quede contaminada (P8 P1-1). `migrations/env.py` lee la misma configuración que la aplicación, por lo que migrar y ejecutar usan la misma base.

**Uso de tests (P8 P2-5):** el único camino soportado es `scripts/evolution.ps1 pytest`. El wrapper elimina `LIFEOS_DATABASE_URL` (que `config.py` prioriza sobre `LIFEOS_DATA_DIR`) y `backend/tests/conftest.py` la elimina además antes de importar la app y verifica que la URL resuelta apunte al directorio temporal, fallando en ruidoso si no es así. No ejecutar `python -m pytest` ni `pytest` a secas con esa variable exportada: los tests correrían contra la base real de Evolution.

## 11. Ubicación de la base

- Windows: `%LOCALAPPDATA%\LifeOS\lifeos.db`.
- Linux: `$XDG_DATA_HOME/life-os/lifeos.db` o `~/.local/share/life-os/lifeos.db`.
- macOS: `~/Library/Application Support/LifeOS/lifeos.db`.
- `LIFEOS_DATA_DIR` permite definir una ubicación alternativa.
- `data/`, `backups/`, `*.db`, `*.sqlite*` y exportaciones reales quedan fuera de Git.

La aplicación crea el directorio si no existe e informa errores de permisos o espacio.

## 12. Pruebas mínimas

1. CRUD de tareas, proyectos, notas y etiquetas.
2. Valores de estado y prioridad rechazando valores desconocidos.
3. Vínculos múltiples y ausencia de duplicados en tablas de relación.
4. Eliminación restringida de proyecto con tareas.
5. Conservación de notas al eliminar proyectos/tareas.
6. Limpieza de relaciones al eliminar nota, proyecto o tarea.
7. Normalización de etiquetas y prevención de duplicados Unicode/case-insensitive.
8. Persistencia de widgets y preferencias.
9. Atomicidad entre cambios de dominio y eventos.
10. Fórmulas analíticas con datos sintéticos conocidos.
11. Exportación JSON conservando IDs y relaciones.
12. Backup y restauración en entorno de prueba.
13. Migración desde base vacía y desde una versión previa de prueba.
14. CRUD de hábitos y transiciones `active`/`paused`/`archived`.
15. Único registro por hábito y fecha; corrección de registros; conservación del historial ante cambios de frecuencia.
16. Rachas, cumplimiento y consistencia con datos sintéticos conocidos (fórmulas de la sección 8.1).

## 13. Decisiones cerradas y límites

No quedan decisiones de modelo bloqueantes para iniciar el MVP. Se adoptan UUIDv4 texto, prioridades `low/normal/high` opcionales, proyectos `active/completed/archived`, archivado preferido y borrado restringido, notas muchos-a-muchos con proyectos y tareas, etiquetas reutilizables sin renombrado en el MVP, widgets iniciales definidos arriba y JSON como formato de exportación. La restauración de backup SQLite es documentada; la importación desde JSON queda fuera de alcance.

Cualquier cambio de este modelo requiere actualizar las pruebas, la migración y la documentación relacionada antes de implementarlo.
