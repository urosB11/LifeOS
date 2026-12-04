// Life OS — vista Calendario (CAL-002 Stage 2)
//
// Vistas día/semana/mes sobre `GET /calendar/range`. El backend proyecta
// eventos, vencimientos de tareas y hábitos programados ordenados (§8.6) con
// `local_start`/`local_end` ya convertidos a la zona del usuario; esta vista
// solo pinta y envía acciones (CRUD de eventos propios). Sin dependencias ni
// build: JS nativo y tokens de `vars.css`.
//
// Rutas de hash (DESIGN_TASK.md §10): `#/calendar` (mes, por defecto),
// `#/calendar/day`, `#/calendar/week`, `#/calendar/month`.

import { showToast, showConfirm } from "./app.js";

const MONTHS = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];
const MONTHS_ABBR = [
  "ene", "feb", "mar", "abr", "may", "jun",
  "jul", "ago", "sep", "oct", "nov", "dic",
];
const WEEKDAYS_SHORT = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sa", "Do"];
const WEEKDAYS_LONG = [
  "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo",
];
const STATUS_LABELS = {
  confirmed: "Confirmado",
  tentative: "Tentativo",
  cancelled: "Cancelado",
};
const ENTRY_LABELS = { completed: "completado", skipped: "omitido" };
const LINK_LABELS = { task: "Tarea", project: "Proyecto", habit: "Hábito" };
const LINK_HREFS = { task: "#/tasks", project: "#/projects", habit: "#/habits" };

/**
 * Destino del salto a la entidad vinculada (§11 + CAL-003 Sprint C).
 *
 * Cada entidad se navega a su ruta por identificador (`#/projects/:id`,
 * `#/tasks/:id`, `#/habits/:id`); el router de `app.js` localiza la entidad
 * tras cargar la sección. El href del backend (`projection.py`) se mantiene
 * como fallback documentado para tipos desconocidos.
 */
function linkHref(link) {
  if (link.entity_type === "project") {
    return `#/projects/${encodeURIComponent(link.entity_id)}`;
  }
  if (link.entity_type === "task") {
    return `#/tasks/${encodeURIComponent(link.entity_id)}`;
  }
  if (link.entity_type === "habit") {
    return `#/habits/${encodeURIComponent(link.entity_id)}`;
  }
  return LINK_HREFS[link.entity_type] || "#/calendar";
}
const DEFAULT_TZ = "America/Argentina/Cordoba";

// --- Estado compartido -------------------------------------------------------

let currentCtx = null;
let activeOverlay = null;
let keyHandler = null;
let persistedAnchor = null; // conserva el día elegido entre re-render de vistas
let lastWasMobile = null;
let resizeTimer = null;

function isMobile() {
  return window.matchMedia("(max-width: 767px)").matches;
}

function closeOverlay() {
  if (!activeOverlay) return;
  const overlay = activeOverlay;
  activeOverlay = null;
  overlay.remove();
  const returnFocus = overlay.returnFocus;
  if (returnFocus && returnFocus.isConnected && typeof returnFocus.focus === "function") {
    returnFocus.focus();
  }
}

function userClockParts(tz) {
  const options = {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  };
  let formatter;
  try {
    formatter = new Intl.DateTimeFormat("en-CA", {
      ...options,
      timeZone: tz,
    });
  } catch (error) {
    formatter = new Intl.DateTimeFormat("en-CA", options);
  }
  const parts = formatter.formatToParts(new Date());
  const value = (type) => parts.find((part) => part.type === type)?.value || "0";
  return {
    date: `${value("year")}-${value("month")}-${value("day")}`,
    hour: Number(value("hour")),
    minute: Number(value("minute")),
    second: Number(value("second")),
  };
}

function updateNowIndicator(ctx) {
  if (currentCtx !== ctx) return;
  const body = document.getElementById("cal-body");
  if (!body) return;
  body.querySelectorAll(".cal-now-indicator").forEach((indicator) => {
    indicator.remove();
  });
  if (ctx.view === "month") return;

  const now = userClockParts(ctx.tz);
  const column = body.querySelector(`.cal-col[data-date="${now.date}"]`);
  if (!column) return;

  const minutes = now.hour * 60 + now.minute + now.second / 60;
  const top = (minutes / 1440) * column.getBoundingClientRect().height;
  const indicator = document.createElement("span");
  indicator.className = "cal-now-indicator";
  indicator.setAttribute("role", "img");
  indicator.setAttribute("aria-label", `Hora actual ${hhmm(now.hour * 60 + now.minute)}`);
  indicator.style.top = `${top}px`;
  column.appendChild(indicator);
}

function syncCalendarColumns() {
  document.querySelectorAll(".cal-week-scroll").forEach((scroller) => {
    const scrollbarWidth = scroller.offsetWidth - scroller.clientWidth;
    scroller.style.setProperty("--cal-scrollbar-width", `${scrollbarWidth}px`);
  });
}

function startNowClock(ctx) {
  if (ctx.nowTimeout) window.clearTimeout(ctx.nowTimeout);
  if (ctx.nowInterval) window.clearInterval(ctx.nowInterval);
  if (ctx.nowResizeHandler) {
    window.removeEventListener("resize", ctx.nowResizeHandler);
  }

  ctx.nowResizeHandler = () => {
    syncCalendarColumns();
    updateNowIndicator(ctx);
  };
  window.addEventListener("resize", ctx.nowResizeHandler);

  const now = new Date();
  const delay = 60000 - now.getSeconds() * 1000 - now.getMilliseconds();
  ctx.nowTimeout = window.setTimeout(() => {
    ctx.nowTimeout = null;
    updateNowIndicator(ctx);
    ctx.nowInterval = window.setInterval(() => {
      updateNowIndicator(ctx);
    }, 60000);
  }, delay);
}

export function destroyCalendarView() {
  const ctx = currentCtx;
  if (ctx?.nowTimeout) window.clearTimeout(ctx.nowTimeout);
  if (ctx?.nowInterval) window.clearInterval(ctx.nowInterval);
  if (ctx?.nowResizeHandler) {
    window.removeEventListener("resize", ctx.nowResizeHandler);
  }
  if (keyHandler) document.removeEventListener("keydown", keyHandler);
  if (resizeTimer) {
    window.clearTimeout(resizeTimer);
    resizeTimer = null;
  }
  closeOverlay();
  currentCtx = null;
  keyHandler = null;
}

// Al salir del calendario se olvida la fecha elegida (volver = hoy).
window.addEventListener("hashchange", () => {
  closeOverlay();
  if (!location.hash.startsWith("#/calendar")) persistedAnchor = null;
});

// Re-render al cruzar el breakpoint móvil/desktop (una sola vez por módulo).
window.addEventListener("resize", () => {
  if (!document.getElementById("cal-root")) return;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    const ctx = currentCtx;
    if (!ctx || !document.getElementById("cal-root")) return;
    const mobile = isMobile();
    if (mobile !== lastWasMobile) {
      lastWasMobile = mobile;
      renderBody(ctx);
    }
  }, 150);
});

// --- Utilidades ---------------------------------------------------------------

function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}

/** Fecha local `YYYY-MM-DD` en la zona IANA dada. */
function todayIn(tz) {
  try {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());
  } catch (e) {
    return new Date().toISOString().slice(0, 10);
  }
}

function dayMs(day) {
  return Date.parse(`${day}T12:00:00Z`);
}

function fromDayMs(ms) {
  return new Date(ms).toISOString().slice(0, 10);
}

function addDays(day, n) {
  return fromDayMs(dayMs(day) + n * 86400000);
}

/** 0 = lunes … 6 = domingo. */
function dowIndex(day) {
  return (new Date(dayMs(day)).getUTCDay() + 6) % 7;
}

function mondayOf(day) {
  return addDays(day, -dowIndex(day));
}

/**
 * Desplaza un mes conservando la intención de día.
 *
 * `preferredDay` es el día del mes que el usuario quiere (31): en meses
 * cortos se recorta (31-ene → 28-feb) pero al seguir navegando se recupera
 * (28-feb → 31-mar) en lugar de derivar al 28.
 */
