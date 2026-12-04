# CAL-002 — Especificación de contratos API del Calendar Engine

**Fecha:** 2026-12-02 (Stage 2 implementado y verificado el 2026-12-03)
**Estado:** **Stage 2 implementado** (endpoint de Stage 2 en servicio y verificado por pytest, `verify_acceptance.py` y revisión de UI) · **Stage 3+ sin implementar**
**Relacionado con:** `docs/factory/work/CAL-002/DESIGN_TASK.md`, `docs/factory/work/CAL-002/HANDOFF.md`, `docs/factory/decisions/ADR-004-calendar-engine.md`, `ARCHITECTURE.md` §API
**Rama:** `product/lifeos-evolution`

> Convenciones heredadas de la API existente: base `/api/v1`, mismo origen (sin CORS), sin autenticación (confianza en la cuenta del SO, SECURITY.md), errores con envoltorio `{"detail": "..."}` y mensajes en español, respuestas JSON sin envoltorio personalizado, timestamps backend. Los endpoints de Stage 2 están implementados; los de Stage 3/4/5 no.

---

## 1. Disponibilidad por Stage

Todos los endpoints se sirven bajo el prefijo completo **`/api/v1`** (consistente con §2 en adelante):

| Endpoint | Stage | Notas |
|---|---|---|
| `GET /api/v1/calendar/range` | 2 | Proyección unificada (eventos + tareas + hábitos) |
| `GET /api/v1/calendar/calendars` | 2 | Lista el calendario local sembrado |
| `GET /api/v1/calendar/events` | 2 | Listado de eventos propios con filtro opcional (§3.5) |
| `POST /api/v1/calendar/events` | 2 | Crea evento propio |
| `GET /api/v1/calendar/events/{id}` | 2 | Detalle con vínculos resueltos |
| `PATCH /api/v1/calendar/events/{id}` | 2 | Actualización parcial |
| `DELETE /api/v1/calendar/events/{id}` | 2 | Borrado físico |
| `POST /api/v1/calendar/events/{id}/occurrences/{date}/cancel` | 3 | Cancela una ocurrencia de recurrencia |
| `POST /api/v1/calendar/events/{id}/occurrences/{date}/move` | 3 | Mueve una ocurrencia de recurrencia |
| `POST /api/v1/calendar/calendars` · `PATCH /api/v1/calendar/calendars/{id}` · `DELETE /api/v1/calendar/calendars/{id}` | 4 | Gestión de calendarios (suscripciones ICS) |
| `POST /api/v1/calendar/sources/ics` · `POST /api/v1/calendar/sources/{id}/refresh` · `DELETE /api/v1/calendar/sources/{id}` | 4 | Fuentes ICS de solo lectura |
| `POST /api/v1/calendar/sources/google/auth` · `GET /api/v1/calendar/sources/google/callback` · `POST /api/v1/calendar/sources/{id}/refresh` · `DELETE /api/v1/calendar/sources/{id}` | 5 | Google Calendar OAuth (**solo lectura**, P3); callback en §12. Sujeto a Phase 14 (P4) |

Los endpoints de Stage 3/4/5 se documentan como contrato previo; su implementación exige **P2 resuelta** (`REQUIREMENTS.md` actualizado el 2026-12-03 — prerrequisito también de Stage 2 —) y, para Google, el diseño de seguridad de Phase 14 (P4). Ninguno de Stage 3/4/5 está implementado.

---

## 2. `GET /api/v1/calendar/range`

Proyección unificada de solo lectura. **No duplica datos**: tareas y hábitos se derivan en cada consulta.

### Parámetros de consulta

| Param | Tipo | Obligatorio | Reglas |
|---|---|---|---|
| `from` | `YYYY-MM-DD` | sí | Fecha local de inicio (inclusive) |
| `to` | `YYYY-MM-DD` | sí | Fecha local de fin (inclusive); `from <= to`; ventana ≤ **366 días** |
| `item_types` | CSV | no | Subconjunto de `calendar_event`, `task_due`, `habit_scheduled` |
| `calendar_ids` | CSV | no | Filtra por calendario (solo aplica a `calendar_event`) |

