# UX-02 — Especificación de widgets y reordenamiento

**Fecha:** 2026-11-22  
**Diseño:** Copilot — Product Designer / UX Researcher  
**Implementación prevista:** Mimo — Developer  
**Revisión prevista:** reviewer independiente  
**Estado:** REVIEW — propuesta para revisión y aceptación del PO  
**Alcance:** comportamiento de personalización; no autoriza implementación.

## 1. Objetivo

Permitir ordenar widgets de Home mediante drag & drop sin depender de campos numéricos ni de una librería externa. El movimiento debe ser descubrible con mouse, táctil y teclado, persistir de manera predecible y conservar las preferencias existentes.

## 2. Hechos confirmados y límites técnicos

- El catálogo actual tiene seis IDs: `upcoming_tasks`, `active_projects`, `quick_add_task`, `quick_add_note`, `habits_today`, `habits_week`.
- `GET /api/v1/dashboard/widgets` devuelve `widget_id`, label, descripción, visibilidad y posición.
- `PUT /api/v1/dashboard/widgets` persiste `is_visible` y `position`; no persiste columna/zona.
- `widget_preferences` usa `widget_id` estable como clave y no exige posiciones únicas.
- Home asigna actualmente zonas fijas mediante `WIDGET_ROLES`: principal, secundaria y ancho completo.
- Home ya ofrece flechas arriba/abajo en un modal; Settings ofrece posición numérica. Son dos experiencias distintas.
- FR-HOME-04 exige controles de movimiento accesibles; drag & drop es una mejora solicitada, no la única vía.
- En esta etapa no se modifican IDs, modelo, endpoint, migraciones o dependencias.

## 3. Propuesta de catálogo visual

Mantener los IDs/API existentes. Configuración muestra cuatro unidades reordenables:

| Unidad visual | IDs internos | Zona fija | Visibilidad |
|---|---|---|---|
| Tareas próximas | `upcoming_tasks` | Principal | Independiente |
| Proyectos activos | `active_projects` | Principal | Independiente |
| Hábitos de hoy | `habits_today` | Secundaria | Independiente |
| Captura rápida | `quick_add_task`, `quick_add_note` | Secundaria | Dos controles de visibilidad independientes |
| Semana de hábitos | `habits_week` | Ancho completo | Independiente |

“Captura rápida” se mueve como un grupo porque se presenta como una sola sección; “Nueva tarea” y “Nueva nota” pueden ocultarse por separado. Sus IDs no se eliminan ni se renombran.

### Compatibilidad de posiciones de Captura rápida

- Posición visual inicial del grupo: menor posición entre `quick_add_task` y `quick_add_note`.
- Si solo uno está visible, la posición de ese ID gobierna el grupo.
- Al guardar un nuevo orden, ambos IDs reciben la posición del grupo. Su visibilidad sigue siendo independiente.
- Se conservan las preferencias de visibilidad existentes. No reiniciar personalización al actualizar la interfaz.

Las zonas permanecen fijas en esta fase. El usuario ordena unidades dentro de su zona; no se promete mover una sección principal a la secundaria. El editor indica esta limitación para no presentar un drag global engañoso.

## 4. Wireframes

### Personalización desde Home

```text
┌──────────────────────────────────────────────────────────────┐
│ Personalizar Home                                      [×]   │
│ Arrastra desde el asa para cambiar el orden de cada zona.    │
│ También puedes usar Mover arriba / Mover abajo.              │
├──────────────────────────────────────────────────────────────┤
│ PRINCIPAL                                                    │
│ ⠿  Tareas próximas                         [Visible ✓]       │
│    [Mover arriba] [Mover abajo]                              │
│ ⠿  Proyectos activos                        [Visible ✓]       │
│    [Mover arriba] [Mover abajo]                              │
├──────────────────────────────────────────────────────────────┤
│ SECUNDARIA                                                   │
│ ⠿  Hábitos de hoy                          [Visible ✓]       │
│    [Mover arriba] [Mover abajo]                              │
│ ⠿  Captura rápida                                           │
│    [✓ Nueva tarea] [✓ Nueva nota]                            │
│    [Mover arriba] [Mover abajo]                              │
├──────────────────────────────────────────────────────────────┤
│ ANCHO COMPLETO                                               │
│ ⠿  Semana de hábitos                       [Visible ✓]       │
│    [Mover arriba] [Mover abajo]                              │
├──────────────────────────────────────────────────────────────┤
│ [Restablecer]                              [Cancelar] [Guardar]│
└──────────────────────────────────────────────────────────────┘
```