function shiftMonth(day, delta, preferredDay) {
  const y = Number(day.slice(0, 4));
  const m = Number(day.slice(5, 7)) - 1 + delta;
  const d = preferredDay || Number(day.slice(8, 10));
  const target = new Date(Date.UTC(y, m, 1));
  const last = new Date(
    Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)
  ).getUTCDate();
  const mm = String(target.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(Math.min(d, last)).padStart(2, "0");
  return `${target.getUTCFullYear()}-${mm}-${dd}`;
}

function longDate(day) {
  return `${WEEKDAYS_LONG[dowIndex(day)]}, ${Number(day.slice(8, 10))} de ${
    MONTHS[Number(day.slice(5, 7)) - 1]
  } de ${Number(day.slice(0, 4))}`;
}

function hhmm(minutes) {
  const h = String(Math.floor(minutes / 60)).padStart(2, "0");
  const m = String(minutes % 60).padStart(2, "0");
  return `${h}:${m}`;
}

/** Minutos de medianoche a partir de un ISO local `...THH:MM:SS-03:00`. */
function minutesOf(iso) {
  return Number(iso.slice(11, 13)) * 60 + Number(iso.slice(14, 16));
}

function sanitizeColor(value) {
  return typeof value === "string" && /^#[0-9a-fA-F]{3,8}$/.test(value)
    ? value
    : null;
}

/** Offset (minutos) de `tz` en el instante dado, vía Intl. */
function tzOffsetMinutes(instantMs, tz) {
  const dtf = new Intl.DateTimeFormat("en-CA", {
    timeZone: tz,
    hour12: false,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const parts = {};
  for (const part of dtf.formatToParts(new Date(instantMs))) {
    parts[part.type] = part.value;
  }
  const wallUtc = Date.UTC(
    Number(parts.year),
    Number(parts.month) - 1,
    Number(parts.day),
    parts.hour === "24" ? 0 : Number(parts.hour),
    Number(parts.minute),
    Number(parts.second)
  );
  return Math.round((wallUtc - instantMs) / 60000);
}

/**
 * Offset (minutos) aplicable a una hora de pared en la zona dada.
 *
 * Se itera el par (instante, offset) hasta punto fijo: el instante
 * candidato `hora_de_pared − offset` debe tener ese mismo offset en la
 * zona. Así el offset serializado es siempre uno de los válidos para esa
 * hora de pared —incluidas las horas ambiguas y las inexistentes por
 * DST—, que es exactamente lo que el backend acepta (§7.5).
 */
function wallOffsetMinutes(naive, tz) {
  const wallMs = Date.parse(`${naive.slice(0, 16)}:00Z`);
  let offset = tzOffsetMinutes(wallMs, tz);
  for (let i = 0; i < 4; i += 1) {
    const candidate = wallMs - offset * 60000;
    const candidateOffset = tzOffsetMinutes(candidate, tz);
    if (candidateOffset === offset) return offset;
    offset = candidateOffset;
  }
  return offset;
}

/**
 * Hora de pared (`YYYY-MM-DDTHH:MM`) → ISO local con offset.
 *
 * El cliente solo serializa el offset que el contrato exige; NO decide el
 * instante final ni la política DST. El backend recibe el juego local
 * completo, valida el offset contra `timezone` y normaliza a UTC canónico
 * aplicando `gap_forward` / `ambiguous_first` (DESIGN_TASK.md §7.5).
 */
function wallToLocalIso(naive, tz) {
  const wall = naive.slice(0, 16);
  const offset = wallOffsetMinutes(naive, tz);
  const sign = offset < 0 ? "-" : "+";
  const absolute = Math.abs(offset);
  const hours = String(Math.floor(absolute / 60)).padStart(2, "0");
  const minutes = String(absolute % 60).padStart(2, "0");
  return `${wall}:00${sign}${hours}:${minutes}`;
}

// --- HTTP ---------------------------------------------------------------------

async function api(ctx, path, options = {}) {
  const res = await fetch(`${ctx.apiBase}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        detail = body.detail[0].msg;
      }
    } catch (e) {
      /* sin cuerpo JSON */
    }
    throw new Error(detail);
  }
  return res.status === 204 ? null : res.json();
}

// --- Ventana y etiquetas ------------------------------------------------------

function windowFor(ctx) {
  if (ctx.view === "day") return [ctx.anchor, ctx.anchor];
  if (ctx.view === "week") {
    const start = mondayOf(ctx.anchor);
    return [start, addDays(start, 6)];
  }
  const first = `${ctx.anchor.slice(0, 8)}01`;
  const start = mondayOf(first);
  return [start, addDays(start, 41)];
}

function periodLabel(ctx) {
  const [from, to] = windowFor(ctx);
  if (ctx.view === "month") {
    // La rejilla arranca el lunes anterior al día 1: el rótulo debe nombrar
    // el mes anclado, no el primer día de la ventana.
    return `${MONTHS[Number(ctx.anchor.slice(5, 7)) - 1]} ${ctx.anchor.slice(0, 4)}`;
  }
  if (ctx.view === "week") {
    const fm = Number(from.slice(5, 7));
    const tm = Number(to.slice(5, 7));
    const fy = from.slice(0, 4);
    const ty = to.slice(0, 4);
    const fd = Number(from.slice(8, 10));
    const td = Number(to.slice(8, 10));
    if (fy === ty && fm === tm) {
      return `${fd} – ${td} de ${MONTHS[fm - 1]} de ${fy}`;
    }
    if (fy === ty) {
      return `${fd} ${MONTHS_ABBR[fm - 1]} – ${td} ${MONTHS_ABBR[tm - 1]} de ${fy}`;
    }
    return `${fd} ${MONTHS_ABBR[fm - 1]} ${fy} – ${td} ${MONTHS_ABBR[tm - 1]} ${ty}`;
  }
  return longDate(ctx.anchor);
}

function viewFromHash() {
  const hash = location.hash;
  if (hash === "#/calendar/day") return "day";
  if (hash === "#/calendar/week") return "week";
  return "month";
}

// --- Ítems por día ------------------------------------------------------------

/** Segmentos `[día, inicio, fin]` en minutos de un evento con horario. */
function timedSegments(item, from, to) {
  const startDay = item.local_start.slice(0, 10);
  const endDay = item.local_end.slice(0, 10);
  const segs = [];
  let day = startDay;
  let guard = 0;
  while (day <= endDay && day <= to && guard++ < 80) {
    if (day >= from) {
      const startMin = day === startDay ? minutesOf(item.local_start) : 0;
      let endMin = day === endDay ? minutesOf(item.local_end) : 1440;
      if (day === endDay && endMin === 0) endMin = 1440;
      if (endMin > startMin) segs.push({ date: day, startMin, endMin });
    }
    day = addDays(day, 1);
  }
  return segs;
}

function buildBuckets(items, from, to) {
  const buckets = new Map();
  const get = (day) => {
    let bucket = buckets.get(day);
    if (!bucket) {
      bucket = { events: [], tasks: [], habits: [] };
      buckets.set(day, bucket);
    }
    return bucket;
  };

  for (const item of items) {
    if (item.item_type === "calendar_event") {
      if (item.all_day) {
        const start = item.start_date < from ? from : item.start_date;
        const end = (item.end_date || item.start_date) > to
          ? to
          : item.end_date || item.start_date;
        let day = start;
        let guard = 0;
        while (day <= end && guard++ < 80) {
          get(day).events.push({ item, allDay: true });
          day = addDays(day, 1);
        }
      } else {
        for (const seg of timedSegments(item, from, to)) {
          get(seg.date).events.push({
            item,
            allDay: false,
            startMin: seg.startMin,
            endMin: seg.endMin,
          });
        }
      }
    } else if (item.item_type === "task_due") {
      if (item.due_date >= from && item.due_date <= to) {
        get(item.due_date).tasks.push(item);
      }
    } else if (item.date >= from && item.date <= to) {
      get(item.date).habits.push(item);
    }
  }
  return buckets;
}

// --- Chips y bloques reutilizables -------------------------------------------

function colorOf(ctx, calendarId) {
  return sanitizeColor(ctx.calendars.get(calendarId)) || "var(--accent)";
}

/**
 * Cancelación visual de un evento.
 *
 * En Stage 2 la cancelación se expresa con `status="cancelled"`
 * (`is_cancelled` queda reservado para ocurrencias desde Stage 3).
 */
function isCancelled(item) {
  return item.status === "cancelled" || item.is_cancelled === true;
}

function eventChipHtml(ctx, entry) {
  const item = entry.item;
  const classes = ["cal-chip"];
  if (isCancelled(item)) classes.push("cal-chip--cancelled");
  const color = colorOf(ctx, item.calendar_id);
  return `<button type="button" class="${classes.join(" ")}" data-event-id="${esc(
    item.id
  )}" style="--chip:${esc(color)}" title="${esc(item.title)}">${esc(
    item.title
  )}</button>`;
}

function taskChipHtml(item) {
  const classes = ["cal-chip", "cal-chip--task"];
  if (item.status === "completed") classes.push("cal-chip--done");
  else if (item.status === "cancelled") classes.push("cal-chip--cancelled");
  return `<a class="${classes.join(" ")}" href="#/tasks" title="${esc(
    item.title
  )}">${esc(item.title)}</a>`;
}

