# ADR-004: Calendar Engine propio de LifeOS

- **Fecha:** 2026-12-02 (Stage 2 implementado el 2026-12-03)
- **Estado:** Aceptada (arquitectura aprobada; **Stage 2 implementado y en REVIEW**; P8 resuelta 2026-12-03)
- **Decidido por:** Product Owner
- **Archivo:** `docs/factory/decisions/ADR-004-calendar-engine.md`
- **Relacionado con:** `ARCHITECTURE.md`, `DATABASE.md`, `REQUIREMENTS.md`, `ROADMAP.md`
- **Diseño detallado:** `docs/factory/work/CAL-002/DESIGN_TASK.md` · `docs/factory/work/CAL-002/API_CONTRACTS.md`
- **Estado de la implementación:** `docs/factory/work/CAL-002/HANDOFF.md`
- **Auditoría previa:** `docs/research/CAL-001-calendar-audit.md`

### Estado en cuatro planos

| Plano | Estado |
|---|---|
| **Decisión arquitectónica** | **Aceptada por el PO** (2026-12-02: D1, D2, D3 + complementarias) |
| **Diseño técnico** | **Consolidado** tras la revisión técnica de CAL-002 (correcciones A1–A5, B1–B4) |
| **Requisitos (P2)** | **Aplicado 2026-12-03:** `REQUIREMENTS.md` define FR-CAL-01 a FR-CAL-07 (§3.10) y §6 ya no excluye el calendario local |
| **Migración `0007`** | **Creada, verificada en base temporal y aplicada en la base de Evolution** (2026-12-03; `backend/migrations/versions/0007_calendar_core.py`). La base de **Mind no se toca** |
| **Aislamiento de bases** | **Wrapper `scripts/evolution.ps1`** (2026-12-03): fija `LIFEOS_DATABASE_URL` hacia `%LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db`, verifica que no sea la base de Mind y **restaura las variables previas al terminar** (P8 P1-1); `conftest.py` elimina la URL y verifica la base temporal; documentado en `DATABASE.md` §10 |
| **Revisión independiente (P8)** | **Resuelta 2026-12-03** — veredicto **APPROVED WITH OBSERVATIONS**; hallazgos P1-1/P1-2/P2-1…P2-5 **remediados** (wrapper, `conftest.py`, `test_habits.py` y documentación) |
| **Implementación Stage 2** | **Implementada 2026-12-03** (módulo `calendar`, endpoints, UI `#/calendar`, exportación v3, purga transaccional) y **en REVIEW**: pendiente la aceptación del PO. Stage 3+ sin implementar |

## Contexto

LifeOS no tiene calendario. Solo existen la cuadrícula de consistencia de hábitos (Fase 7) y `tasks.due_date` como fecha local sin hora. El Product Owner solicitó un sistema temporal capaz de: mostrar eventos de día completo y con hora, bloques de trabajo asociados a tareas, vistas diaria/semanal/mensual, eventos propios y vinculados a entidades, una proyección unificada de tareas + hábitos + eventos, y navegación principal `#/calendar`, con arquitectura preparada para sincronización ICS/Google y con recurrencias.

La auditoría CAL-001 evaluó cuatro alternativas externas y ninguna se adapta sin violar restricciones: mitra (AGPL-3.0, runtime Node/esbuild, reemplaza el modelo existente), keeper.sh (AGPL-3.0, Postgres+Redis+Caddy, 4–5 servicios), fullcalendar (requiere bundler + Preact) y luna (sin licencia, Go+Postgres, recurrencia incompleta). Además, `REQUIREMENTS.md` §6 excluye hoy las integraciones con terceros, y la arquitectura prohíbe dependencias nuevas, procesos residentes y microservicios sin aprobación.

## Decisión

Construir un **Calendar Engine propio** en `backend/app/modules/calendar/` como sistema temporal transversal, con las decisiones aprobadas por el Product Owner el 2026-12-02:

- **D1 — Alcance funcional FULL:** eventos de día completo, eventos con hora de inicio y duración, bloques de trabajo asociados a tareas, vistas **diaria, semanal y mensual**, eventos independientes y vinculados a entidades, proyección unificada y navegación principal `#/calendar` (sin impedir vistas contextuales desde Home, Tasks y Projects).
- **D2 — Sincronización ICS + Google:** prioridad (1) motor interno, (2) importación ICS de solo lectura, (3) Google Calendar. **Google es de solo lectura (P3 aprobada)**; la escritura bidireccional no está aprobada. CalDAV y Microsoft quedan **diferidos como extensiones futuras (P7)**: fuera de alcance actual, sin dependencias ni diseño específico. No se implementa ningún adaptador en esta etapa; la arquitectura define puertos y contratos. Credenciales, OAuth y secretos → **Phase 14 (P4)** con análisis de seguridad.
- **D3 — Recurrencias en Stage 3:** subconjunto RRULE con `FREQ` (DAILY, WEEKLY, MONTHLY, YEARLY), `INTERVAL`, `BYDAY`, `BYMONTHDAY`, `COUNT`, `UNTIL`, más excepciones, exclusiones, modificación de ocurrencias individuales, expansión por rango, zonas horarias, DST y límites de expansión. No ampliar el estándar sin justificación.

**Principios estructurales:**

- **Proyectar, no duplicar:** una fuente de verdad por módulo. Las tareas se proyectan por `due_date` y los hábitos vía `scheduling.is_scheduled()`; jamás se copian a `calendar_events`.
- **UTC canónico + fechas locales:** instantes en `YYYY-MM-DDTHH:MM:SSZ` (longitud fija), fechas de calendario en `YYYY-MM-DD`, zona IANA por evento, con `app/core/clock.py` como única fuente de tiempo.
- **Semántica COUNT/EXDATE per RFC 5545 (P1-6):** `COUNT` limita las ocurrencias **generadas por la `RRULE`** desde `DTSTART`; `exdate` excluye **después** y nunca reduce el presupuesto de `COUNT`. El algoritmo de salto acumula períodos sin filtrar `exdate` (detalle y caso de prueba en `DESIGN_TASK.md` §12.2/§16).
- **Entrada local de eventos con horario (P2-9):** `local_start`/`local_end` + `timezone` obligatorio son una **alternativa completa** a `starts_at_utc`/`ends_at_utc`; juegos incompletos o mezclados se rechazan con `400` y el backend normaliza con las reglas DST aprobadas (§7.5 del diseño).
- **Sin dependencias nuevas en el núcleo:** stdlib (`datetime`, `zoneinfo`); sin bundler, sin framework JS, sin servicios residentes, sin webhooks.
- **Puertos para integraciones:** contrato `CalendarSource` en `ports.py`; los adaptadores (Stage 4/5) se cargan solo cuando exista una fuente configurada.
- **Integridad transaccional de vínculos (P5):** `calendar_event_links` es polimórfica sin FK; al borrar una entidad, el servicio dueño purga sus referencias en la **misma transacción** vía `calendar/links.py`, sin dependencias circulares.
- **Una sola identidad remota (A4):** la identidad de recursos externos vive únicamente en `calendar_external_refs`; `calendar_events` no guarda `source_id` duplicado. `sequence` es **`INTEGER`** (RFC 5545: comparación aritmética, no lexicográfica — P1-4) y `content_hash` es **SHA-256 hex de 64 caracteres** del cuerpo VEVENT normalizado (P2-5).
- **Invariantes en la BD, no solo en código (P1-1):** las migraciones declaran `CHECK` constraints para `calendars.kind`, `calendar_events.source_type` y `calendar_sources.provider` (catálogo `local/ics/google/caldav/microsoft`), además de los CHECKs de pares temporales; `service.py` revalida por legibilidad del error.
- **Zona bloqueada con overrides (P1-3):** un evento con filas en `calendar_occurrence_overrides` no puede cambiar `timezone` (`400`), porque cada `occurrence_date` está anclada a la zona original.
- **`redirect_uri` de Google fija (P1-5):** `http://127.0.0.1:8000/api/v1/calendar/sources/google/callback` pre-registrada; el servidor escucha en `127.0.0.1:8000` (sin puertos dinámicos).
- **Catálogo cerrado de `import_warnings` (P2-2):** códigos prefijados documentados en `DESIGN_TASK.md` §13.2.5 para que la UI pueda mapearlos a mensajes.