Errores: `400` formato inválido, `from > to` o ventana > 366 días.

### Respuesta `200`

```json
{
  "range": { "from": "2026-12-01", "to": "2026-12-31" },
  "warnings": [],
  "items": [
    {
      "id": "evt-uuid",
      "item_type": "calendar_event",
      "event_source": "local",
      "calendar_id": "cal-local-uuid",
      "title": "Reunión de equipo",
      "description": "Sprint planning",
      "location": "Sala A",
      "all_day": false,
      "starts_at_utc": "2026-12-15T14:00:00Z",
      "ends_at_utc": "2026-12-15T15:00:00Z",
      "timezone": "America/Argentina/Cordoba",
      "local_start": "2026-12-15T11:00:00-03:00",
      "local_end": "2026-12-15T12:00:00-03:00",
      "dst_adjustment": null,
      "status": "confirmed",
      "is_recurring": false,
      "is_cancelled": false,
      "links": [
        { "entity_type": "project", "entity_id": "proj-uuid", "title": "Proyecto X" }
      ],
      "href": "#/calendar"
    },
    {
      "id": "evt-all-day-uuid",
      "item_type": "calendar_event",
      "event_source": "local",
      "calendar_id": "cal-local-uuid",
      "title": "Confirma entrega",
      "all_day": true,
      "start_date": "2026-12-18",
      "end_date": "2026-12-18",
      "status": "confirmed",
      "is_recurring": false,
      "is_cancelled": false,
      "links": [],
      "href": "#/calendar"
    },
    {
      "id": "task-uuid",
      "item_type": "task_due",
      "event_source": null,
      "title": "Entregar informe",
      "due_date": "2026-12-20",
      "priority": "high",
      "status": "pending",
      "project_id": "proj-uuid",
      "project_name": "Proyecto X",
      "href": "#/tasks"
    },
    {
      "id": "habit-uuid:2026-12-15",
      "item_type": "habit_scheduled",
      "event_source": null,
      "habit_id": "habit-uuid",
      "habit_name": "Ejercicio",
      "date": "2026-12-15",
      "scheduled": true,
      "entry_status": "completed",
      "entry_value": 30.0,
      "href": "#/habits"
    }
  ]
}
```

**Reglas de ítem:**

- `item_type` es el **tipo de ítem** (`calendar_event` | `task_due` | `habit_scheduled`); `event_source` es la **procedencia del evento** (`local` | `ics` | `google`, o `null` en los ítems derivados). No existe `source_type` en la respuesta (C6/A4).
- `calendar_event` (evento propio): incluye `calendar_id`, `all_day`; si `all_day=false` incluye `starts_at_utc`/`ends_at_utc`/`timezone`/`local_start`/`local_end` (convertidos a la zona del usuario con `app.core.clock.get_timezone`) y `dst_adjustment` (`null` | `gap_forward` | `ambiguous_first`, §7 del diseño); si `all_day=true` incluye `start_date`/`end_date` (fin **inclusive**) y no campos UTC. `links` resuelve títulos; los vínculos a entidades ya eliminadas **no pueden existir** por la purga transaccional (§11 del diseño; el filtrado en lectura es red de seguridad secundaria).
- `task_due` (derivado de `tasks`): `due_date` dentro de la ventana; `status` permite a la UI atenuar completadas. Sin hora ni duración.
- `habit_scheduled` (derivado de `habits` + `habit_entries`): solo hábitos `active` con `is_scheduled(day)` verdadero; `entry_status`/`entry_value` son `null` si no hay registro. `id` compuesto `"{habit_id}:{date}"` (no es una entidad persistida); `habit_id` es el UUID del hábito.
- `is_recurring`/`is_cancelled` existen desde Stage 3; en Stage 2 siempre `false`. La cancelación de un evento propio se expresa con **`status="cancelled"`** (la UI marca el evento como cancelado a partir de `status`).
- `dst_adjustment`: el backend **aplica** la política DST al normalizar (`gap_forward`/`ambiguous_first`, §7.5), pero **en Stage 2 el valor informado es siempre `null`**: el ajuste se informa por ocurrencia desde Stage 3 (§18 de `DESIGN_TASK.md`). No hay columna que lo persista en `0007`.
- **`warnings[]`** (nivel raíz, desde Stage 3): advierte expansiones truncadas por guardas u otras situaciones que el cliente debe mostrar; en Stage 2 siempre `[]`. Nunca se trunca en silencio. Ejemplo (Stage 3+, no vacío):