function habitChipHtml(item) {
  const classes = ["cal-chip", "cal-chip--habit"];
  const status = item.entry_status;
  if (status === "completed") classes.push("cal-chip--done");
  else if (status === "skipped") classes.push("cal-chip--skipped");
  const suffix = ENTRY_LABELS[status] ? ` (${ENTRY_LABELS[status]})` : "";
  return `<a class="${classes.join(" ")}" href="#/habits" title="${esc(
    item.habit_name
  )}">${esc(item.habit_name + suffix)}</a>`;
}

function metaHtml(bucket) {
  const parts = [];
  if (bucket.tasks.length) {
    parts.push(
      `<span class="cal-meta cal-meta--task" aria-label="${esc(
        plural(bucket.tasks.length, "vencimiento", "vencimientos")
      )}" title="${esc(
        plural(bucket.tasks.length, "vencimiento", "vencimientos")
      )}"><span class="cal-meta__text">${esc(
        plural(bucket.tasks.length, "tarea", "tareas")
      )}</span></span>`
    );
  }
  if (bucket.habits.length) {
    parts.push(
      `<span class="cal-meta cal-meta--habit" aria-label="${esc(
        plural(bucket.habits.length, "hábito programado", "hábitos programados")
      )}" title="${esc(
        plural(bucket.habits.length, "hábito programado", "hábitos programados")
      )}"><span class="cal-meta__text">${esc(
        plural(bucket.habits.length, "hábito", "hábitos")
      )}</span></span>`
    );
  }
  return parts.length
    ? `<div class="cal-cell-meta">${parts.join("")}</div>`
    : "";
}

function allDayChipsHtml(ctx, bucket, includeDerived) {
  const parts = bucket.events
    .filter((entry) => entry.allDay)
    .map((entry) => eventChipHtml(ctx, entry));
  if (includeDerived) {
    parts.push(...bucket.tasks.map(taskChipHtml));
    parts.push(...bucket.habits.map(habitChipHtml));
  }
  return parts.join("");
}

function derivedChipsHtml(bucket) {
  return [
    ...bucket.tasks.map(taskChipHtml),
    ...bucket.habits.map(habitChipHtml),
  ].join("");
}

// --- Eventos con horario: posicionamiento en rejilla --------------------------

function layoutTimed(entries) {
  const timed = entries
    .filter((entry) => !entry.allDay)
    .slice()
    .sort((a, b) => a.startMin - b.startMin || b.endMin - a.endMin);

  const clusters = [];
  let current = null;
  for (const entry of timed) {
    if (!current || entry.startMin >= current.end) {
      current = { items: [], end: entry.endMin };
      clusters.push(current);
    } else {
      current.end = Math.max(current.end, entry.endMin);
    }
    current.items.push(entry);
  }

  for (const cluster of clusters) {
    const laneEnds = [];
    for (const entry of cluster.items) {
      let lane = laneEnds.findIndex((end) => end <= entry.startMin);
      if (lane === -1) {
        laneEnds.push(entry.endMin);
        lane = laneEnds.length - 1;
      } else {
        laneEnds[lane] = entry.endMin;
      }
      entry.lane = lane;
    }
    cluster.lanes = laneEnds.length;
  }
  return clusters;
}

function timedHtml(ctx, bucket, day) {
  const clusters = layoutTimed(bucket.events);
  if (!clusters.length) return "";
  return clusters
    .flatMap((cluster) =>
      cluster.items.map((entry) => {
        const item = entry.item;
        const width = 100 / cluster.lanes;
        const left = entry.lane * width;
        const top = (entry.startMin / 1440) * 100;
        const height = ((entry.endMin - entry.startMin) / 1440) * 100;
        const classes = ["cal-event"];
        if (isCancelled(item)) classes.push("cal-event--cancelled");
        const label = `${item.title}, ${hhmm(entry.startMin)} a ${hhmm(
          entry.endMin
        )}`;
        const color = colorOf(ctx, item.calendar_id);
        return `<button type="button" class="${classes.join(
          " "
        )}" data-event-id="${esc(item.id)}" title="${esc(
          label
        )}" aria-label="${esc(label)}" style="--chip:${esc(
          color
        )};top:${top}%;height:${height}%;left:calc(${left}% + 2px);width:calc(${width}% - 4px);right:auto">${esc(
          item.title
        )}</button>`;
      })
    )
    .join("");
}

function gutterHtml() {
  let html = "";
  for (let hour = 0; hour < 24; hour++) {
    html += `<span class="cal-gutter__hour" style="--i:${hour}">${String(
      hour
    ).padStart(2, "0")}:00</span>`;
  }
  return html;
}

// --- Vista mes ----------------------------------------------------------------

function monthGridHtml(ctx, buckets, from) {
  const first = `${ctx.anchor.slice(0, 8)}01`;
  const start = from;
  const today = todayIn(ctx.tz);
  const head = WEEKDAYS_SHORT.map(
    (label) => `<span>${label}</span>`
  ).join("");

  let cells = "";
  for (let i = 0; i < 42; i++) {
    const day = addDays(start, i);
    const bucket = buckets.get(day) || { events: [], tasks: [], habits: [] };
    const classes = ["cal-cell"];
    if (day.slice(0, 7) !== first.slice(0, 7)) classes.push("cal-cell--outside");
    if (day === today) classes.push("cal-cell--today");
    const shown = bucket.events.slice(0, 3);
    const extra = bucket.events.length - shown.length;
    cells += `
      <div class="${classes.join(" ")}" role="group" data-create-date="${day}"
           aria-label="${esc(longDate(day))}">
        <button type="button" class="cal-day-num" data-goto-date="${day}"
                aria-label="${esc(longDate(day))}">${Number(day.slice(8, 10))}</button>
        ${shown.map((entry) => eventChipHtml(ctx, entry)).join("")}
        ${
          extra > 0
            ? `<button type="button" class="cal-more" data-goto-date="${day}">+${extra} más</button>`
            : ""
        }
        ${metaHtml(bucket)}
      </div>`;
  }

  return `
    <div class="cal-month-head" aria-hidden="true">${head}</div>
    <div class="cal-month-body" role="group" aria-label="Días de ${esc(
      periodLabel(ctx)
    )}">${cells}</div>`;
}

function monthListHtml(ctx, buckets) {
  const first = `${ctx.anchor.slice(0, 8)}01`;
  const daysInMonth = new Date(
    Date.UTC(Number(first.slice(0, 4)), Number(first.slice(5, 7)), 0)
  ).getUTCDate();
  const today = todayIn(ctx.tz);

  let rows = "";
  for (let d = 1; d <= daysInMonth; d++) {
    const day = `${first.slice(0, 8)}${String(d).padStart(2, "0")}`;
    const bucket = buckets.get(day) || { events: [], tasks: [], habits: [] };
    const counts = [];
    if (bucket.events.length) {
      counts.push(plural(bucket.events.length, "evento", "eventos"));
    }
    if (bucket.tasks.length) {
      counts.push(plural(bucket.tasks.length, "tarea", "tareas"));
    }
    if (bucket.habits.length) {
      counts.push(plural(bucket.habits.length, "hábito", "hábitos"));
    }
    const classes = ["cal-day-row"];
    if (day === today) classes.push("cal-day-row--today");
    rows += `
      <li>
        <button type="button" class="${classes.join(
          " "
        )}" data-goto-date="${day}" aria-label="${esc(longDate(day))}">
          <span class="cal-day-row__date">${WEEKDAYS_SHORT[dowIndex(day)]} ${d}</span>
          <span class="cal-day-row__counts">${
            counts.length ? esc(counts.join(" · ")) : "Sin eventos"
          }</span>
        </button>
      </li>`;
  }
  return `<ul class="cal-days-list" role="list">${rows}</ul>`;
}

