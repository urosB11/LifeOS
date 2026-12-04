# CAL-003 — Handoff (grillas vacías, editor de vínculos y deep links de Calendar)

**Estado:** REVIEW — QA propia; pendiente de aceptación del PO.
**Rama:** `product/lifeos-evolution` (sin cambio de rama ni de worktree)
**Base:** `92441d0` — **sin commit ni push** (entrega en el working tree, por instrucción expresa del PO).
**Alcance:** **solo frontend**. Sin backend, sin migraciones, sin cambios en los contratos de API, sin esquema SQLite, sin dependencias nuevas, sin recurrencia/ICS/Google/CalDAV ni integración con Mind (`0011_merge_calendar_mind` no se creó).

---

## 1. Estado de cada sprint

| Sprint | Alcance | Estado | Evidencia |
|---|---|---|---|
| **A — Grillas y estados vacíos** | 42 celdas en mes, 7 días en semana, panel diario intacto, aviso no destructivo, creación y navegación preservadas | **COMPLETO** | Casos A1–A6 + flujos F1/F10 |
| **B — Editor de vínculos** | Vínculos con tareas/proyectos/hábitos en alta y edición, múltiples, sin duplicados, quitables, persistentes, visibles en el detalle, tolerante a fallos, solo lectura | **COMPLETO** | Casos B1–B11 + flujos F2–F6 |
| **C — Deep links** | `#/tasks/{id}`, `#/habits/{id}`, `#/projects/{id}` desde el detalle, con carga, localización, apertura, resaltado y manejo de ids inexistentes | **COMPLETO** | Casos C1–C7 + flujos F7–F9 |
| **D — Integración, QA y documentación** | Suite completa, tests de Calendar, `node --check`, Ruff, `git diff --check`, 10 flujos de integración, QA visual en 3 viewports, documentación y entrega | **COMPLETO** | Ver §4, §5 y este HANDOFF |

**Cierre de los límites de CAL-002 §5:** «Sin UI para crear/quitar vínculos» → **resuelto** (Sprint B) y «Sin rutas por entidad para tareas y hábitos» → **resuelto** (Sprint C). CAL-002 sigue en REVIEW hasta la aceptación del PO; esta entrega no modifica su código.

---

## 2. Archivos modificados y creados

**Frontend — modificados por CAL-003**

- `frontend/assets/js/calendar.js` — Sprint A (banner `.cal-empty` en lugar del retorno temprano que destruía la grilla), Sprint B (editor de vínculos: catálogo único, chips, deduplicación, `links` en el payload, solo lectura, `restoreLinkFocus()`), Sprint C (`linkHref()` compone `#/tasks/{id}` y `#/habits/{id}` en el cliente); refinamiento visual: indicador de hora local, sincronización de anchos de grilla y limpieza del ciclo de vida.
- `frontend/assets/css/calendar.css` — `.cal-empty` (banner no destructivo), `.cal-links*` (editor de vínculos, incluidos los `[hidden] { display: none }` que evitan que la vista de solo lectura muestre los selectores), `.cal-readonly-notice`, altura/scroll del modal; tarjeta, toolbar, hover y alineación de grillas.
- `frontend/assets/js/app.js` — `route()` reconoce `#/tasks/{id}` y `#/habits/{id}` (`entityIdFromHash`), mantiene activo el enlace de su módulo y pasa el id a la vista; al entrar/salir de Calendar configura el marco y su cleanup.
- `frontend/assets/js/tasks.js` — `renderTasksView(container, apiBase, focusTaskId)`: abre el panel, localiza la fila y la resalta.
- `frontend/assets/js/habits.js` — `renderHabitsView(container, apiBase, focusHabitId)`: localiza la fila (`tr[data-id]`) y la resalta.
- `frontend/assets/js/projects.js` — resalta y desplaza hacia la ficha del proyecto tras cargar `#/projects/{id}`.
- `frontend/assets/css/app.css` — `.deep-link-focus` (resaltado discreto y sin animación).

**Documentación — nueva**

- `docs/factory/work/CAL-003/HANDOFF.md` (este archivo).