```json
"warnings": [
  { "event_id": "evt-uuid", "reason": "recurrence_truncated" }
]
```
- Orden: fecha local, todo el día primero, hora de inicio, `item_type`, título. Los ítems derivados (`task_due`, `habit_scheduled`) no tienen hora: se ordenan al inicio de su día (00:00) y, entre ellos, por `item_type` (`task_due` antes que `habit_scheduled`) y título.

### Nota CAL-003 (2026-12-04) — destino de los vínculos

El contrato de **respuesta** no cambia: `links` sigue siendo la lista de `{entity_type, entity_id, title}` resuelta por el backend y `href` sigue siendo el campo **informativo** del ítem (`#/calendar`, `#/tasks`, `#/habits`).

Lo que cambia es **cómo la UI compone el destino de un vínculo**: desde CAL-003, el cliente construye la ruta **por entidad** a partir de `entity_type` + `entity_id`:

| `entity_type` | Destino en la UI |
|---|---|
| `project` | `#/projects/{entity_id}` |
| `task` | `#/tasks/{entity_id}` |
| `habit` | `#/habits/{entity_id}` |

Motivo: el `href` del backend apunta a la **sección** (sin identificador) y no puede abrir la entidad concreta. El `href` del backend se conserva como **fallback documentado** para tipos de vínculo desconocidos. No se añadió ningún campo a la API ni se cambió ningún endpoint; el editor de vínculos consume `GET /api/v1/tasks`, `GET /api/v1/projects` y `GET /api/v1/habits` y envía el conjunto completo en `links` al crear o editar (`POST`/`PATCH`), con la semántica de reemplazo por conjunto ya definida en §5 de este documento.

El **modo de solo lectura** del editor se decide con el `is_read_only` del calendario (§8): la UI abre el evento en modo consulta cuando su `calendar_id` aparece con `is_read_only: true` en `GET /api/v1/calendar/calendars`. El campo ya existía en Stage 2; CAL-003 solo lo consume en el cliente.

---

## 3. `POST /api/v1/calendar/events` → `201`

### Evento con horario (bloque de trabajo o cita)

```json
{
  "calendar_id": "cal-local-uuid",
  "title": "Bloque de enfoque",
  "description": "Trabajo profundo",
  "location": null,
  "all_day": false,
  "starts_at_utc": "2026-12-15T14:00:00Z",
  "ends_at_utc": "2026-12-15T16:00:00Z",
  "timezone": "America/Argentina/Cordoba",
  "links": [
    { "entity_type": "task", "entity_id": "task-uuid" }
  ]
}
```

**Alternativa local (P2-9):** en lugar del par UTC, se puede enviar el **juego local completo** — `local_start` + `local_end` + **`timezone` obligatorio** (hora de pared con offset en la zona indicada):

```json
{
  "calendar_id": "cal-local-uuid",
  "title": "Bloque de enfoque",
  "all_day": false,
  "local_start": "2026-12-15T11:00:00-03:00",
  "local_end": "2026-12-15T13:00:00-03:00",
  "timezone": "America/Argentina/Cordoba"
}
```

El backend normaliza a `starts_at_utc`/`ends_at_utc` (reglas DST `gap_forward`/`ambiguous_first`, §7.5 del diseño) y persiste `timezone`. **Juegos mutuamente excluyentes:** juego local incompleto (sin `timezone` o sin un extremo) o mezcla con el par UTC → `400 Campos locales incompletos: se requiere local_start, local_end y timezone` / `400 Campos de fecha incompatibles con el tipo de evento`. All-day no usa esta alternativa.