// --- Vista semana -------------------------------------------------------------

function weekHeadHtml(ctx, days, buckets) {
  const today = todayIn(ctx.tz);
  return days
    .map((day) => {
      const bucket = buckets.get(day) || { events: [], tasks: [], habits: [] };
      const badges = derivedChipsHtml(bucket);
      const classes = ["cal-week-head__day"];
      if (day === today) classes.push("cal-week-head__day--today");
      return `
        <div class="${classes.join(" ")}">
          <span class="cal-week-head__dow">${WEEKDAYS_SHORT[dowIndex(day)]}</span>
          <button type="button" class="cal-week-head__num" data-goto-date="${day}"
                  aria-label="${esc(longDate(day))}">${Number(day.slice(8, 10))}</button>
          ${badges ? `<div class="cal-week-head__badges">${badges}</div>` : ""}
        </div>`;
    })
    .join("");
}

function allDayRowHtml(ctx, days, buckets, includeDerived) {
  const hasAllDayEvents = days.some((day) => {
    const bucket = buckets.get(day);
    return bucket && bucket.events.some((entry) => entry.allDay);
  });
  if (!hasAllDayEvents) return "";

  return `
    <div class="cal-allday" role="group" aria-label="Eventos de día completo">
      <div class="cal-allday__gutter" aria-hidden="true"></div>
      ${days
        .map((day) => {
          const bucket = buckets.get(day) || {
            events: [],
            tasks: [],
            habits: [],
          };
          return `<div class="cal-allday__cell">${allDayChipsHtml(
            ctx,
            bucket,
            includeDerived
          )}</div>`;
        })
        .join("")}
    </div>`;
}