**Documentación — modificada**

- `docs/factory/work/WORK_QUEUE.md` — entrada CAL-003 en REVIEW.
- `docs/factory/work/CAL-002/API_CONTRACTS.md` — nota de contrato: el `href` por entidad se compone **en el cliente** (el `href` del backend se mantiene como fallback documentado).

> Los archivos de backend, las migraciones y `frontend/index.html` **no se tocaron en CAL-003**: forman parte de la entrega Stage 2 (CAL-002) que ya estaba en el working tree y se preservó intacta.

---

## 3. Funcionalidades implementadas

### Sprint A — grillas y estados vacíos

- `renderBody()` ya no hace un retorno temprano cuando el período no tiene ítems: **siempre** construye la rejilla y luego antepone el banner «Sin eventos en este período» con el botón **«Nuevo evento»** (`#cal-empty-new`), cableado al mismo formulario de alta.
- Mes: **42 celdas** siempre. Semana: **7 columnas** siempre. Día: **panel diario** siempre. El banner es informativo, no sustituye la estructura (no se usa `.empty-state`).
- La creación sigue funcionando en las tres vistas (clic en celda, clic en columna de semana/día) y la navegación entre meses, semanas y días conserva el período y la estructura.

### Sprint B — editor de vínculos

- Sección **«Vínculos»** en el modal de evento (alta y edición): selector de **tipo** (Tarea / Proyecto / Hábito) + selector de **entidad** + botón «Vincular».
- Las entidades disponibles se cargan **una sola vez por apertura** (`GET /api/v1/tasks`, `/api/v1/projects`, `/api/v1/habits` en paralelo); cambiar de tipo solo repinta el desplegable.
- **Chips** con etiqueta (`Tipo: Título`) y botón de quitar; **sin duplicados** por par `(tipo, id)`: las entidades ya vinculadas se excluyen del desplegable y el botón avisa «Ese vínculo ya está agregado».
- En **edición** los vínculos vienen **pre-hidratados**; al guardar se envía el conjunto completo en `links` (semántica de reemplazo ya soportada por el backend) y se recuperan al reabrir y tras recargar.
- El **detalle** del evento lista los vínculos con su `href` por entidad.
- **Errores**: si falla la carga de entidades, el formulario sigue operativo con un aviso («No se pudieron cargar las tareas. El resto del formulario sigue disponible.»); si falla el guardado, el modal permanece abierto con los datos escritos y el mensaje de error.
- **Solo lectura**: con `is_read_only` en el calendario, el formulario se abre en modo consulta (aviso «Calendario de solo lectura: este evento no se puede modificar.», controles deshabilitados, sin selectores ni botones de quitar, sin eliminación).
- **Teclado**: tras agregar o quitar un chip el foco vuelve a un control habilitado del editor (`restoreLinkFocus()`), de modo que **ESC** y la trampa de Tab del modal siguen funcionando.

### Sprint C — deep links

- El detalle del evento enlaza cada vínculo con su ruta por entidad: `#/projects/{id}`, `#/tasks/{id}`, `#/habits/{id}`.
- `route()` (`app.js`) reconoce las tres rutas, mantiene activo el enlace de navegación del módulo y delega el id a la vista.
- **Tarea**: se abre el panel de la tarea, la fila se localiza y se resalta (`.deep-link-focus`) con desplazamiento hasta ella.
- **Hábito**: se localiza la fila (`tr[data-id]`) y se resalta; el módulo queda en su sección.
- **Proyecto**: abre el detalle por `#/projects/{id}`, localiza la ficha resumen y la resalta (`.deep-link-focus`) con desplazamiento hasta ella.
- **Identificadores inexistentes**: aviso discreto (toast en Tareas, alerta en Hábitos) sin excepciones y permaneciendo en la sección.
- Funciona **tras recargar** la aplicación con el deep link en la barra de direcciones.

---

## 4. Tests ejecutados y resultados exactos

### 4.1 Suite de tests (wrapper de aislamiento `scripts/evolution.ps1`)