### Evento de día completo

```json
{
  "calendar_id": "cal-local-uuid",
  "title": "Día de campeonato",
  "all_day": true,
  "start_date": "2026-12-18",
  "end_date": "2026-12-20"
}
```

### Con recurrencia (disponible desde Stage 3)

```json
{
  "calendar_id": "cal-local-uuid",
  "title": "Reunión semanal",
  "all_day": false,
  "starts_at_utc": "2026-12-15T14:00:00Z",
  "ends_at_utc": "2026-12-15T15:00:00Z",
  "timezone": "America/Argentina/Cordoba",
  "rrule": "FREQ=WEEKLY;INTERVAL=1;BYDAY=MO,WE,FR",
  "links": []
}
```

### Respuesta `201`

Objeto evento con `id`, `created_at`, `updated_at` y la misma forma que el ítem `calendar_event` de `/range` (incluyendo `links` resueltos y `event_source: "local"`). `source_id` no existe en el contrato (A4).

### Validaciones (ver §6 del diseño)

| Condición | Código | `detail` (ejemplo) |
|---|---|---|
| `title` vacío o solo espacios | 422 | Validación de Pydantic |
| `calendar_id` inexistente | 404 | `Calendario no encontrado` |
| `all_day=false` sin `starts_at_utc`/`ends_at_utc` | 422 | Validación de Pydantic |
| `ends_at_utc <= starts_at_utc` | 400 | `La fecha de fin debe ser posterior a la de inicio` |
| `all_day=true` sin `start_date`/`end_date` | 422 | Validación de Pydantic |
| `end_date < start_date` | 400 | `La fecha de fin debe ser posterior o igual a la de inicio` |
| Campos mezclados (UTC con `all_day=true`, o fechas con `all_day=false`) | 400 | `Campos de fecha incompatibles con el tipo de evento` |
| `timezone` no es IANA válida | 400 | `Zona horaria inválida` |
| Juego local incompleto (`local_start`/`local_end` sin `timezone`, o extremo faltante) | 400 | `Campos locales incompletos: se requiere local_start, local_end y timezone` |
| Mezcla de juegos (par UTC junto con `local_start`/`local_end`) | 400 | `Campos de fecha incompatibles con el tipo de evento` |
| `links[].entity_type` fuera de `task`/`project`/`habit` | 400 | `Tipo de entidad vinculada no soportado` |
| Entidad vinculada inexistente | 400 | `La entidad vinculada no existe` |
| Offset de `local_start`/`local_end` que no coincide con la zona indicada | 400 | `El offset de local_start/local_end no coincide con la zona indicada` |
| `rrule` presente (Stage 2 no expande recurrencias) | 400 | `Regla de recurrencia no soportada: la recurrencia estará disponible en Stage 3` |
| `rrule` fuera del subconjunto o `COUNT`+`UNTIL` juntos (Stage 3) | 400 | `Regla de recurrencia no soportada: <motivo>` |

> **Stage 2 y `rrule`:** aunque la columna `rrule` existe desde `0007`, el servicio **rechaza** cualquier regla enviada (POST y PATCH) con `400 Regla de recurrencia no soportada`: la API no puede expandirla todavía y no debe perder la intención en silencio. La activación llega en Stage 3.

---

## 3.5 `GET /api/v1/calendar/events` → `200` (Stage 2)

Listado de los eventos propios con filtro opcional por ventana local.

### Parámetros de consulta

| Param | Tipo | Obligatorio | Reglas |
|---|---|---|---|
| `from` | `YYYY-MM-DD` | no | Fecha local de inicio (inclusive) |
| `to` | `YYYY-MM-DD` | no | Fecha local de fin (inclusive); `from <= to` si vienen ambos |