function weekHtml(ctx, buckets, from) {
  const days = [];
  for (let i = 0; i < 7; i++) days.push(addDays(from, i));
  const today = todayIn(ctx.tz);

  return `
    <div class="cal-week">
      <div class="cal-week-scroll">
        <div class="cal-week-head">
          <div class="cal-week-head__label"></div>
          ${weekHeadHtml(ctx, days, buckets)}
        </div>
        ${allDayRowHtml(ctx, days, buckets, false)}
        <div class="cal-week-body">
          <div class="cal-gutter" aria-hidden="true">${gutterHtml()}</div>
          ${days
            .map((day) => {
              const bucket = buckets.get(day) || {
                events: [],
                tasks: [],
                habits: [],
              };
              const classes = ["cal-col"];
              if (day === today) classes.push("cal-col--today");
              return `<div class="${classes.join(
                " "
              )}" data-date="${day}" role="group" aria-label="${esc(
                longDate(day)
              )}">${timedHtml(ctx, bucket, day)}</div>`;
            })
            .join("")}
        </div>
      </div>
    </div>`;
}

// --- Vista día ----------------------------------------------------------------

function dayDesktopHtml(ctx, buckets) {
  const day = ctx.anchor;
  const today = todayIn(ctx.tz);
  const bucket = buckets.get(day) || { events: [], tasks: [], habits: [] };
  const badges = derivedChipsHtml(bucket);
  const classes = ["cal-col"];
  if (day === today) classes.push("cal-col--today");

  return `
    ${badges ? `<div class="cal-day-badges">${badges}</div>` : ""}
    <div class="cal-day-panel">
      <div class="cal-week-scroll">
        ${allDayRowHtml(ctx, [day], buckets, false)}
        <div class="cal-week-body">
          <div class="cal-gutter" aria-hidden="true">${gutterHtml()}</div>
          <div class="${classes.join(
            " "
          )}" data-date="${day}" role="group" aria-label="${esc(
            longDate(day)
          )}">${timedHtml(ctx, bucket, day)}</div>
        </div>
      </div>
    </div>`;
}

/** Lista vertical por hora (móvil): día completo + horas con eventos. */
function dayListHtml(ctx, bucket) {
  const allDay = bucket.events.filter((entry) => entry.allDay);
  const timed = bucket.events.filter((entry) => !entry.allDay);
  const derived = [...bucket.tasks, ...bucket.habits];

  let html = "";
  if (allDay.length || derived.length) {
    html += `<li class="cal-daylist__hour">Todo el día</li>`;
    html += allDay
      .map(
        (entry) => `<li>${listItemHtml(
          "event",
          entry.item,
          "Todo el día",
          colorOf(ctx, entry.item.calendar_id)
        )}</li>`
      )
      .join("");
    html += bucket.tasks
      .map((item) => listItemHtml("task", item, "Vence hoy", "var(--info)"))
      .join("");
    html += bucket.habits
      .map((item) =>
        listItemHtml("habit", item, "Programado", "var(--accent)")
      )
      .join("");
  }

  const byHour = new Map();
  for (const entry of timed) {
    const hour = Math.floor(entry.startMin / 60);
    if (!byHour.has(hour)) byHour.set(hour, []);
    byHour.get(hour).push(entry);
  }
  for (const hour of [...byHour.keys()].sort((a, b) => a - b)) {
    html += `<li class="cal-daylist__hour">${String(hour).padStart(2, "0")}:00</li>`;
    html += byHour
      .get(hour)
      .map((entry) =>
        listItemHtml(
          "event",
          entry.item,
          `${hhmm(entry.startMin)} – ${hhmm(entry.endMin)}`,
          colorOf(ctx, entry.item.calendar_id)
        )
      )
      .join("");
  }

  if (!html) {
    return `<div class="empty-state">
      <div class="empty-state__icon" aria-hidden="true">&#128197;</div>
      <p class="empty-state__title">Sin eventos en este día</p>
    </div>`;
  }
  return `<ul class="cal-daylist" role="list">${html}</ul>`;
}

function listItemHtml(kind, item, timeLabel, color) {
  if (kind === "event") {
    const classes = ["cal-list-item"];
    if (isCancelled(item)) classes.push("cal-chip--cancelled");
    return `<button type="button" class="${classes.join(
      " "
    )}" data-event-id="${esc(item.id)}" style="--chip:${esc(color)}">
      <span class="cal-list-item__time">${esc(timeLabel)}</span>
      <span class="cal-list-item__title">${esc(item.title)}</span>
    </button>`;
  }
  if (kind === "task") {
    const classes = ["cal-list-item", "cal-chip--task"];
    if (item.status === "completed") classes.push("cal-chip--done");
    return `<a class="${classes.join(" ")}" href="#/tasks" style="--chip:var(--info)">
      <span class="cal-list-item__time">${esc(timeLabel)}</span>
      <span class="cal-list-item__title">${esc(item.title)}</span>
    </a>`;
  }
  const classes = ["cal-list-item", "cal-chip--habit"];
  if (item.entry_status === "completed") classes.push("cal-chip--done");
  else if (item.entry_status === "skipped") classes.push("cal-chip--skipped");
  return `<a class="${classes.join(" ")}" href="#/habits" style="--chip:var(--accent)">
    <span class="cal-list-item__time">${esc(timeLabel)}</span>
    <span class="cal-list-item__title">${esc(item.habit_name)}</span>
  </a>`;
}

/** Selector de día a día para la vista semana en móvil. */
function weekDayPickerHtml(ctx, from) {
  const today = todayIn(ctx.tz);
  let buttons = "";
  for (let i = 0; i < 7; i++) {
    const day = addDays(from, i);
    const active = day === ctx.anchor;
    buttons += `<button type="button" class="${active ? "is-active" : ""}"
      data-pick-day="${day}" aria-pressed="${active}"
      aria-label="${esc(longDate(day))}">${WEEKDAYS_SHORT[dowIndex(day)]} ${Number(
      day.slice(8, 10)
    )}${day === today ? " ·" : ""}</button>`;
  }
  return `<nav class="cal-week-days" aria-label="Días de la semana">${buttons}</nav>`;
}

// --- Render principal ---------------------------------------------------------

function updateChrome(ctx) {
  const root = document.getElementById("cal-root");
  if (!root) return;
  const period = root.querySelector("#cal-period");
  if (period) period.textContent = periodLabel(ctx);
  root.querySelectorAll(".cal-views a").forEach((link) => {
    const active = link.dataset.view === ctx.view;
    link.classList.toggle("is-active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

function renderBody(ctx) {
  const body = document.getElementById("cal-body");
  if (!body) return;
  updateChrome(ctx);

  if (ctx.loading) {
    body.innerHTML = `<div class="cal-state" role="status" aria-live="polite">
      <span class="cal-spinner" aria-hidden="true"></span>
      <p class="text-muted">Cargando calendario…</p>
    </div>`;
    return;
  }

  if (ctx.error) {
    body.innerHTML = `<div class="cal-state" role="alert">
      <div class="cal-alert">${esc(ctx.error)}</div>
      <button type="button" class="btn btn--secondary" id="cal-retry">Reintentar</button>
    </div>`;
    body.querySelector("#cal-retry").addEventListener("click", () => {
      refresh(ctx);
    });
    return;
  }

  const [from, to] = windowFor(ctx);
  const buckets = buildBuckets(ctx.items, from, to);

  // Período sin ítems (CAL-003 Sprint A): el aviso es un banner NO
  // destructivo. La estructura de la vista —rejilla de 42 celdas, semana de
  // 7 días o panel del día— siempre se renderiza para conservar el contexto
  // temporal, la navegación y la creación desde la grilla (casos A1–A3).
  const notice = ctx.items.length
    ? ""
    : `<div class="cal-empty" role="status">
        <div class="cal-empty__icon" aria-hidden="true">&#128197;</div>
        <p class="cal-empty__title">Sin eventos en este período</p>
        <p class="cal-empty__text">También aparecen aquí los vencimientos de tareas y los hábitos programados.</p>
      </div>`;

  let html = notice;

  if (ctx.view === "month") {
    html += isMobile()
      ? monthListHtml(ctx, buckets)
      : monthGridHtml(ctx, buckets, from);
  } else if (ctx.view === "week") {
    if (isMobile()) {
      const bucket = buckets.get(ctx.anchor) || {
        events: [],
        tasks: [],
        habits: [],
      };
      html += `${weekDayPickerHtml(ctx, from)}${dayListHtml(ctx, bucket)}`;
    } else {
      html += weekHtml(ctx, buckets, from);
    }
  } else if (isMobile()) {
    const bucket = buckets.get(ctx.anchor) || {
      events: [],
      tasks: [],
      habits: [],
    };
    html += `${weekDayPickerHtml(ctx, mondayOf(ctx.anchor))}${dayListHtml(
      ctx,
      bucket
    )}`;
  } else {
    html += dayDesktopHtml(ctx, buckets);
  }

  body.innerHTML = html;
  syncCalendarColumns();
  updateNowIndicator(ctx);
}

async function loadRange(ctx) {
  ctx.loading = true;
  ctx.error = null;
  renderBody(ctx);
  const [from, to] = windowFor(ctx);
  try {
    const data = await api(ctx, `/calendar/range?from=${from}&to=${to}`);
    ctx.items = data.items || [];
  } catch (error) {
    ctx.items = [];
    ctx.error = error.message;
  }
  ctx.loading = false;
}

async function refresh(ctx) {
  await loadRange(ctx);
  renderBody(ctx);
}

function setAnchor(ctx, day) {
  ctx.anchor = day;
  // Día del mes preferido para navegar meses (31-ene → 28-feb → 31-mar).
  ctx.monthDay = Number(day.slice(8, 10));
  persistedAnchor = day;
}

async function step(ctx, direction) {
  if (ctx.view === "day") setAnchor(ctx, addDays(ctx.anchor, direction));
  else if (ctx.view === "week") setAnchor(ctx, addDays(ctx.anchor, 7 * direction));
  else {
    const preferred = ctx.monthDay || Number(ctx.anchor.slice(8, 10));
    setAnchor(ctx, shiftMonth(ctx.anchor, direction, preferred));
    ctx.monthDay = preferred;
  }
  await refresh(ctx);
}

function gotoDay(ctx, day) {
  setAnchor(ctx, day);
  if (location.hash !== "#/calendar/day") {
    location.hash = "#/calendar/day";
  } else {
    refresh(ctx);
  }
}

// --- Modal genérico ------------------------------------------------------------

function openOverlay(html) {
  closeOverlay();
  const returnFocus = document.activeElement;
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.innerHTML = html;
  overlay.returnFocus = returnFocus;
  document.body.appendChild(overlay);
  activeOverlay = overlay;

  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) closeOverlay();
  });
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeOverlay();
      return;
    }
    // Mantener el foco dentro del modal mientras esté abierto.
    if (event.key === "Tab") {
      const focusable = Array.from(
        overlay.querySelectorAll(
          "button:not([disabled]), [href], input:not([disabled]):not([type=hidden]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])"
        )
      ).filter((element) => !element.hidden && element.offsetParent !== null);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  });
  const focusable = overlay.querySelector(
    "input:not([type=hidden]), textarea, select, button"
  );
  if (focusable) focusable.focus();
  return overlay;
}

// --- Detalle del evento --------------------------------------------------------

function eventMetaHtml(item) {
  const parts = [STATUS_LABELS[item.status] || item.status];
  if (item.all_day) {
    const start = item.start_date;
    const end = item.end_date || item.start_date;
    parts.push(
      start === end
        ? `Día completo · ${longDate(start)}`
        : `Día completo · ${longDate(start)} – ${longDate(end)}`
    );
  } else {
    const startDay = item.local_start.slice(0, 10);
    const endDay = item.local_end.slice(0, 10);
    const range =
      startDay === endDay
        ? longDate(startDay)
        : `${longDate(startDay)} – ${longDate(endDay)}`;
    parts.push(
      `${range} · ${item.local_start.slice(11, 16)} – ${item.local_end.slice(11, 16)}`
    );
  }
  if (item.location) parts.push(item.location);
  return parts.map(esc).join(" · ");
}

function openDetail(ctx, eventId) {
  const item = ctx.items.find(
    (entry) => entry.item_type === "calendar_event" && entry.id === eventId
  );
  if (!item) return;

  const links = (item.links || [])
    .map(
      (link) => `<li>
        <a href="${esc(linkHref(link))}">
          ${esc(LINK_LABELS[link.entity_type] || link.entity_type)}: ${esc(
        link.title || link.entity_id
      )}
        </a>
      </li>`
    )
    .join("");

  const overlay = openOverlay(`
    <div class="modal cal-modal" role="dialog" aria-modal="true" aria-labelledby="cal-detail-title">
      <h2 class="modal__title" id="cal-detail-title">${esc(item.title)}</h2>
      <p class="cal-modal-meta">${eventMetaHtml(item)}</p>
      ${
        item.description
          ? `<p class="cal-modal-section">${esc(item.description)}</p>`
          : ""
      }
      ${
        item.is_recurring
          ? `<p class="cal-modal-section text-muted">Recurrencia: activa (se expande desde Stage 3)</p>`
          : ""
      }
      ${links ? `<ul class="cal-modal-links">${links}</ul>` : ""}
      <div class="modal__actions cal-modal__actions">
        <button type="button" class="btn btn--danger" id="cal-detail-delete">Eliminar</button>
        <span class="cal-actions-spacer"></span>
        <button type="button" class="btn btn--secondary" id="cal-detail-edit">Editar</button>
        <button type="button" class="btn btn--primary" id="cal-detail-close">Cerrar</button>
      </div>
    </div>`);

  overlay.querySelector("#cal-detail-close").addEventListener("click", closeOverlay);
  overlay
    .querySelector("#cal-detail-edit")
    .addEventListener("click", () => {
      closeOverlay();
      openEventForm(ctx, { mode: "edit", item });
    });
  overlay
    .querySelector("#cal-detail-delete")
    .addEventListener("click", () => {
      deleteEvent(ctx, item);
    });
}

async function deleteEvent(ctx, item) {
  const confirmed = await showConfirm({
    title: "Eliminar evento",
    text: `Se eliminará “${esc(item.title)}”. Esta acción no se puede deshacer.`,
    confirmLabel: "Eliminar",
    danger: true,
  });
  if (!confirmed) return;
  try {
    await api(ctx, `/calendar/events/${item.id}`, { method: "DELETE" });
    closeOverlay();
    showToast("Evento eliminado", "success");
    await refresh(ctx);
  } catch (error) {
    showToast(error.message, "error");
  }
}

// --- Formulario de evento -------------------------------------------------------

function openEventForm(ctx, { mode, item, preset }) {
  const isEdit = mode === "edit";
  const startDay = preset?.date || ctx.anchor;
  const startMin = preset?.minutes ?? 9 * 60;

  const initialAllDay = isEdit ? item.all_day : false;
  const initialStartDay = isEdit
    ? item.all_day
      ? item.start_date
      : item.local_start.slice(0, 10)
    : startDay;
  const initialEndDay = isEdit
    ? item.all_day
      ? item.end_date || item.start_date
      : item.local_end.slice(0, 10)
    : startDay;
  const timedDefaultDay = isEdit ? initialStartDay : startDay;
  const initialStartDT = isEdit && !item.all_day
    ? item.local_start.slice(0, 16)
    : `${timedDefaultDay}T${hhmm(startMin)}`;
  const initialEndDT = isEdit && !item.all_day
    ? item.local_end.slice(0, 16)
    : `${timedDefaultDay}T${hhmm(Math.min(startMin + 60, 1439))}`;

  const overlay = openOverlay(`
    <div class="modal cal-modal cal-modal--form" role="dialog" aria-modal="true" aria-labelledby="cal-form-title">
      <h2 class="modal__title" id="cal-form-title">${isEdit ? "Editar evento" : "Nuevo evento"}</h2>
      <form id="cal-event-form" novalidate>
        <p class="cal-readonly-notice" id="cal-f-readonly" hidden>
          Calendario de solo lectura: este evento no se puede modificar.
        </p>
        <div class="form-group">
          <label for="cal-f-title">Título *</label>
          <input type="text" id="cal-f-title" maxlength="200" required
                 value="${esc(isEdit ? item.title : "")}">
        </div>
        <div class="form-group cal-check">
          <label for="cal-f-allday">
            <input type="checkbox" id="cal-f-allday" ${initialAllDay ? "checked" : ""}>
            Todo el día
          </label>
        </div>
        <div class="form-row" id="cal-f-timed" ${initialAllDay ? "hidden" : ""}>
          <div class="form-group">
            <label for="cal-f-start">Inicio *</label>
            <input type="datetime-local" id="cal-f-start" value="${esc(initialStartDT)}">
          </div>
          <div class="form-group">
            <label for="cal-f-end">Fin *</label>
            <input type="datetime-local" id="cal-f-end" value="${esc(initialEndDT)}">
          </div>
        </div>
        <div class="form-row" id="cal-f-dates" ${initialAllDay ? "" : "hidden"}>
          <div class="form-group">
            <label for="cal-f-startdate">Fecha de inicio *</label>
            <input type="date" id="cal-f-startdate" value="${esc(initialStartDay)}">
          </div>
          <div class="form-group">
            <label for="cal-f-enddate">Fecha de fin (inclusive) *</label>
            <input type="date" id="cal-f-enddate" value="${esc(initialEndDay)}">
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label for="cal-f-location">Ubicación</label>
            <input type="text" id="cal-f-location" maxlength="200"
                   value="${esc(isEdit ? item.location || "" : "")}">
          </div>
          <div class="form-group">
            <label for="cal-f-status">Estado</label>
            <select id="cal-f-status">
              <option value="confirmed">Confirmado</option>
              <option value="tentative">Tentativo</option>
              <option value="cancelled">Cancelado</option>
            </select>
          </div>
        </div>
        <div class="form-group">
          <label for="cal-f-desc">Descripción</label>
          <textarea id="cal-f-desc" rows="3" maxlength="2000">${esc(
            isEdit ? item.description || "" : ""
          )}</textarea>
        </div>
        <div class="form-group cal-links" id="cal-f-links-group">
          <span class="cal-links__heading" id="cal-links-heading">Vínculos</span>
          <p class="cal-links__hint text-muted" id="cal-links-hint">
            Relaciona este evento con tareas, proyectos o hábitos.
          </p>
          <div class="cal-links__pickers" id="cal-links-pickers">
            <label class="sr-only" for="cal-f-link-type">Tipo de entidad</label>
            <select id="cal-f-link-type" aria-describedby="cal-links-status">
              <option value="task">Tarea</option>
              <option value="project">Proyecto</option>
              <option value="habit">Hábito</option>
            </select>
            <label class="sr-only" for="cal-f-link-entity">Entidad para vincular</label>
            <select id="cal-f-link-entity" disabled aria-describedby="cal-links-status">
              <option value="">Cargando…</option>
            </select>
            <button type="button" class="btn btn--secondary btn--sm" id="cal-f-link-add" disabled>
              Vincular
            </button>
          </div>
          <p class="cal-links__status text-muted" id="cal-links-status" role="status"></p>
          <ul class="cal-links__list" id="cal-f-links-list"></ul>
        </div>
        <p class="cal-form-error" id="cal-form-error" role="alert" hidden></p>
        <div class="modal__actions cal-modal__actions">
          ${
            isEdit
              ? `<button type="button" class="btn btn--danger" id="cal-form-delete">Eliminar</button>
                 <span class="cal-actions-spacer"></span>`
              : ""
          }
          <button type="button" class="btn btn--secondary" id="cal-form-cancel">Cancelar</button>
          <button type="submit" class="btn btn--primary">Guardar</button>
        </div>
      </form>
    </div>`);

  const form = overlay.querySelector("#cal-event-form");
  const titleInput = overlay.querySelector("#cal-f-title");
  const allDayInput = overlay.querySelector("#cal-f-allday");
  const timedRow = overlay.querySelector("#cal-f-timed");
  const datesRow = overlay.querySelector("#cal-f-dates");
  const startInput = overlay.querySelector("#cal-f-start");
  const endInput = overlay.querySelector("#cal-f-end");
  const startDateInput = overlay.querySelector("#cal-f-startdate");
  const endDateInput = overlay.querySelector("#cal-f-enddate");
  const statusInput = overlay.querySelector("#cal-f-status");
  const locationInput = overlay.querySelector("#cal-f-location");
  const descInput = overlay.querySelector("#cal-f-desc");
  const errorEl = overlay.querySelector("#cal-form-error");

  if (isEdit) statusInput.value = item.status;

  function showError(message) {
    errorEl.textContent = message;
    errorEl.hidden = !message;
    if (message) titleInput.focus();
  }

  // --- Vínculos (CAL-003 Sprint B) ------------------------------------------
  // Estado local del editor: el conjunto completo viaja en `links` al
  // guardar (POST/PATCH con semántica de reemplazo por conjunto, ya
  // implementada en el backend). Las entidades disponibles se cargan una
  // sola vez por apertura del modal; cambiar de tipo solo repinta el
  // desplegable, sin volver a consultar la API.
  const isReadOnlyCalendar =
    isEdit && ctx.readOnlyCalendars.has(item.calendar_id);
  const formLinks = isEdit
    ? (item.links || []).map((link) => ({
        entity_type: link.entity_type,
        entity_id: link.entity_id,
        title: link.title || link.entity_id,
      }))
    : [];
  const linkCatalog = { task: [], project: [], habit: [] };
  const linkLoadFailed = { task: false, project: false, habit: false };
  let linksLoaded = false;

  const linksListEl = overlay.querySelector("#cal-f-links-list");
  const linkTypeEl = overlay.querySelector("#cal-f-link-type");
  const linkEntityEl = overlay.querySelector("#cal-f-link-entity");
  const linkAddBtn = overlay.querySelector("#cal-f-link-add");
  const linkStatusEl = overlay.querySelector("#cal-links-status");
  const linksPickersEl = overlay.querySelector("#cal-links-pickers");
  const linksHintEl = overlay.querySelector("#cal-links-hint");
  const readonlyNoticeEl = overlay.querySelector("#cal-f-readonly");

  const LINK_PLURALS = { task: "tareas", project: "proyectos", habit: "hábitos" };

  function linkLabel(type) {
    return LINK_LABELS[type] || type;
  }

  function renderLinkChips() {
    linksListEl.innerHTML = formLinks
      .map(
        (link, index) => `
        <li class="cal-links__chip">
          <span class="cal-links__chip-text">${esc(linkLabel(link.entity_type))}: ${esc(link.title)}</span>
          ${
            isReadOnlyCalendar
              ? ""
              : `<button type="button" class="cal-links__remove" data-link-index="${index}"
                   aria-label="Quitar vínculo ${esc(linkLabel(link.entity_type))} ${esc(link.title)}">&times;</button>`
          }
        </li>`
      )
      .join("");
  }

  function availableEntities(type) {
    const chosen = new Set(
      formLinks.map((link) => `${link.entity_type}:${link.entity_id}`)
    );
    return (linkCatalog[type] || []).filter(
      (entity) => !chosen.has(`${type}:${entity.id}`)
    );
  }

  function fillEntitySelect() {
    const type = linkTypeEl.value;
    const plural = LINK_PLURALS[type] || type;
    if (!linksLoaded) {
      linkEntityEl.innerHTML = '<option value="">Cargando…</option>';
      linkEntityEl.disabled = true;
      linkAddBtn.disabled = true;
      return;
    }
    if (linkLoadFailed[type]) {
      linkEntityEl.innerHTML = '<option value="">No disponible</option>';
      linkEntityEl.disabled = true;
      linkAddBtn.disabled = true;
      linkStatusEl.textContent = `No se pudieron cargar las ${plural}. El resto del formulario sigue disponible.`;
      return;
    }
    const options = availableEntities(type);
    if (!options.length) {
      linkEntityEl.innerHTML = `<option value="">Sin ${plural} para vincular</option>`;
      linkEntityEl.disabled = true;
      linkAddBtn.disabled = true;
      linkStatusEl.textContent = linkCatalog[type].length
        ? `Todas las ${plural} ya están vinculadas.`
        : `No hay ${plural} disponibles.`;
      return;
    }
    linkEntityEl.innerHTML =
      `<option value="">Seleccionar…</option>` +
      options
        .map((entity) => {
          const name = entity.title || entity.name || entity.id;
          return `<option value="${esc(entity.id)}">${esc(name)}</option>`;
        })
        .join("");
    linkEntityEl.disabled = false;
    linkAddBtn.disabled = true;
    linkStatusEl.textContent = "";
  }

  async function loadLinkCatalog() {
    const endpoints = { task: "/tasks", project: "/projects", habit: "/habits" };
    await Promise.all(
      Object.entries(endpoints).map(async ([type, path]) => {
        try {
          const data = await api(ctx, path);
          linkCatalog[type] = Array.isArray(data) ? data : [];
        } catch (error) {
          // Un fallo aislado no bloquea el resto del formulario (B10).
          linkLoadFailed[type] = true;
        }
      })
    );
    linksLoaded = true;
    fillEntitySelect();
  }

  // Tras re-renderizar (agregar/quitar chip) el botón "Vincular" se
  // deshabilita o se reemplota y el foco cae a <body>, con lo que ESC y la
  // trampa de Tab del modal dejan de recibir eventos. Restablecer el foco en
  // un control todavía habilitado del editor de vínculos (KB-1).
  function restoreLinkFocus() {
    const active = document.activeElement;
    if (active && active !== document.body && !active.disabled) return;
    const target = !linkEntityEl.disabled
      ? linkEntityEl
      : !linkTypeEl.disabled
        ? linkTypeEl
        : null;
    if (target) target.focus();
  }

  linkTypeEl.addEventListener("change", fillEntitySelect);

  linkEntityEl.addEventListener("change", () => {
    linkAddBtn.disabled = !linkEntityEl.value;
    if (linkEntityEl.value) linkStatusEl.textContent = "";
  });

  linkAddBtn.addEventListener("click", () => {
    const type = linkTypeEl.value;
    const id = linkEntityEl.value;
    if (!id) return;
    const entry = linkCatalog[type].find((entity) => entity.id === id);
    if (!entry) return;
    // Sin duplicados: el mismo par (tipo, id) solo puede aparecer una vez.
    if (formLinks.some((l) => l.entity_type === type && l.entity_id === id)) {
      linkStatusEl.textContent = "Ese vínculo ya está agregado.";
      return;
    }
    formLinks.push({
      entity_type: type,
      entity_id: id,
      title: entry.title || entry.name || id,
    });
    renderLinkChips();
    fillEntitySelect();
    restoreLinkFocus();
  });

  linksListEl.addEventListener("click", (event) => {
    const removeBtn = event.target.closest("[data-link-index]");
    if (!removeBtn) return;
    const index = Number(removeBtn.dataset.linkIndex);
    if (!Number.isInteger(index) || index < 0 || index >= formLinks.length) {
      return;
    }
    formLinks.splice(index, 1);
    renderLinkChips();
    fillEntitySelect();
    restoreLinkFocus();
  });

  if (isReadOnlyCalendar) {
    // Modo consulta (B11): los vínculos existentes se muestran sin
    // acciones de edición y el formulario queda deshabilitado.
    readonlyNoticeEl.hidden = false;
    linksPickersEl.hidden = true;
    linksHintEl.hidden = true;
    linkStatusEl.hidden = true;
    form.querySelectorAll("input, textarea, select, button").forEach((control) => {
      if (control.id === "cal-form-cancel") return;
      control.disabled = true;
    });
    const deleteBtn = overlay.querySelector("#cal-form-delete");
    if (deleteBtn) deleteBtn.hidden = true;
  }

  renderLinkChips();
  if (!isReadOnlyCalendar) {
    fillEntitySelect();
    loadLinkCatalog();
  }

  allDayInput.addEventListener("change", () => {
    const allDay = allDayInput.checked;
    timedRow.hidden = allDay;
    datesRow.hidden = !allDay;
    if (allDay && !startDateInput.value) {
      startDateInput.value = startDay;
      endDateInput.value = startDay;
    }
  });

  function buildPayload() {
    const title = titleInput.value.trim();
    if (!title) return { error: "El título es obligatorio" };

    const description = descInput.value;
    const location = locationInput.value;
    const status = statusInput.value;
    const payload = {};

    // Vínculos (Sprint B): el conjunto completo viaja en alta; en edición
    // solo se incluye si difiere del persistido (PATCH omite lo no
    // modificado y el backend conserva los vínculos actuales).
    const nextLinks = formLinks.map((link) => ({
      entity_type: link.entity_type,
      entity_id: link.entity_id,
    }));
    let linksPayload = null;
    if (!isEdit) {
      linksPayload = nextLinks;
    } else {
      const currentSet = new Set(
        (item.links || []).map((l) => `${l.entity_type}:${l.entity_id}`)
      );
      const nextSet = new Set(
        nextLinks.map((l) => `${l.entity_type}:${l.entity_id}`)
      );
      const linksChanged =
        currentSet.size !== nextSet.size ||
        [...nextSet].some((key) => !currentSet.has(key));
      if (linksChanged) linksPayload = nextLinks;
    }

    if (allDayInput.checked) {
      const start = startDateInput.value;
      const end = endDateInput.value || start;
      if (!start) return { error: "La fecha de inicio es obligatoria" };
      if (end < start) {
        return { error: "La fecha de fin debe ser posterior o igual a la de inicio" };
      }
      if (isEdit) {
        if (title !== item.title) payload.title = title;
        if (description !== (item.description || "")) {
          payload.description = description || null;
        }
        if (location !== (item.location || "")) payload.location = location || null;
        if (status !== item.status) payload.status = status;
        const currentStart = item.start_date;
        const currentEnd = item.end_date || item.start_date;
        const typeChanged = !item.all_day;
        if (typeChanged) {
          payload.all_day = true;
          payload.start_date = start;
          payload.end_date = end;
        } else {
          if (start !== currentStart) payload.start_date = start;
          if (end !== currentEnd) payload.end_date = end;
        }
      } else {
        Object.assign(payload, {
          title,
          description: description || null,
          location: location || null,
          status,
          all_day: true,
          start_date: start,
          end_date: end,
        });
      }
      if (linksPayload !== null) payload.links = linksPayload;
      return { payload };
    }

    const startValue = startInput.value;
    const endValue = endInput.value;
    if (!startValue || !endValue) {
      return { error: "La hora de inicio y la de fin son obligatorias" };
    }
    const startWall = startValue.slice(0, 16);
    const endWall = endValue.slice(0, 16);
    if (endWall <= startWall) {
      return { error: "La hora de fin debe ser posterior a la de inicio" };
    }
    // Juego local completo: el backend es la autoridad sobre UTC y DST.
    const localStart = wallToLocalIso(startWall, ctx.tz);
    const localEnd = wallToLocalIso(endWall, ctx.tz);

    if (isEdit) {
      if (title !== item.title) payload.title = title;
      if (description !== (item.description || "")) {
        payload.description = description || null;
      }
      if (location !== (item.location || "")) payload.location = location || null;
      if (status !== item.status) payload.status = status;
      if (item.all_day) {
        payload.all_day = false;
        payload.local_start = localStart;
        payload.local_end = localEnd;
        payload.timezone = ctx.tz;
      } else {
        const currentStart = item.local_start.slice(0, 16);
        const currentEnd = item.local_end.slice(0, 16);
        if (startWall !== currentStart || endWall !== currentEnd) {
          payload.local_start = localStart;
          payload.local_end = localEnd;
          payload.timezone = ctx.tz;
        }
      }
    } else {
      Object.assign(payload, {
        title,
        description: description || null,
        location: location || null,
        status,
        all_day: false,
        local_start: localStart,
        local_end: localEnd,
        timezone: ctx.tz,
      });
    }
    if (linksPayload !== null) payload.links = linksPayload;
    return { payload };
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const { payload, error } = buildPayload();
    if (error) {
      showError(error);
      return;
    }
    if (isEdit && Object.keys(payload).length === 0) {
      closeOverlay();
      showToast("Sin cambios para guardar", "info");
      return;
    }
    showError("");
    const submitBtn = form.querySelector('[type="submit"]');
    submitBtn.disabled = true;
    try {
      if (isEdit) {
        await api(ctx, `/calendar/events/${item.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        showToast("Evento actualizado", "success");
      } else {
        await api(ctx, "/calendar/events", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast("Evento creado", "success");
      }
      closeOverlay();
      await refresh(ctx);
    } catch (err) {
      submitBtn.disabled = false;
      showError(err.message);
    }
  });

  overlay.querySelector("#cal-form-cancel").addEventListener("click", closeOverlay);
  const deleteBtn = overlay.querySelector("#cal-form-delete");
  if (deleteBtn) {
    deleteBtn.addEventListener("click", () => deleteEvent(ctx, item));
  }
}