| Comando | Resultado |
|---|---|
| `& .\scripts\evolution.ps1 pytest -q` | **218 passed**, 2 warnings — 263,72 s |
| `& .\scripts\evolution.ps1 pytest tests/test_calendar.py -q` | **74 passed**, 2 warnings — 109,83 s |

> El wrapper elimina `LIFEOS_DATABASE_URL` y `backend/tests/conftest.py` fija un `LIFEOS_DATA_DIR` temporal: **las pruebas nunca tocan la base de Evolution ni la de Mind**. pytest emitió avisos de configuración de `pytest-asyncio`, `python_multipart` y `anyio` (sin fallos).

### 4.2 Comandos estáticos

| Comando | Resultado |
|---|---|
| `python -m ruff check app tests` (en `backend/`) | **All checks passed!** (exit 0) |
| `node --check` sobre los 9 JS de `frontend/assets/js/` | **9/9 OK** (`app.js`, `calendar.js`, `habit-entry.js`, `habits.js`, `home.js`, `notes.js`, `projects.js`, `settings.js`, `tasks.js`) |
| `git diff --check` | exit 0 (sin errores de whitespace; solo avisos de normalización LF/CRLF preexistentes) |
| `ruff check .` (general) | 29 hallazgos **preexistentes** en `migrations/env.py` y `migrations/versions/0001…0005` (archivos no modificados) + UP031 en `verify_acceptance.py` (línea idéntica a `HEAD`). Fuera de alcance de CAL-003. |

### 4.3 Conformidad caso-por-caso (QA E2E headless, base temporal)

Script `cal003_conf.cjs` (Edge headless + CDP) contra el servidor aislado `127.0.0.1:8123` con una **copia** de la base de Evolution y fixtures propios (`LIFEOS_DATA_DIR`/`LIFEOS_DATABASE_URL` temporales; `LIFEOS_ALLOWED_HOSTS` propio).

| Métrica | Resultado |
|---|---|
| Casos de aceptación | **35/35 PASS** (A1–A6, B1–B11, B10a/B10b, C1–C7) |
| Flujos de integración | **10/10 PASS** (F1–F10) |
| Excepciones de página | **0** |
| Errores de página capturados (`window.onerror` + `unhandledrejection`) | **0** |
| Capturas | 14 PNG (`conf_*.png`) |

Reporte: `%TEMP%\opencode\cal003_shots\cal003_conf_report.json` · log: `conf_final.log` (exit 0).

Detalle de los casos:

- **A1** feb-2027 vacío: 42 celdas + banner + botón + navegación, sin estado destructivo. **A2** semana vacía: 7 columnas + banner. **A3** día vacío: panel + banner. **A4** marzo-2027 con eventos: evento visible, sin banner, 42 celdas. **A5** creación en mes, semana y día (con fecha precargada). **A6** navegación mes/semana/día: el período cambia y la estructura se mantiene (42/7/panel).
- **B1/B2/B3** alta de evento con vínculo de tarea, de proyecto y de hábito (persistido). **B4** tres vínculos en el mismo evento. **B5** sin duplicados (entidad ya vinculada excluida del desplegable). **B6** eliminación de un vínculo y guardado (conjunto persistido actualizado). **B7** edición conserva los vínculos pre-hidratados. **B8** persistencia tras recargar. **B9** evento sin vínculos (detalle, edición y guardado). **B10a** fallo de carga de entidades: el formulario sigue utilizable. **B10b** fallo de guardado: título y vínculos conservados, error visible. **B11** solo lectura: aviso, controles deshabilitados, selectores ocultos, sin quitar vínculos ni eliminar.
- **C1** clic en tarea vinculada → panel abierto, fila localizada y resaltada, nav activa. **C2** clic en hábito vinculado → fila localizada y resaltada, nav activa. **C3** clic en proyecto vinculado → `#/projects/{id}`, nav activa. **C4** ids inexistentes → aviso discreto, sin excepciones, se permanece en la sección. **C5** deep link tras recargar. **C6** la entidad se localiza **después** de completar la carga (sondeo del DOM). **C7** 8 rutas del router renderizadas con su propio contenido (`Home`, `Tareas`, `Proyectos`, `Hábitos`, `Notas`, `Configuración`, `Calendario`, `Calendario/semana`), sin errores.