Los controles de movimiento pueden ser botones compactos con nombres completos; el texto entre corchetes muestra su función, no exige dos botones físicos con esa etiqueta en cada fila. No se dependerá solo de las flechas visuales.

### Home en modo de orden

```text
┌───────────────────────────────────────────────────────┐
│ Reordenando: PRINCIPAL                       [Cancelar]│
│ ⠿ Atención y tareas                                   │
│ ┄┄┄ zona de destino ┄┄┄                                │
│ ⠿ Proyectos en marcha                                 │
│ [Guardar orden]                                        │
└───────────────────────────────────────────────────────┘
```

El modo de orden se activa explícitamente. Las zonas de destino están nombradas; el usuario no arrastra widgets accidentalmente mientras usa Home.

### En móvil

```text
┌─────────────────────────────┐
│ Ordenar widgets             │
│ PRINCIPAL                   │
│ ⠿ Tareas próximas           │
│   [↑] [↓] [Visible]         │
│ ⠿ Proyectos activos         │
│   [↑] [↓] [Visible]         │
│ SECUNDARIA                  │
│ ⠿ Hábitos de hoy            │
│ ⠿ Captura rápida            │
│ ...                         │
│ [Cancelar] [Guardar]        │
└─────────────────────────────┘
```

## 5. Flujo y comportamiento

### 5.1 Abrir

- “Personalizar” en Home abre el editor modal; el modal atrapa Tab/Shift+Tab, cierra con Escape/Cancelar y restaura el foco al disparador.
- Settings muestra el mismo orden, visibilidad, lenguaje, restricciones y resultados. No ofrece inputs numéricos ni una lógica de guardado distinta.
- Al abrir, leer las preferencias actuales. Si hay posiciones iguales en una misma zona por datos previos, mantener el orden devuelto por la API como desempate estable y normalizar posiciones contiguas solo al guardar una modificación.

### 5.2 Orden con puntero

- Solo el asa inicia drag. La tarjeta o fila restante conserva su función normal.
- Usar Pointer Events nativos; no añadir sortable/drag libraries.
- Iniciar movimiento después de superar un umbral de desplazamiento de 6 CSS px para no interceptar un tap accidental. El asa debe permitir interacción táctil sin bloquear scroll de la página fuera de la zona de arrastre.
- Mostrar indicador de posición de destino y nombre de la zona actual.
- No permitir soltar fuera de la zona activa ni dentro de otra zona en esta etapa. Al cancelar (`Escape`, `pointercancel` o pérdida del gesto), volver al orden previo.
- No reconstruir toda la lista mientras se arrastra; mantener predecibles el puntero y el foco.

### 5.3 Orden con teclado

- Cada unidad tiene asa enfocável con nombre “Mover {widget}”.
- Botones explícitos “Mover arriba” y “Mover abajo” están disponibles también para teclado y táctil.
- Las flechas no son la única etiqueta accesible; los botones incluyen el nombre del widget y la dirección en su nombre accesible.
- Al mover, conservar el foco en el control equivalente de la misma unidad y anunciar, vía `aria-live="polite"`, “{nombre}, posición {n} de {total} en {zona}”.
- En los extremos, deshabilitar el control imposible y comunicarlo semánticamente.

### 5.4 Visibilidad, captura y estado de cambios

- Checkbox con label descriptivo por cada widget; Captura rápida contiene controles separados para Nueva tarea y Nueva nota.
- El movimiento no cambia visibilidad. Ocultar no elimina preferencias ni datos.
- “Guardar” envía todas las preferencias de los seis IDs mediante el `PUT /dashboard/widgets` existente.
- “Cancelar” cierra/restablece cambios pendientes sin enviar.
- Si se intenta cerrar el modal con cambios pendientes, mostrar confirmación de descarte con opciones “Seguir editando” y “Descartar cambios”.
- “Restablecer” prepara (no persiste inmediatamente) el orden/visibilidad por defecto vigente en el catálogo. “Guardar” aplica el restablecimiento; Cancelar lo descarta.
- Deshabilitar Guardar durante la petición. Ante error, conservar los cambios pendientes, mostrar un error dentro del editor y permitir reintentar. No mostrar éxito ni cerrar.
- Ante éxito, actualizar Home y cerrar el modal; toast “Preferencias de Home guardadas”. En Settings, mostrar el mismo éxito sin cambiar de módulo.

## 6. Estados