// --- Cableado de la vista --------------------------------------------------------

function bindBodyEvents(ctx, body) {
  body.addEventListener("pointermove", (event) => {
    if (
      event.pointerType === "touch" ||
      !window.matchMedia("(hover: hover) and (pointer: fine)").matches
    ) {
      return;
    }
    const column = event.target.closest(".cal-col");
    if (!column) return;
    const rect = column.getBoundingClientRect();
    const slotHeight = rect.height / 48;
    if (!slotHeight) return;
    const position = Math.max(0, Math.min(rect.height - 0.01, event.clientY - rect.top));
    const slot = Math.min(47, Math.floor(position / slotHeight));
    column.style.setProperty("--cal-hover-top", `${slot * slotHeight}px`);
    column.style.setProperty("--cal-hover-height", `${slotHeight}px`);
  });

  body.addEventListener("click", (event) => {
    const eventBtn = event.target.closest("[data-event-id]");
    if (eventBtn) {
      openDetail(ctx, eventBtn.dataset.eventId);
      return;
    }

    const gotoBtn = event.target.closest("[data-goto-date]");
    if (gotoBtn) {
      gotoDay(ctx, gotoBtn.dataset.gotoDate);
      return;
    }

    const pickBtn = event.target.closest("[data-pick-day]");
    if (pickBtn) {
      setAnchor(ctx, pickBtn.dataset.pickDay);
      renderBody(ctx);
      return;
    }

    // Creación por click en la rejilla del mes (DESIGN §10.4): el click cae
    // en la celda (no en un chip ni en el número, que navegan).
    const createCell = event.target.closest("[data-create-date]");
    if (createCell) {
      openEventForm(ctx, {
        mode: "create",
        preset: { date: createCell.dataset.createDate, minutes: 9 * 60 },
      });
      return;
    }

    const col = event.target.closest(".cal-col");
    if (col && col.dataset.date) {
      const rect = col.getBoundingClientRect();
      const ratio = (event.clientY - rect.top) / rect.height;
      const minutes = Math.max(
        0,
        Math.min(
          1410,
          Math.round((ratio * 1440) / 30) * 30
        )
      );
      openEventForm(ctx, {
        mode: "create",
        preset: { date: col.dataset.date, minutes },
      });
    }
  });
}