### 4.4 QA funcional E2E y teclado

| Script | Resultado |
|---|---|
| `cal003_qa.cjs` (QA E2E con capturas en los 3 viewports, log `qa_final.log`) | **28/28 PASS**, 0 excepciones de página, 17 capturas |
| `cal003_kb.cjs` (teclado: foco en el editor de vínculos, ESC cierra el modal, Tab no escapa) | **KB-1 PASS** (`afterEnter=cal-f-link-type`, `chipsAfterEnter=4`, `escCloses=true`) |
| Verificación manual en navegador aislado (desde evento → vínculo de proyecto; deep link tras recarga) | Ruta y nombre correctos; ficha `#project-detail-summary` resaltada en 1440×900, 768×1024 y 390×844, sin overflow horizontal; id inexistente presenta «Proyecto no encontrado» sin excepción JS |

### 4.5 Refinamiento visual (2026-12-04)

| Comando / flujo | Resultado |
|---|---|
| `& .\scripts\evolution.ps1 pytest tests\test_calendar.py -q` | **74 passed**, 2 warnings — 68,42 s |
| `node --check .\frontend\assets\js\calendar.js` y `node --check .\frontend\assets\js\app.js` | **2/2 OK** |
| `git diff --check` | **OK** (avisos LF/CRLF en archivos preexistentes, sin errores) |
| QA browser con API simulada en memoria (sin DB) | Posición del indicador: error **0,00012 px** en la zona horaria configurada; una línea, `pointer-events:none`, ausente fuera de la semana actual. Semana: cabecera/cuerpo con desalineación máxima **0 px** a 1440 y 768 px; fila de día completo alineada con el cuerpo a 1440 px, tanto en semana como en día. |
| Interacciones y responsive | 42 celdas mes, hover visible, crear desde celda mensual y grilla temporal, detalle de evento seleccionable, 7 días semanales; día sin fila «Día». Sin overflow horizontal ni errores de consola. |

---

## 5. Evidencia de QA visual

Servidor de QA aislado en `127.0.0.1:8123` sobre una **copia** de la base (`%TEMP%\opencode\cal003_qa\lifeos_evolution.db`), fixtures creados **por API** sobre esa copia (`make_fixtures.py` → `fixtures.json`, ids dinámicos) y `Network.setCacheDisabled` en el navegador (el perfil persistente de Edge servía `calendar.js` cacheado y provocaba falsos positivos). Los artefactos (capturas, logs y reportes JSON) quedan **solo en local**, en `%TEMP%\opencode\cal003_shots`; no se versionan ni se adjuntan.

| Viewport | Cobertura | Capturas |
|---|---|---|
| **1440×900** | mes/semana/día vacíos, mes con eventos, alta con vínculos, detalle con vínculos, error de carga, error de guardado, solo lectura, deep link a tarea, a hábito, a proyecto, id inexistente, deep link tras recargar | `conf_a1…a4`, `conf_b4`, `conf_b8`, `conf_b10a`, `conf_b10b`, `conf_b11`, `conf_c1…c5`, `a_empty_month_768`/`390` |
| **768×1024** | rejilla de 42 celdas + banner en estado vacío | `a_empty_month_768.png` |
| **390×844** | lista móvil (28 filas de febrero) + banner, **sin overflow horizontal** | `a_empty_month_390.png` |

Revisión manual de las capturas clave: banner no destructivo sobre la grilla de 42 celdas; editor de vínculos con chips y selectores; detalle con los tres tipos de vínculo; solo lectura con aviso y sin selectores; error de carga con el formulario intacto; panel de tarea abierto con la fila resaltada. Sin solapamientos ni desbordes visibles.

### Refinamiento visual de Calendar (2026-12-04)