**Plan de etapas:** Stage 1 (diseño, este ADR) → Stage 2 (núcleo, migración `0007`; **implementado y en REVIEW el 2026-12-03**, con P2 aplicada, P8 resuelta y `0007` aplicada en la base de Evolution) → Stage 3 (recurrencia + widget, migración `0008`; **requiere autorización propia**) → Stage 4 (ICS de solo lectura, migración `0009`; bloqueado por P1) → Stage 5 (Google de **solo lectura**; bloqueado por Phase 14/P4). Cada etapa con migración requiere aprobación explícita. **Integración con `product/mind-core`:** prevista la revisión de merge `0011_merge_calendar_mind` (`down_revision = ("0007_calendar_core", "0010_repair_mind_canvas_schema")`), **sin crear todavía**; reglas de resolución de conflictos en `DATABASE.md` §10 (P8 P1-2).

**Versionado de la exportación JSON (`EXPORT_FORMAT_VERSION`, P2-11):** la versión vigente antes de Stage 2 era `2`; **Stage 2 la sube a `3`** (`calendars`, `calendar_events`, `calendar_event_links` — aplicada el 2026-12-03 en `backend/app/modules/data_service.py`, con `verify_acceptance.py` y `test_export.py` alineados). Cada etapa que añade tablas al calendario sube la versión **una unidad**, porque cambia la forma de la exportación: **Stage 3 → 4** (`calendar_occurrence_overrides`), **Stage 4/5 → 5** (`calendar_sources`, `calendar_external_refs`, `import_warnings`; Stage 5 no añade tablas y **mantiene 5**). Detalle en `DESIGN_TASK.md` §17 y `API_CONTRACTS.md` §13.

## Alternativas descartadas

- **Adoptar mitra como base:** AGPL-3.0 (sin LICENSE en nuestro repo → contaminación de licencia), runtime Node/esbuild, reemplaza el modelo de datos existente, pre-1.0.
- **Integrar keeper.sh como servicio:** AGPL-3.0, Postgres + Redis + Caddy + 4–5 servicios residentes, incompatible con el monolito modular.
- **Usar fullcalendar para la UI:** exige bundler + Preact; solo resuelve render; plugins de recurrencia avanzada son aparte.
- **Adoptar luna:** sin licencia (todos los derechos reservados), recurrencia incompleta, Go + Postgres.
- **Materializar ocurrencias en tablas:** duplica datos; el patrón de hábitos (proyectar, no duplicar) es el estándar de la casa.
- **Unificar tareas y eventos en una tabla:** viola una fuente de verdad por módulo y complica exportación y migraciones.
- **No construir calendario:** no satisface D1.

## Consecuencias

- **Positivas:** visión unificada sin duplicación; reutiliza patrones existentes (módulos, transacciones con `activity_events`, `zoneinfo`); sync futura sin acoplar el núcleo a proveedores; alcance acotado por etapas con criterios de aceptación.
- **Negativas:** esfuerzo propio (nada reutilizable de las alternativas externas); la recurrencia con DST es complejidad real; ICS/Google quedan diferidos respecto de una hipotética adopción rápida; cada etapa que añade tablas al calendario obliga a **subir `EXPORT_FORMAT_VERSION`** (2 → 3 → 4 → 5), lo que obliga a actualizar la constante y los checks de aceptación/exportación en esa misma etapa.
- **Riesgos:** expansión de recurrencia costosa (mitigada con ventana ≤ 366 días, salto directo a la ventana y guardas de 10.000 ocurrencias **por evento dentro de la ventana** / 100.000 períodos de offset `COUNT`, según §12.4); ~~`REQUIREMENTS.md` §6 desalineado con D1/D2~~ (**P2 aplicada 2026-12-03**: §3.10 con FR-CAL-01…07 y §6 ajustado); credenciales sin infraestructura hasta Phase 14 (P4); compatibilidad ICS parcial sin promesa total (política de componentes no soportados con `import_warnings` y catálogo de códigos en `DESIGN_TASK.md` §13.2.5); desviación entre `verify_acceptance.py` y la versión real de exportación (preexistente, ajena a CAL-002; se alinea en la implementación de Stage 2); el resto de riesgos en `DESIGN_TASK.md` §19.1.

## Contradicciones con la propuesta original