function installKeyNav(ctx) {
  if (keyHandler) document.removeEventListener("keydown", keyHandler);
  keyHandler = (event) => {
    const root = document.getElementById("cal-root");
    if (!root) {
      document.removeEventListener("keydown", keyHandler);
      keyHandler = null;
      return;
    }
    if (activeOverlay) return;
    const target = event.target;
    if (target && target.closest && target.closest("input, textarea, select, [contenteditable]")) {
      return;
    }
    if (event.key === "ArrowLeft" || event.key === "PageUp") {
      event.preventDefault();
      step(ctx, -1);
    } else if (event.key === "ArrowRight" || event.key === "PageDown") {
      event.preventDefault();
      step(ctx, 1);
    }
  };
  document.addEventListener("keydown", keyHandler);
}

export async function renderCalendarView(container, apiBase) {
  destroyCalendarView();
  lastWasMobile = isMobile();
  container.classList.remove("card");
  container.classList.add("calendar-page");

  const ctx = {
    apiBase,
    view: viewFromHash(),
    anchor: persistedAnchor || null,
    monthDay: persistedAnchor ? Number(persistedAnchor.slice(8, 10)) : null,
    tz: DEFAULT_TZ,
    items: [],
    calendars: new Map(),
    readOnlyCalendars: new Set(),
    loading: true,
    error: null,
  };
  currentCtx = ctx;

  container.innerHTML = `
    <div id="cal-root">
      <div class="section-header">
        <div>
          <h1>Calendario</h1>
          <p class="subtitle">Eventos, vencimientos y hábitos</p>
        </div>
        <button type="button" class="btn btn--primary" id="cal-new-btn">Nuevo evento</button>
      </div>

      <div class="cal-toolbar" role="toolbar" aria-label="Navegación del período">
        <div class="cal-toolbar-nav">
          <button type="button" class="btn btn--ghost" id="cal-prev" aria-label="Período anterior">&#8249;</button>
          <button type="button" class="btn btn--ghost" id="cal-today">Hoy</button>
          <button type="button" class="btn btn--ghost" id="cal-next" aria-label="Período siguiente">&#8250;</button>
        </div>
        <h2 class="cal-period" id="cal-period" aria-live="polite"></h2>
        <nav class="cal-views" aria-label="Vista del calendario">
          <a class="btn btn--sm" href="#/calendar/day" data-view="day">Día</a>
          <a class="btn btn--sm" href="#/calendar/week" data-view="week">Semana</a>
          <a class="btn btn--sm" href="#/calendar/month" data-view="month">Mes</a>
        </nav>
      </div>

      <section class="cal-card" aria-label="Calendario">
        <div id="cal-body"></div>
      </section>
    </div>`;

  const root = container.querySelector("#cal-root");
  const body = container.querySelector("#cal-body");

  root.querySelector("#cal-prev").addEventListener("click", () => step(ctx, -1));
  root.querySelector("#cal-next").addEventListener("click", () => step(ctx, 1));
  root.querySelector("#cal-today").addEventListener("click", () => {
    setAnchor(ctx, todayIn(ctx.tz));
    refresh(ctx);
  });
  root.querySelector("#cal-new-btn").addEventListener("click", () => {
    openEventForm(ctx, { mode: "create" });
  });

  bindBodyEvents(ctx, body);
  installKeyNav(ctx);

  try {
    const prefs = await api(ctx, "/settings/timezone");
    if (prefs && prefs.timezone) ctx.tz = prefs.timezone;
  } catch (error) {
    ctx.tz = DEFAULT_TZ;
  }

  if (!ctx.anchor) ctx.anchor = todayIn(ctx.tz);
  persistedAnchor = ctx.anchor;

  try {
    const calendars = await api(ctx, "/calendar/calendars");
    for (const calendar of calendars || []) {
      ctx.calendars.set(calendar.id, calendar.color);
      if (calendar.is_read_only) ctx.readOnlyCalendars.add(calendar.id);
    }
  } catch (error) {
    /* los colores son decorativos: sin color hereda `--accent` */
  }

  startNowClock(ctx);
  await refresh(ctx);
}