- El reloj local se actualiza al minuto y en resize; se limpia al salir de Calendar. En semana y día actuales se midió una diferencia inferior a **0,001 px** frente al cálculo esperado; no aparece en otros períodos y no captura puntero.
- La cabecera, la fila de día completo y las columnas temporales comparten el contenedor de scroll. El ancho reservado por el scrollbar se mide en runtime y se aplica igual a las tres estructuras; QA confirmó **0 px** de desalineación en 1440×900 y 768×1024 para semana, y 1440×900 para día completo en semana y día.
- Toolbar de navegación fuera de `.cal-card`; estado vacío conserva la grilla y el CTA principal, sin CTA duplicado. La vista diaria no presenta fila «Día». Hover en intervalos y celdas de mes no cambia dimensiones.
- Flujos comprobados en navegador: abrir detalle de un evento existente, abrir el formulario desde una celda horaria vacía y desde una celda mensual; el indicador y la selección no se bloquean entre sí. Consola: **0 errores**.
- QA visual capturada/revisada en el navegador integrado. El harness reportó alturas de **1025 px** para 768×1024 y **845 px** para 390×844; el ancho fue exacto. En 390 px se comprobó la lista móvil, sin indicador temporal ni overflow.

---

## 6. Casos de aceptación aprobados y pendientes

**Aprobados (35 casos + 10 flujos + 28 comprobaciones E2E + KB-1):** todos los casos de la autorización del PO (A1–A6, B1–B11, C1–C7) y los 10 flujos de integración, más la regresión del router, la verificación de teclado y la comprobación manual del deep link a proyecto en los tres viewports requeridos.

**Pendientes (no bloquean la entrega):**

- **Aceptación del PO** y **revisión independiente**: esta entrega es QA propia (mismo agente que implementó).
- **Revisión visual en dispositivo táctil físico**: la evidencia es emulación por CDP (no hay hardware táctil en el entorno).
- **Casos no automatizables aquí**: leitura de pantalla real con TalkBack/VoiceOver y contraste calculado con herramientas externas a CDP.

---

## 7. Problemas encontrados y cómo se resolvieron