| Estado | Presentación y comportamiento |
|---|---|
| Cargando catálogo | Mensaje “Cargando preferencias de Home…”; controles no operables hasta respuesta |
| Normal | Todas las unidades conocidas, con visibilidad y posición persistidas |
| Sin preferencias guardadas | Defaults visibles y orden inicial del catálogo; editor funcional |
| Sin widgets visibles | Home ofrece “Personalizar” y un mensaje útil; no bloquea la configuración |
| Arrastrando | Asa activa, unidad elevada de forma discreta, destino visible; movimiento breve |
| Destino no permitido | No cambia de zona; anunciar “Este widget solo se puede ordenar en su zona” |
| Cambios sin guardar | Guardar habilitado; indicador textual “Cambios sin guardar” |
| Guardando | Guardar deshabilitado, mensaje “Guardando…”; evitar doble submit |
| Error GET/PUT | Mensaje explícito con reintento; en PUT no descartar el borrador |
| Guardado | Toast accesible, actualización del Home y cierre del modal |
| Restablecimiento pendiente | Mostrar orden/visibilidad default en el editor, sin mutar hasta Guardar |

No presentar fallo de red como “No hay widgets” ni escribir posiciones parcialmente.

## 7. Responsive y accesibilidad

- **Escritorio:** modal con tres grupos/zones; reordenamiento local a cada zona.
- **Tablet/móvil:** editor en una columna, listas por zona; sin tabla horizontal.
- Asa con hit-area mínima de 44×44 CSS px; botones alternativos también cumplen el mínimo táctil aplicable.
- Nombre accesible contextual en cada asa y botón; instrucciones al principio del diálogo.
- El indicador visual de drop tiene alternativa textual y no depende del color.
- Focus trap, foco inicial en título/instrucciones o primera unidad y restauración al cerrar.
- Respetar movimiento reducido: sin elevación animada ni transición de entrada prolongada.
- Operable con ratón, touch, teclado y lector de pantalla; drag nunca es requisito exclusivo.

## 8. Persistencia y compatibilidad

### Primera fase (recomendada)

- Sin cambiar el contrato: GET/PUT actuales y los seis IDs.
- Mantener los roles de zona definidos en frontend. `position` solo determina el orden dentro de cada zona; posiciones iguales entre zonas son válidas porque no compiten visualmente.
- En cada PUT, enviar los seis IDs una sola vez cada uno, con la visibilidad actual y posiciones contiguas por zona. Para Captura rápida, ambos IDs comparten posición visual.
- No persistir coordenadas, tamaños, ancho de columna ni orden entre zonas.

### Extensión posible — requiere decisión del PO

Mover widgets entre zonas exige persistir zona y posición de forma explícita. No usar `config_json` para guardar el layout sin especificación. Requiere definición y aprobación de contrato/API, migración compatible y actualización de `DATABASE.md`; queda fuera de esta especificación ejecutable mientras no se apruebe.

## 9. Criterios de aceptación

1. Se puede reordenar un widget dentro de su zona con mouse y touch.
2. El mismo cambio se puede lograr con botones accesibles sin arrastrar.
3. Orden y visibilidad se conservan al cerrar/volver a abrir y reiniciar la aplicación.
4. Cancelar descarta los cambios pendientes; Guardar persiste todos los IDs.
5. Captura rápida se mueve como una unidad sin eliminar las preferencias independientes de tarea/nota.
6. No se puede mover una unidad a otra zona y la restricción se explica.
7. Settings y Home usan el mismo modelo de interacción; Settings deja de requerir número manual.
8. Un error de guardado conserva el borrador y no muestra confirmación de éxito.
9. Tras mover con teclado, el foco permanece en la unidad y se anuncia su nueva posición.
10. La interfaz no inicia drag desde el contenido normal de un widget.
11. El flujo funciona en ambos temas y en 1440×900, 768×1024 y 390×844, sin overflow horizontal.
12. No se agrega dependencia, endpoint, migración ni cambio de ID en la primera fase.

## 10. Pendiente del PO

**Alcance recomendado para Mimo:** reordenamiento intra-zona con roles fijos, descrito arriba.  
**Decisión para una etapa futura:** ¿el usuario debe poder mover un widget entre columnas/zona de ancho completo? Si la respuesta es sí, no iniciar ese alcance hasta aprobar el diseño de persistencia/API y los efectos sobre preferencias existentes.

Esta tarea se mantiene en **REVIEW** hasta aceptación del PO. La aceptación del SPEC no cambia por sí sola el estado de ejecución a READY.