- El filtro usa la **misma regla de solapamiento que `/range`** (§7.4 del diseño): un evento que empieza antes de la ventana pero la solapa **sí** aparece.
- Solo se listan eventos de calendarios **visibles** (`is_visible=true`), igual que en `/range`.
- Respuesta `200`: arreglo de eventos con la misma forma que `GET /calendar/events/{id}` (incluye `links` resueltos), ordenados por fecha local, todo el día primero y hora de inicio.
- Errores: `400` formato de fecha inválido o `from > to`.

---

## 4. `GET /api/v1/calendar/events/{id}` → `200` · `404` (`Evento no encontrado`)

Devuelve el evento con `links` resueltos. Mismo objeto que la respuesta de creación.

## 5. `PATCH /api/v1/calendar/events/{id}` → `200` · `400` · `404`

Actualización parcial sobre el **estado final combinado** (A2):

1. `estado_final = evento_persistido ← campos_recibidos` (los campos ausentes conservan su valor actual; `null` explícito limpia `description`/`location`; `links` se reemplaza como conjunto —`[]` lo vacía—; no se admite cambiar `calendar_id`).
2. **Todas** las validaciones se ejecutan sobre `estado_final`, no sobre el payload parcial: un PATCH que solo cambia `title` en un evento all-day no exige campos UTC.
3. **Cambio de `all_day`:** se exige el juego completo del tipo destino y el servidor anula el par opuesto — `true` ⇒ `start_date`/`end_date` (se borran `starts_at_utc`/`ends_at_utc`); `false` ⇒ `starts_at_utc`/`ends_at_utc` (se borran `start_date`/`end_date`). Enviar ambos pares ⇒ `400`.
   - **`timezone` al cambiar de tipo (P1-2):** al pasar a `all_day=true` el servidor **descarta** `timezone`; al pasar a `all_day=false`, si el payload no la trae, la fija en **`get_timezone(db)`** (zona del usuario). `timezone` enviada en un PATCH que no cambia `all_day` se valida y persiste normalmente.
   - **Juego local en PATCH (P2-9):** `local_start`/`local_end` + `timezone` obligatoria también es alternativa válida en PATCH, con las mismas reglas de exclusión, normalización y DST del POST (§3). Juego local incompleto o mezclado ⇒ `400`.
4. **Bloqueo de cambio de `timezone` con overrides (P1-3):** si el evento tiene filas en `calendar_occurrence_overrides`, un PATCH que **cambie** `timezone` ⇒ `400 No se puede cambiar la zona: el evento tiene ocurrencias modificadas`. Mismo valor actual ⇒ no-op aceptado. El bloqueo aplica mientras exista al menos una fila (cancelar/mover todas no desbloquea retroactivamente).
5. `updated_at` se regenera en backend y se registra `calendar_event.updated` con los campos cambiados. Los campos reportados son los **persistidos** (`title`, `starts_at_utc`, `links`…), no las claves del request (`local_start`): `{"changed_fields": [...]}`. PATCH vacío ⇒ `200` con el recurso actual, **sin** evento de actividad; un PATCH cuyos valores no cambian nada tampoco escribe ni registra actividad.
6. Sin bloqueo optimista: última escritura gana (consistente con la API existente).

### Errores de validación en PATCH

| Condición | Código | `detail` (ejemplo) |
|---|---|---|
| `all_day` cambiado sin juego completo del tipo destino | 400 | `Faltan campos de inicio y fin para un evento con horario` |
| Ambos pares de fechas presentes (UTC y fechas locales) | 400 | `Campos de fecha incompatibles con el tipo de evento` |
| `ends_at_utc <= starts_at_utc` o `end_date < start_date` | 400 | `La fecha de fin debe ser posterior a la de inicio` |
| `timezone` no es IANA válida | 400 | `Zona horaria inválida` |
| Cambio de `timezone` con overrides existentes (P1-3) | 400 | `No se puede cambiar la zona: el evento tiene ocurrencias modificadas` |
| Juego local incompleto / mezclado con UTC (P2-9) | 400 | `Campos locales incompletos: se requiere local_start, local_end y timezone` / `Campos de fecha incompatibles con el tipo de evento` |
| `links[].entity_type` no soportado / entidad inexistente | 400 | `Tipo de entidad vinculada no soportado` / `La entidad vinculada no existe` |
| `rrule` fuera del subconjunto (Stage 3) | 400 | `Regla de recurrencia no soportada: <motivo>` |
| Campo con tipo mal formado (p. ej. `all_day: "sí"`) | 422 | Validación de Pydantic |
| Evento inexistente | 404 | `Evento no encontrado` |