Documentadas en `DESIGN_TASK.md` §3 (C1–C12); prevalece la decisión del PO. Resumen: vista agenda **diferida** (C1/P6); etapa CalDAV eliminada — Stage 5 = Google (C2/P7); las tres vistas entran en Stage 2 (C3); Google requiere Phase 14 + requisitos antes de implementarse (C4); `REQUIREMENTS.md` ~~sin modificar~~ **actualizado con P2 (2026-12-03)** y **P2 como prerrequisito de Stage 2** (C5, resuelto); `source_type` de tabla limitado a `local/ics/google` y renombre de campos en `/range` a `item_type`/`event_source` (C6); vínculos suben a Stage 2 (C7); `rdate` eliminado (C8); `calendar_sync_runs` reemplazada por `activity_events` (C9); purga de vínculos transaccional (C10/P5); Google solo lectura (C11/P3); `calendar_events.source_id` eliminado (C12/A4).

## Autorización

- [x] Product Owner aprobó la **decisión arquitectónica** (2026-12-02: D1, D2, D3 + decisiones complementarias; 2026-12-02: plan de corrección de la revisión técnica con P3/P5 aplicadas y P6/P7 diferidas)
- [x] **P2 aplicado** (2026-12-03 por autorización del PO): `REQUIREMENTS.md` define FR-CAL-01 a FR-CAL-07
- [x] **Migración `0007` creada y verificada en base temporal** (2026-12-03)
- [x] **Reviewer revisó (P8)** — 2026-12-03, veredicto **APPROVED WITH OBSERVATIONS** (sin P0); hallazgos P1-1, P1-2, P2-1…P2-5 **remediados** el mismo día (`scripts/evolution.ps1`, `backend/tests/conftest.py`, `backend/tests/test_habits.py`, `verify_migrations.py`, `DATABASE.md`, este ADR, `DESIGN_TASK.md`, `API_CONTRACTS.md`; detalle en `docs/factory/decisions/log.md`)
- [x] **Autorización de implementación del Stage 2** (2026-12-03): el PO autorizó completar el Stage 2, incluida la creación y aplicación de `0007` en la base de Evolution (registro en `docs/factory/decisions/log.md`)
- [ ] Auditor verificó seguridad (aplica a Stage 4/5, no al Stage 2)
- [ ] **Aceptación del PO sobre el Stage 2 implementado** — pendiente (la tarea queda en REVIEW)

> Aprobado: la arquitectura, el diseño, P2, la creación/verificación de `0007`, el cierre de P8 con su remediación y **la implementación del Stage 2** (2026-12-03). **No** está aprobado: Stage 3+ (recurrencia, widget, ICS, Google) ni dependencias nuevas. Este ADR no autoriza dependencias.

## Notas

- **Stage 2 implementado (2026-12-03):** módulo `backend/app/modules/calendar/` (models/schemas/repository/service/projection/links), router `backend/app/api/v1/calendar.py` registrado en `main.py`, UI `frontend/assets/js/calendar.js` + `frontend/assets/css/calendar.css` con `#/calendar` (vistas día/semana/mes), exportación **v3** y purga transaccional de vínculos en `tasks`/`projects`/`habits`. Detalle y evidencia en `docs/factory/work/CAL-002/HANDOFF.md`.
- **Decisiones aprobadas:** P3 (Google solo lectura) y P5 (purga transaccional de vínculos).
- **Diferidas:** P6 (vista agenda) y P7 (CalDAV/Microsoft).
- **Aplicada:** P2 (`REQUIREMENTS.md`, 2026-12-03).
- **Resuelta:** P8 (revisión independiente 2026-12-03: **APPROVED WITH OBSERVATIONS**; remediación P1-1/P1-2/P2-1…P2-5 aplicada; ver `docs/factory/decisions/log.md`).
- **Pendientes:** P1 (parser ICS, Stage 4), P4 (secretos, Phase 14) y la **aceptación del Stage 2**. Detalle en `DESIGN_TASK.md` §19.2.
- **Integración con `product/mind-core`:** prevista `0011_merge_calendar_mind` (`down_revision = ("0007_calendar_core", "0010_repair_mind_canvas_schema")`), sin crear; resolución de conflictos de `verify_migrations.py` y `DATABASE.md` documentada en `DATABASE.md` §10 (P8 P1-2).
- Prohibido copiar código de mitra o keeper.sh (licencia AGPL); solo referencias de diseño.