1. **Grilla vacía que se renderizaba como estado vacío (bug original de CAL-003):** `renderBody()` hacía un retorno temprano y no pintaba la rejilla. **Resuelto** con el banner no destructivo; verificado en los tres viewports.
2. **`[hidden]` no ocultaba los selectores en solo lectura:** la clase de utilidad no estaba definida para los contenedores del editor de vínculos, que mostraban `display: flex` por su propia regla. **Resuelto** con reglas explícitas `.cal-links__pickers[hidden], .cal-links__hint[hidden], .cal-links__status[hidden], .cal-links__list[hidden] { display: none; }` y aserción por `getComputedStyle`.
3. **Foco perdido en el editor de vínculos (KB-1):** al agregar o quitar un chip, el botón «Vincular» se deshabilitaba y el foco caía a `<body>`, con lo que **ESC** y la trampa de Tab del modal dejaban de funcionar. **Resuelto** con `restoreLinkFocus()`; verificado con teclado real (`cal003_kb.cjs`).
4. **Falsos positivos de QA por caché del navegador:** el perfil persistente de Edge servía `calendar.js` cacheado. **Resuelto** con `Network.setCacheDisabled` en los scripts CDP.
5. **QA contaminado por base sucia:** una corrida anterior dejó eventos y vínculos modificados en la base de QA, produciendo fallos que no eran regresiones. **Resuelto** restaurando la base desde Evolution antes de cada corrida y generando fixtures con ids dinámicos (`fixtures.json`).
6. **Falsos fallos de la primera corrida de conformidad:** el script hacía clic en ventanas de repintado (`refresh`) y usaba un fallback que abría otro evento, produciendo 6 fallos de instrumentación. **Resuelto** esperando el período y el chip del evento antes de interactuar (sin fallback) y con un evento propio por flujo; corrida final **35/35 PASS, 0 excepciones de página**.
7. **Contaminación entre scripts de QA (6 falsos fallos):** el script de QA E2E **parchea** el evento de fixture (prueba de quitar un vínculo y guardar); al encadenar conformidad sobre la misma base, la conformidad leía ese evento esperando el conjunto original `[hábito, proyecto, tarea]` y obtenía `[hábito, tarea, tarea]`. **Resuelto** ejecutando **cada script sobre una base restaurada desde Evolution con fixtures propios** (`run_cal003_evidence.ps1`): QA E2E, conformidad y teclado ya no comparten estado.
8. **Fixture de hábito que llenaba los períodos "vacíos" (8 falsos fallos):** el hábito de prueba se creaba con `frequency_type=daily` y `start_date=2026-12-01`, por lo que la proyección `habit_scheduled` lo insertaba en **todos** los días de feb-2027: los períodos ya no estaban vacíos (sin banner) y el deep link resaltaba la tira «Hoy» en lugar de la fila de gestión (`tr[data-id]`). **Resuelto** con `start_date=2027-06-01` (posterior a todos los períodos de prueba y a «hoy»); verificado con `GET /api/v1/calendar/range` → 0 ítems en feb-2027 y dic-2026.
9. **Pérdida de la carpeta de evidencia durante la limpieza:** un `Remove-Item -Recurse` sobre `%TEMP%\opencode` eliminó por patrón las carpetas `cal003_shots` (capturas y reportes) y `cal003_qa` (base y fixtures). **Resuelto** regenerando la evidencia completa desde cero con base restaurada; el repositorio nunca toca esos artefactos.
10. **`hidden` anulado por reglas de `display` (defecto heredado de Stage 2, detectado en la revisión visual):** `.btn` usa `display: inline-flex` y `.form-row` usa `display: flex`, por lo que el `display: none` que el atributo `hidden` trae de la hoja del navegador quedaba anulado. Se veían **a la vez** las filas «Inicio/Fin» y «Fecha de inicio/Fecha de fin» (aunque «Todo el día» estuviera marcado) y el botón **«Eliminar»** seguía visible (deshabilitado) en el modo de solo lectura. **Resuelto** con `.cal-modal .form-row[hidden], .cal-modal__actions [hidden] { display: none; }` en `calendar.css`, siguiendo el patrón ya usado en `.task-panel[hidden]` y `.home-prefs-notice[hidden]`. Se reforzaron las aserciones: el botón «Eliminar» se comprueba por **estilo computado** (`display === "none"`) y se añadió el caso **A5b**, que alterna el conmutador «Todo el día» y exige que solo una familia de campos esté visible.

---

## 8. Limitaciones y riesgos restantes

- **Sin regresión de router demostrada solo por UI**: la verificación C7 comprueba que 8 rutas renderizan su contenido; no hay prueba unitaria del router en el repositorio (el frontend no tiene suite de tests).
- **Solo lectura se aplica por calendario**, no por evento: `is_read_only` viene del calendario (`GET /api/v1/calendar/calendars`); un calendario de solo lectura muestra todos sus eventos en modo consulta.
- **Sin deduplicación en el backend para `links` duplicados**: la UI evita duplicados, pero una llamada directa a la API podría enviarlos; el contrato vigente no define ese caso.
- **`RangeResponse.items` sigue sin modelo Pydantic propio** (limite heredado de CAL-002, sin cambios en CAL-003).
- **Ruff general con 29 hallazgos preexistentes** en archivos de migraciones no modificados: no se corrigieron para no mezclar un cambio ajeno.
- **Revisión visual sin hardware táctil real** y sin auditorías de contraste/screen reader externas a CDP.
- **Stage 3+ sin implementar y con autorización propia**: recurrencia (`rrule`), `dst_adjustment` por ocurrencia, `warnings[]`, widget `calendar_week`, ICS, Google Calendar, CalDAV e integración con Mind.

---

## 9. Estado de Git

```
rama:   product/lifeos-evolution
HEAD:   92441d0  (sin commits nuevos)
git status --porcelain -uall:  21 M + 19 ??   (Stage 2 de CAL-002 preservado + CAL-003)
```