> Nota: la presencia condicional **no** puede exigirse en el modelo Pydantic parcial, por eso se emite como `400` desde el servicio; el `422` queda solo para tipos/valores mal formados.

## 6. `DELETE /api/v1/calendar/events/{id}` → `204` · `404`

Borrado físico. Borra en la misma transacción sus `calendar_event_links` y (Stage 3) `calendar_occurrence_overrides`. Registra `calendar_event.deleted`.

---

## 7. Endpoints de recurrencia (Stage 3)

### `POST /api/v1/calendar/events/{id}/occurrences/{date}/cancel` → `200`

- `{date}`: fecha local `YYYY-MM-DD` de la ocurrencia (en la zona del evento; para all-day, la fecha de inicio de la ocurrencia en la serie).
- Crea/actualiza un override con `is_cancelled=true`. **Idempotente**: repetir la llamada devuelve `200` sin error.
- Respuesta: el objeto común de abajo, con `is_cancelled: true` y todos los campos nuevos en `null`.
- Errores: `404` evento inexistente; `400` `El evento no es recurrente` o `Fecha sin ocurrencia en esa recurrencia`.

### `POST /api/v1/calendar/events/{id}/occurrences/{date}/move` → `200`

El tipo de la ocurrencia **hereda** el del evento: no se mueve una ocurrencia a otro formato.

**Evento con horario (`all_day=false`):**

```json
{
  "starts_at_utc": "2026-12-17T15:00:00Z",
  "ends_at_utc": "2026-12-17T16:00:00Z"
}
```

**Evento de día completo (`all_day=true`):**

```json
{
  "start_date": "2026-12-17",
  "end_date": "2026-12-17"
}
```

- `{date}` es la fecha **original** de la ocurrencia (clave del override). `new_end >= new_start`.
- `400` si el rango es inválido, si la fecha no corresponde a una ocurrencia, si el evento no es recurrente o si se envían campos del tipo opuesto (mezclar pares UTC y de fechas ⇒ `Campos de fecha incompatibles con el tipo de evento`).
- Idempotente con los mismos valores.

**Respuesta (común a cancel y move, discriminada por `all_day`):**

```json
{
  "event_id": "evt-uuid",
  "occurrence_date": "2026-12-17",
  "all_day": false,
  "is_cancelled": false,
  "new_starts_at_utc": "2026-12-17T15:00:00Z",
  "new_ends_at_utc": "2026-12-17T16:00:00Z",
  "new_start_date": null,
  "new_end_date": null
}
```

- **Timed:** `new_starts_at_utc`/`new_ends_at_utc` con valor; `new_start_date`/`new_end_date` en `null`.
- **All-day:** `new_start_date`/`new_end_date` con valor; los campos UTC en `null`.
- En cancelaciones todos los campos nuevos son `null`.

---

## 8. `GET /api/v1/calendar/calendars` → `200` (Stage 2)

```json
[
  {
    "id": "cal-local-uuid",
    "name": "Local",
    "color": "#3A9B8C",
    "kind": "local",
    "is_visible": true,
    "is_read_only": false
  }
]
```

## 9. Gestión de calendarios y fuentes (Stage 4/5 — contrato previo)

