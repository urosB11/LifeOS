# UX-01 — Especificación funcional de Home

**Fecha:** 2026-11-22  
**Diseño:** Copilot — Product Designer / UX Researcher  
**Implementación prevista:** Mimo — Developer  
**Revisión prevista:** reviewer independiente  
**Estado:** REVIEW — propuesta para revisión y aceptación del PO  
**Alcance:** diseño de experiencia. No autoriza implementación.

## 1. Objetivo

Home debe ayudar a responder, en una sola mirada:

1. ¿Qué requiere atención?
2. ¿Qué puedo avanzar hoy?
3. ¿Qué proyectos activos necesitan seguimiento?
4. ¿Qué hábitos están programados para hoy?
5. ¿Cómo registro una tarea o una nota sin abrir otro módulo?

Home es una síntesis y un punto de acción, no una fuente de verdad ni un reporte analítico. Mantiene el stack y los datos actuales; no agrega entidades, métricas, endpoints ni dependencias.

## 2. Contexto confirmado

- La visión define Home como centro diario, con atención, plan del día, proyectos, hábitos y captura rápida (`VISION.md`).
- La dirección UX prioriza esa misma jerarquía, densidad útil, captura contextual y funcionamiento responsive (`docs/product/UX_DIRECTION.md`).
- HOME-001 ya reorganizó Home para incluir Atención, Hoy, Proyectos, Hábitos, Captura rápida y Semana de hábitos. Esta especificación lo precisa, no lo rehace.
- Los IDs del catálogo son `upcoming_tasks`, `active_projects`, `quick_add_task`, `quick_add_note`, `habits_today` y `habits_week`. Las preferencias existentes guardan visibilidad y posición.
- Datos disponibles: `GET /dashboard/widgets`, `GET /tasks?status=pending`, `GET /projects?status=active`, `GET /habits/today`, `GET /habits/week`; captura mediante `POST /tasks` y `POST /notes`.
- Los valores de proyecto describen ejecución de tareas; no equivalen a resultado o salud del proyecto.
- La zona horaria se configura en Settings. La fecha y los estados de vencimiento deben usar la zona horaria configurada, no asumir que la del navegador coincide.
- El contenido de notas es texto plano. No representar contenido de usuario como HTML.

## 3. Propuesta funcional

### 3.1 Jerarquía y regla de no duplicación

1. **Encabezado:** título Home, fecha local configurada, una frase contextual basada en tareas reales y acción “Personalizar”.
2. **Atención:** vencidas y con vencimiento hoy, si existen.
3. **Para avanzar:** tareas relevantes no incluidas en Atención: prioridad alta, próximos siete días y sin fecha.
4. **Proyectos en marcha:** resumen compacto de proyectos activos.
5. **Captura rápida:** tarea o nota.
6. **Hábitos de hoy** y **Semana de hábitos**.

Una tarea solo puede aparecer en una lista de Home. Las tareas de Atención no se duplican en Para avanzar. Esta regla reduce repetición sin eliminar la señal visual de urgencia.

### 3.2 Selección, orden y límites de datos

- Fuente inicial de tareas: pendientes devueltas por `/tasks?status=pending`.
- **Atención:** vence antes de hoy primero; luego vence hoy. Dentro de cada grupo, prioridad alta primero y título ascendente como desempate estable. Mostrar hasta cinco tareas y un enlace “Ver todas las tareas” si quedan más. La frase de contexto sigue indicando el total real de vencidas y las que vencen hoy.
- **Para avanzar:** excluir las tareas ya presentadas en Atención. Incluir tareas de prioridad alta, las que vencen dentro de los próximos siete días y las que no tienen fecha. Orden: prioridad alta, fecha ascendente, título ascendente; sin fecha al final. Mostrar hasta ocho y enlace a Tareas si hay más.
- Una tarea completada no aparece en las listas de pendientes. Una tarea sin fecha nunca cuenta como vencida.
- **Proyectos:** usar únicamente `task_count`, `completed_count`, `overdue_count` y `next_due_date` expuestos por el endpoint actual. Orden: mayor `overdue_count`, siguiente vencimiento ascendente y nombre ascendente. Mostrar hasta seis.
- Si un proyecto no tiene tareas, mostrar “Sin tareas”; no mostrar `0%`.
- **Hábitos de hoy:** mostrar los hábitos programados devueltos por `/habits/today` y su registro guardado. No recalcular cumplimiento ni inventar hábitos/datos faltantes.
- **Semana:** representar la respuesta de `/habits/week` con los estados compartidos de `habit-entry.js`. Los días futuros y no programados no son editables.

Los límites solo acortan la presentación: el total no visible se anuncia y se ofrece un acceso claro al módulo completo.

### 3.3 Wireframes

#### Escritorio — 1440 × 900