- Archivos modificados por CAL-003: `frontend/assets/js/calendar.js`, `frontend/assets/css/calendar.css`, `frontend/assets/js/app.js`, `frontend/assets/js/tasks.js`, `frontend/assets/js/habits.js`, `frontend/assets/js/projects.js`, `frontend/assets/css/app.css`, `docs/factory/work/WORK_QUEUE.md`, `docs/factory/work/CAL-002/API_CONTRACTS.md`.
- Archivos creados por CAL-003: `docs/factory/work/CAL-003/HANDOFF.md`.
- Refinamiento visual del 2026-12-04: `frontend/assets/js/calendar.js`, `frontend/assets/css/calendar.css`, `frontend/assets/js/app.js`, este HANDOFF y la entrada de CAL-003 en `WORK_QUEUE.md`. No se cambiaron backend, contratos ni bases.
- El resto de los cambios del working tree (backend, migraciones, `frontend/index.html`, ADR, contratos y handoff de CAL-002) **pertenecen a Stage 2 y se preservaron sin alterar**.
- **Sin commit y sin push** (por instrucción expresa del PO). No se ejecutaron `reset`, `clean`, `stash` ni ninguna operación destructiva.

---

## 10. Confirmación de no invasive

| Restricción | Estado |
|---|---|
| Migraciones | **No se ejecutó ninguna** ni se creó `0011_merge_calendar_mind`; `alembic_version` de la base de Evolution sigue en `0007_calendar_core` |
| Base de Evolution (`%LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db`) | **Sin escrituras por esta iteración**: pytest limpia `LIFEOS_DATABASE_URL` y usa el `LIFEOS_DATA_DIR` temporal de `conftest.py`; QA visual usa API simulada en memoria. En la auditoría final solo se leyó metadata: 245760 bytes, `LastWriteTimeUtc = 2026-12-04 14:07:34`; difiere del mtime registrado en el handoff previo. No se capturó mtime al inicio de esta iteración, así que no es posible atribuir esa diferencia; la base no se abrió ni se escribió en el refinamiento visual. |
| Base de Mind (`%LOCALAPPDATA%\LifeOS\lifeos.db`) | **No modificada**: mtime 2026-12-02 20:02, `alembic_version = 0010_repair_mind_canvas_schema`, sin tablas `calendars`, `integrity_check = ok`. Un reinicio accidental del servidor sin `LIFEOS_DATA_DIR` se detectó y se corrigió de inmediato; la base no llegó a escribirse (verificado por `mtime` y por la ausencia de tablas de calendario) |
| Backend / contratos de API | **Sin cambios**: no se tocó ningún archivo de `backend/` |
| Dependencias | **Sin dependencias nuevas**; stack intacto (FastAPI, SQLAlchemy síncrono, SQLite, Alembic, HTML/CSS/JS nativo) |
| Commits / push | **Ninguno** |
| Ramas / worktree | Sin cambios (`product/lifeos-evolution`, HEAD `92441d0`) |

---

## 11. Cómo reproducir la verificación

```powershell
# Suite completa y módulo de calendario (base temporal, nunca la real)
& .\scripts\evolution.ps1 pytest -q
& .\scripts\evolution.ps1 pytest tests/test_calendar.py -q

# Estáticos
cd backend; python -m ruff check app tests; cd ..
Get-ChildItem frontend\assets\js\*.js | ForEach-Object { node --check $_.FullName }
git diff --check

# QA E2E (requiere servidor QA aislado en 127.0.0.1:8123 sobre una COPIA de la base)
#   1) copiar %LOCALAPPDATA%\LifeOS_Evolution\lifeos_evolution.db a la carpeta temporal de QA
#   2) LIFEOS_DATA_DIR/LIFEOS_DATABASE_URL/LIFEOS_ALLOWED_HOSTS -> esa carpeta temporal
#   3) ejecutar make_fixtures.py (crea los fixtures por API) y luego
#      cal003_qa.cjs / cal003_conf.cjs / cal003_kb.cjs
```

---

## 12. Próximo paso

**REVIEW.** La entrega espera la revisión del PO (y, si se mantiene el criterio de CAL-002, una revisión independiente). No se autoriza continuar con Stage 3 (recurrencia, ICS, Google, widget) sin una nueva orden explícita.