| Endpoint | Body principal | Respuesta | Errores |
|---|---|---|---|
| `POST /calendar/calendars` | `{name, color, kind}` | `201` calendario | 400 color/kind inválidos |
| `PATCH /calendar/calendars/{id}` | `{name?, color?, is_visible?}` | `200` | 404 |
| `DELETE /calendar/calendars/{id}` | — | `204` | 409 `El calendario tiene eventos` (RESTRICT) |
| `POST /calendar/sources/ics` | `{calendar_id, url}` | `201` fuente | 400 URL no permitida (esquema/IP); 404 calendario |
| `POST /calendar/sources/{id}/refresh` | — | `200 {imported, updated, removed, errors, warnings[]}` | 400 fuente inválida o feed inválido; 409 fuente deshabilitada |
| `DELETE /calendar/sources/{id}` | — | `204` | 404 |
| `POST /calendar/sources/google/auth` | — | `200 {authorize_url, state}` | 400 configuración incompleta |
| `GET /calendar/sources/google/callback` | query `code`+`state` o `error`+`state` | `302` a `/#/calendar?source=connected` (o `200` JSON) | 400 `state` inválido; `302 ?source=denied`; 502 fallo de intercambio (§12) |

Notas de diseño (detalle en `DESIGN_TASK.md`): refresco **manual** (sin planificador residente), ICS **solo lectura** y Google **solo lectura** (P3), sin escritura remota. La identidad remota vive **solo** en `calendar_external_refs` (`(source_id, remote_uid)` único); `calendar_events` no tiene `source_id` (A4/C12). Los eventos importados con componentes no soportados se guardan con `import_warnings` y el refresh los reporta en `warnings[]` (B4).

**`errors` vs `warnings[]` en el refresh (P2-7):**

- **`errors`** = fallo que **impide procesar** el evento (feed ilegible, componente sin `UID`/`DTSTART` o fechas ilegibles): el evento no se importa; se cuenta y el resto del feed continúa.
- **`warnings[]`** = evento **procesado con limitaciones** (o omitido por política de warning): entradas `{code, detail?, event_id?}` con los códigos del catálogo `DESIGN_TASK.md` §13.2.5 (`unsupported_rrule`, `unsupported_recurrence_id`, `unsupported_rdate`, `unknown_tzid`…).
- Ambos pueden coexistir en la misma respuesta; `import_warnings` persiste solo en eventos que sí se importaron.

---

## 10. Eventos de actividad

En la misma transacción que el cambio de dominio (`app.db.activity.record_event`), con `entity_type="calendar_event"` (o `calendar_source` en Stage 4+):

| `event_type` | Momento | `metadata_json` |
|---|---|---|
| `calendar_event.created` | Creación | `{all_day, has_links}` |
| `calendar_event.updated` | PATCH | `{changed_fields: [...]}` (sin valores) |
| `calendar_event.deleted` | DELETE | `{}` |
| `calendar_occurrence.cancelled` | Cancelar ocurrencia (Stage 3) | `{occurrence_date}` |
| `calendar_occurrence.moved` | Mover ocurrencia (Stage 3) | `{occurrence_date}` |
| `calendar_source.refreshed` | Refresh manual (Stage 4+) | `{imported, updated, removed, errors, warnings}` |

Nunca se incluye `description`, `location` ni contenido de notas (regla de `activity_events`). Los valores de `changed_fields` son nombres de campo, no datos (P2-10).

---

## 11. Errores: forma y códigos

| Código | Uso |
|---|---|
| 400 | Regla de negocio violada (rangos, recurrencia, vínculos, URL, presencia condicional en PATCH, `state` OAuth inválido) |
| 404 | Entidad inexistente (evento, calendario, fuente) |
| 409 | Conflicto de integridad (calendario con eventos, fuente deshabilitada) |
| 422 | Falla de validación Pydantic (tipos, campos mal formados) |
| 502 | Solo Stage 5: fallo en el intercambio de código OAuth con Google (§12); mensaje genérico sin exponer detalles remotos |

Envoltorio: `{"detail": "mensaje en español"}` — idéntico a `habits.py`, `dashboard.py`, etc. Sin códigos de error semánticos (la API existente no los usa; no se introduce un sistema nuevo en este módulo). Las respuestas `302` del callback OAuth (§12) no son errores HTTP: son redirecciones del navegador.

---

## 12. Callback de Google OAuth (Stage 5 — contrato previo, A5)

**`GET /api/v1/calendar/sources/google/callback`** — endpoint público de loopback al que Google redirige al navegador. No implementado en esta etapa.