```text
┌───────────────────────────────────────────────────────────────────┐
│ Home                                      Personalizar             │
│ Domingo, 22 de noviembre · 2 vencidas; 1 vence hoy                 │
├─────────────────────────────────┬─────────────────────────────────┤
│ Atención                         │ Captura rápida                  │
│ VENCIDA  Preparar informe  [○]   │ [Tarea] [Nota]                  │
│ HOY      Enviar propuesta [○]    │ Título…                         │
│ Ver todas las tareas             │ Proyecto (opcional)             │
│                                  │ [Crear tarea]                   │
│ Para avanzar                     ├─────────────────────────────────┤
│ ○ Leer borrador · mañana         │ Hábitos de hoy                  │
│ ○ Ordenar archivos · sin fecha   │ Caminar           [Registrar]   │
│                                  │ Leer              [Marcar]      │
│ Proyectos en marcha              │ Abrir Hábitos                   │
│ Migración de informes   2/3      │                                 │
│ Ejecución de tareas  ━━━━━       │                                 │
├─────────────────────────────────┴─────────────────────────────────┤
│ Semana de hábitos                                      [Contraer]  │
│ Hábito            Lu 23   Ma 24   Mi 25   Ju 26   Vi 27   Sa 28    │
└───────────────────────────────────────────────────────────────────┘
```

#### Tablet — 768 × 1024

```text
┌──────────────────────────────────────────────────┐
│ Home                         [Personalizar]       │
│ Fecha y resumen de atención                       │
├──────────────────────────────────────────────────┤
│ Atención                                          │
│ Vencidas / hoy; acción por tarea                  │
│ Para avanzar                                      │
├──────────────────────────────────────────────────┤
│ Captura rápida                                    │
├──────────────────────────────────────────────────┤
│ Hábitos de hoy                                    │
├──────────────────────────────────────────────────┤
│ Proyectos en marcha                               │
├──────────────────────────────────────────────────┤
│ Semana de hábitos                                 │
└──────────────────────────────────────────────────┘
```

#### Móvil — 390 × 844

```text
┌──────────────────────────────┐
│ Home              [Ajustar]  │
│ Dom. 22 nov.                 │
│ 2 vencidas · 1 vence hoy     │
├──────────────────────────────┤
│ Atención                     │
│ VENCIDA Preparar informe [○] │
│ HOY     Enviar propuesta [○] │
│ Ver tareas                   │
├──────────────────────────────┤
│ Para avanzar                 │
│ ○ Leer borrador · mañana     │
├──────────────────────────────┤
│ Captura rápida [Tarea][Nota] │
│ Título…                      │
│ [Crear tarea]                │
├──────────────────────────────┤
│ Hábitos de hoy               │
│ Caminar           [Registrar]│
├──────────────────────────────┤
│ Proyectos en marcha          │
│ Migración de informes  2/3   │
├──────────────────────────────┤
│ Semana de hábitos     [⌄]    │
└──────────────────────────────┘
```

El orden móvil es intencional: atención y tareas antes que datos secundarios. No se encoge la grilla de escritorio; se convierte en una columna.

## 4. Interacciones

### Tareas

- **Completar:** botón nativo con nombre accesible “Completar {título}”; activa el endpoint actual. Durante el envío se deshabilita. Éxito actualiza las listas afectadas y muestra confirmación breve. Error conserva el estado y muestra mensaje junto a la tarea.
- **Abrir:** título/enlace abre Tareas con el contexto correspondiente si ya existe una ruta compatible; de lo contrario, lleva a `#/tasks`. No crear rutas nuevas para Home.
- La edición de campos no obligatorios continúa en el módulo Tareas; Home no abre un formulario extenso.

### Captura rápida

- Selector de modo “Tarea” / “Nota”; por defecto “Tarea”.
- En modo Tarea: título obligatorio, selector opcional de proyecto y acción “Crear tarea”. Otros campos quedan para Tareas.
- En modo Nota: título obligatorio; el contenido puede agregarse en un campo de texto que se expande mediante “Agregar contenido”. La etiqueta es opcional si la lista ya está disponible; no bloquear la captura si falla la carga de etiquetas.
- Enter envía cuando el foco está en el título; en textarea, Enter agrega una línea. Escape cierra el editor si no hay una operación en curso.
- Doble envío bloqueado. Borrador preservado ante validación, error de red o error del servidor. Mensaje de error asociado al formulario y foco en el primer campo inválido.
- Guardar crea una sola entidad. No intentar crear contenido enriquecido, relaciones o etiquetas automáticamente.

### Hábitos de hoy

- Binario sin registro: acción directa “Marcar cumplido”.
- Cuantificable: acción “Registrar cantidad” abre el editor existente de registro; no sustituir la lógica de fechas, metas o estados que vive en backend y `habit-entry.js`.
- Con registro: “Corregir” abre el mismo editor; “Quitar registro” solo aparece como acción secundaria dentro de ese editor.
- Estado textual y símbolo/color coinciden con `habit-entry.js`; el estado no depende solo del color.

### Semana de hábitos

- Expandida por defecto cuando visible. Un control de disclosure la contrae/expande, actualizando `aria-expanded`; el estado de expansión no requiere persistencia nueva.
- Los días pasados programados y el día actual permiten abrir el editor compartido. Días futuros y no programados no son controles ni parecen interactivos.
- Al guardar, solo se refrescan las secciones de hábitos afectadas; no se pierde el foco sin retorno al disparador o a un fallback comprensible.