### Parámetros de query

| Param | Uso | Validación |
|---|---|---|
| `code` | Éxito | Obligatorio junto con `state` |
| `state` | Anti-CSRF | Obligatorio; **de un solo uso**, TTL 10 min, ligado al flujo iniciado (PKCE `code_verifier`) |
| `error` | Denegación | P. ej. `access_denied`; va con `state` |
| `error_description` | Detalle remoto | **Nunca** se registra ni se refleja en la respuesta |

### Flujo

1. El cliente llama `POST /calendar/sources/google/auth`, recibe `authorize_url` + `state` y abre el navegador.
2. Google redirige a `GET .../callback?code=...&state=...`.
3. **Validación de `state`:** firma/frescura/unicidad; se consume al usarlo.
   - Inválido, expirado o reutilizado → `400` con página HTML `Estado OAuth inválido`.
   - `error=access_denied` → `302` a `/#/calendar?source=denied`.
4. **Intercambio del código** en backend contra el token endpoint (el navegador nunca ve tokens): `code`, `redirect_uri` **fija pre-registrada** `http://127.0.0.1:8000/api/v1/calendar/sources/google/callback` (P1-5; el servidor debe escuchar en `127.0.0.1:8000`), `client_id`/`client_secret` (Phase 14) y `code_verifier`.
5. **Persistencia segura:** tokens cifrados en reposo (mecanismo Phase 14, P4), nunca en logs, ni en `activity_events`, ni en exportación; se crea/actualiza `calendar_sources` (`kind=google`).
6. **Respuesta final:** `302` a `http://127.0.0.1:8000/#/calendar?source=connected`; si la petición trae `Accept: application/json` → `200 {"source_id": "...", "status": "connected"}`.
7. **Errores:** `400` `state` inválido · `302 ?source=denied` · `502` fallo del intercambio (mensaje genérico, sin códigos semánticos). **Nunca** `code`, tokens ni `error_description` en URL, logs o cuerpo.

### Restricciones

Stage 5 permanece **bloqueado** hasta P2 (ya prerrequisito de Stage 2) y Phase 14 (P4). Alcance de solo lectura (P3): el callback no habilita escritura hacia Google.

---

## 13. Versionado de la exportación JSON (`EXPORT_FORMAT_VERSION`) — P2-11

Los endpoints de calendario **no** exponen `format_version`: el versionado afecta a `GET /api/v1/export`, que **no cambia de contrato** pero cuya **forma** cambia cuando el calendario añade tablas. `DESIGN_TASK.md` §17 es la referencia canónica.

| Estado | `EXPORT_FORMAT_VERSION` | Tablas de calendario en la exportación |
|---|---|---|
| **Pre-Stage 2** | **2** | Ninguna (versión vigente antes de CAL-002 Stage 2: `EXPORT_FORMAT_VERSION = 2` en `backend/app/modules/data_service.py`) |
| **Stage 2 (vigente)** | **3** | `calendars`, `calendar_events`, `calendar_event_links` |
| **Stage 3** | **4** | `calendar_occurrence_overrides` |
| **Stage 4 / Stage 5** | **5** | `calendar_sources`, `calendar_external_refs`, columna `import_warnings` (Stage 5 no añade tablas: **mantiene 5**) |

- **Responsabilidad de implementación (P2-11):** el cambio de la constante en `data_service.py` y la actualización de `verify_acceptance.py` / `backend/tests/test_export.py` **pertenecen a la tarea de implementación de cada etapa** (3 en Stage 2, 4 en Stage 3, 5 en Stage 4).
- **Stage 2 aplicado (2026-12-03):** `EXPORT_FORMAT_VERSION = 3` en `backend/app/modules/data_service.py`; `verify_acceptance.py` y `backend/tests/test_export.py` alineados a 3 (con cobertura del contenido de `calendar_events` y `calendar_event_links`).
- **Sin credenciales en la exportación:** en Stage 5 los tokens cifrados de Google **nunca** se exportan en claro (restricción de §15 del diseño; §12 de este documento).