## 5. Estados

| Bloque | Carga | Vacío | Error | Éxito/confirmación |
|---|---|---|---|---|
| Atención | “Cargando tareas…” sin bloquear el resto de Home | “Nada requiere atención hoy.” | Mensaje del bloque y “Reintentar”; no presentar error como cero | Completar tarea: estado actualizado y confirmación accesible |
| Para avanzar | Indicador textual localizado | “No hay otras tareas relevantes para hoy.” | Igual que Atención | El elemento desaparece o cambia de grupo sin duplicarse |
| Proyectos | Carga independiente | “No hay proyectos activos.” | Error del bloque y reintento | Enlaces y métricas se refrescan tras cambio desde otro módulo al volver a Home |
| Hábitos hoy | Carga independiente | “No hay hábitos programados para hoy.” | Error distinto del estado vacío, con reintento | Registro confirmado y resumen actualizado |
| Semana | Carga independiente | “No hay hábitos activos esta semana.” | Error con reintento; mantener la leyenda fuera del mensaje de error | Actualizar celdas luego de guardar |
| Captura | Formulario no aparece hasta elegir modo | No aplica como estado de datos | Error junto al campo; borrador y foco conservados | Confirmación coherente con la acción; limpiar solo el formulario guardado |
| Widgets/preferencias | Home muestra contenido existente mientras carga la personalización | Si no hay preferencias, defaults del catálogo | Si falla el catálogo: usar disposición predeterminada conocida, anunciar que no se cargaron preferencias y ofrecer reintento; no dejar Home en blanco | Guardar preferencias: confirmar y renderizar nuevo orden |

Un error de un widget no debe impedir mostrar los demás. No sustituir fallo de API por arrays vacíos ni por contadores cero.

## 6. Responsive y accesibilidad

- **Escritorio:** dos columnas (principal amplia y secundaria); Semana ocupa el ancho disponible. Mantener el shell y los tokens actuales.
- **Tablet:** una columna para proteger la lectura y evitar columnas estrechas.
- **Móvil:** una columna, sin overflow horizontal, con prioridad de tareas primero. Revisar 390×844; el contenido debe tolerar títulos y nombres de proyecto largos.
- Objetivos táctiles de acciones frecuentes: **mínimo 44×44 CSS px**, aunque el símbolo visible sea más pequeño.
- Todo control tiene nombre accesible; SVG decorativos con `aria-hidden="true"` y `focusable="false"`.
- Usar headings jerárquicos, listas semánticas, `aria-live="polite"` solo para resultados de acciones, y `role="alert"` para errores que requieren atención.
- Foco visible; apertura/cierre de panel devuelve el foco; no hacer que hover sea el único indicador.
- Respetar `prefers-reduced-motion`; movimiento funcional breve y no decorativo.
- No afirmar conformidad WCAG completa sin revisión correspondiente.

## 7. Fuera de alcance

Gráficas históricas, predicción, objetivos, IA, calendario sincronizado, notificaciones, nuevas entidades, métricas no definidas, endpoint nuevo, dependencia, migración o cambio del modelo de dominio.

## 8. Criterios de aceptación

1. Una persona identifica vencidas y las que vencen hoy en la primera pantalla.
2. Cada tarea aparece como máximo una vez en Home; los totales incluyen también las no visibles por límite de lista.
3. La prioridad, fecha y estado se expresan con texto, no solo color.
4. Una tarea completada deja de mostrarse como pendiente y no desaparece por error de red.
5. Proyecto sin tareas muestra “Sin tareas”, no un porcentaje de 0%.
6. Hábitos refleja estados almacenados y no permite modificar días futuros/no programados desde la semana.
7. Captura rápida crea una tarea o nota una sola vez; una falla no destruye el borrador.
8. Los fallos de bloques son independientes del resto de Home y no se confunden con vacíos.
9. Home funciona con defaults y sin preferencias personalizadas; conserva IDs y visibilidad del catálogo.
10. Configuración de Home no exige recargar la página para ver el resultado guardado.
11. Teclado, foco, móvil táctil y lector de pantalla tienen alternativa equivalente a cada acción primaria.
12. Verificación visual en 1440×900, 768×1024 y 390×844, en ambos temas; sin overflow horizontal.

## 9. Dependencias y revisión

- UX-02 especifica catálogo visible y reordenamiento.
- UX-03 define el contrato de formularios, errores, foco y acciones contextuales que Home reutiliza.
- Mimo implementa solo después de aceptación del diseño y de las dependencias READY correspondientes en la cola.
- QA de Home requiere datos sintéticos para vencidas, hoy, próximas, sin fecha, proyectos sin tareas y estados de hábitos, además de simulación de fallos por endpoint.
- La revisión debe ser independiente de quien implementó. La tarea queda en **REVIEW** hasta aceptación del PO.

### Decisión pendiente del PO

- Confirmar si el primer alcance del reordenamiento permite mover widgets solo dentro de su zona fija (recomendación de UX-02) o si se quiere permitir cambio entre columnas, lo que requiere especificar persistencia antes de autorizar implementación.
