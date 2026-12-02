# UX-03 — Sistema común de interacciones entre módulos

**Fecha:** 2026-11-22  
**Diseño:** Copilot — Product Designer / UX Researcher  
**Implementación prevista:** Mimo — Developer  
**Revisión prevista:** reviewer independiente  
**Estado:** REVIEW — propuesta para revisión y aceptación del PO  
**Alcance:** contrato UX común para Home, Tareas, Proyectos, Notas, Hábitos y Settings. No autoriza implementación.

## 1. Objetivo

Reducir botones y formularios permanentes sin ocultar acciones esenciales. La persona debe reconocer los mismos patrones entre módulos: acción frecuente directa, edición sencilla junto al elemento, edición extensa en un panel, acciones secundarias en una disclosure accesible y confirmación solo para operaciones destructivas.

Esta especificación define comportamiento y criterios; no exige crear un framework de componentes. Se conserva JavaScript modular nativo y se reutilizan estilos, tokens, `showToast`, `showConfirm` y el editor de hábitos existentes cuando correspondan.

## 2. Principios confirmados

- Formularios compactos, progresivos y resilientes ante errores (`VISION.md`, `UX_DIRECTION.md`).
- Una acción primaria por contexto; acciones destructivas separadas.
- Mantener datos locales, no transmitir información a terceros y representar notas como texto.
- El servidor valida toda mutación; el frontend no reemplaza reglas de negocio.
- Estado vacío y fallo de carga son estados distintos.
- Teclado, foco, etiquetas, contraste y estado no dependiente solo del color.
- No agregar frameworks, dependencias, rutas o entidades para resolver problemas de presentación.

## 3. Contrato común de acciones

| Categoría | Comportamiento |
|---|---|
| Primaria frecuente y reversible | Acción visible sobre el elemento; feedback en el mismo contexto |
| Edición breve | Inline; guardar/cancelar; Enter confirma y Escape descarta mientras no haya petición en curso |
| Edición mult campo | Panel expandible, diálogo o detalle solo cuando se solicita; no dejar inputs permanentes ocupando la vista |
| Acción secundaria | Disclosure “Más acciones” con botones normales y labels descriptivos; no usar iconos sin nombre |
| Destructiva permanente | Separada y confirmada; mostrar qué elemento se eliminará y consecuencias conocidas |
| Transición reversible (completar, archivar, pausar) | Sin confirmación redundante; feedback explícito y opción existente para revertir/restaurar cuando aplique |
| Error de validación/red/API | Mensaje próximo al elemento/formulario; preservar valores; foco en campo inválido o error accionable |
| Operación en curso | Botón deshabilitado y texto “Guardando…”; una petición por acción, sin doble submit |

### 3.1 Cuándo editar inline

Inline solo para cambios cortos y de significado inequívoco: título, prioridad o fecha de tarea; nombre corto de proyecto si se aprueba el mismo comportamiento. No convertir la lectura de notas extensas en `contenteditable`: usar `textarea`/campo de texto nativo y guardado explícito.

### 3.2 Cuándo usar un panel/formulario

Usar panel en contexto si hay varios campos relacionados (crear/editar tarea, proyecto o hábito). El panel está cerrado por defecto, se abre desde una acción clara y no oculta el contenido que la persona necesita para completar el trabajo. En detalle de proyecto, mantener la lista de tareas visible mientras se crea una tarea.

### 3.3 Menús contextuales

- Activación por botón explícito “Más acciones” con `aria-expanded` y `aria-controls`; no mostrar acciones solo al hover o clic derecho.
- Usar botones/enlaces HTML normales dentro de una disclosure, no simular `role="menu"` si no se implementa su navegación completa.
- Escape cierra y devuelve el foco al botón que abrió; Tab sigue un orden natural.
- Menús no contienen la única forma de completar, abrir o editar el elemento.

## 4. Wireframes de patrones compartidos

### Fila de tarea — normal y edición breve

```text
Normal:
┌─────────────────────────────────────────────────────────┐
│ [○] Preparar informe       [Alta] [Vence mañana] [⋯]   │
└─────────────────────────────────────────────────────────┘

Edición de título:
┌─────────────────────────────────────────────────────────┐
│ [○] [Preparar informe________] [Guardar] [Cancelar]     │
│     Error de validación (si corresponde)                │
└─────────────────────────────────────────────────────────┘
```

La prioridad, fecha y proyecto no desaparecen silenciosamente. “Más acciones” puede abrir Editar detalles; Eliminar queda separado y confirmado.

### Proyecto — creación progresiva

```text
Lista normal:
┌──────────────────────────────────────────────────────────┐
│ Proyectos                         [+ Nuevo proyecto]    │
│ Migración de informes · Activo · 2/3 tareas             │
│ Plan de lectura · Activo · Sin tareas                   │
└──────────────────────────────────────────────────────────┘

Alta a pedido:
┌──────────────────────────────────────────────────────────┐
│ Nuevo proyecto                                           │
│ Nombre * [________________________]                      │
│ Descripción [opcional, expandir]                         │
│ [Crear proyecto] [Cancelar]                              │
└──────────────────────────────────────────────────────────┘
```

### Nota — lectura y edición

```text
Vista:
┌──────────────────────────────────────────────────────────┐
│ Título de la nota                     [Editar] [Más ⋯]   │
│ Contenido de texto plano…                                 │
│ Etiquetas / vínculos                                      │
└──────────────────────────────────────────────────────────┘

Edición:
┌──────────────────────────────────────────────────────────┐
│ Título [_______________________________]                 │
│ Contenido                                                 │
│ [textarea.............................................]  │
│ [Guardar cambios] [Cancelar]                              │
└──────────────────────────────────────────────────────────┘
```

### Hábito — registro diario

```text
Sin registro:  Caminar   Meta 5 km        [Registrar]
Cuantificable: Caminar   2 / 5 km         [Corregir]
Registrado:    Leer      Cumplido          [Corregir] [⋯]
```

Todos los estados se expresan con texto y las acciones táctiles tienen área suficiente.

## 5. Contrato por módulo

| Módulo | Primaria contextual | Edición y acciones secundarias | No hacer |
|---|---|---|---|
| **Home** | Completar tarea; registrar hábito; crear tarea/nota desde captura | Edición avanzada se deriva al módulo; personalización usa el contrato de UX-02 | Duplicar una tarea en dos secciones o mostrar formulario largo permanentemente |
| **Tareas** | Completar/reabrir en fila; abrir detalle al activar título; crear desde botón | Editar abre panel actual precargado; edición breve puede ser inline según campo. Eliminar en acciones secundarias con confirmación | Poner eliminar al mismo nivel visual que completar |
| **Proyectos** | Abrir proyecto; crear tarea desde su contexto; transición reversible explícita | Crear proyecto a pedido; edición nombre/descripción en modo editar; archivar/restaurar/otras acciones agrupadas | Mantener siempre visible el alta y formulario de edición; esconder tareas al abrir alta |
| **Notas** | Abrir/leer nota y crear desde “Nueva nota” | Editar título/contenido con editor de texto y `PATCH` existente; etiquetas/vínculos se mantienen con sus controles actuales; eliminar confirmado | Nota creada no editable, `contenteditable` sin semántica, ejecutar HTML/Markdown |
| **Hábitos** | Registrar o corregir el día programado | Usar `openHabitEntryEditor`; editar configuración a pedido; pausar/archivar/restaurar son transiciones reversibles; eliminar confirmado y sujeto a conflicto del backend | Duplicar reglas de calendario/racha en frontend o permitir días futuros/no programados |
| **Settings** | Cambiar tema/zona horaria siguiendo el guardado existente | Preferencias de widgets deben compartir el patrón UX-02 | Repetir un control de orden distinto al de Home |

Los nombres exactos de botones se mantienen consistentes: “Guardar”, “Guardar cambios”, “Cancelar”, “Eliminar”, “Archivar”, “Restaurar”, “Completar”, “Reabrir”. Toast usa el verbo completado correspondiente (“Tarea creada”, “Proyecto archivado”), no mensajes genéricos.

## 6. Formularios, borradores y errores

- Alta con solo los campos obligatorios visibles; campos secundarios se expanden o se muestran por contexto. No exigir datos opcionales para guardar.
- Editar abre valores actuales. Vaciar un campo opcional debe ser una operación explícita para poder limpiarlo, acorde al PATCH existente de Tareas.
- Validar antes del envío para feedback rápido, pero mantener backend como autoridad final.
- Al enviar, deshabilitar Guardar y prevenir doble envío; no vaciar el formulario hasta éxito confirmado.
- Error 4xx/422: traducir al campo si puede identificarse; si no, mensaje general junto al formulario.
- Error de red/5xx: mantener todos los datos introducidos, mostrar “No se pudo guardar. Inténtalo de nuevo.” y habilitar reintento.
- No convertir un error de carga de lista en un estado “No hay elementos”.
- Cancelar una edición abandona cambios no enviados y conserva el dato original. Cancelar una creación descarta su borrador únicamente por acción explícita; Escape cierra panel/modal respetando el mismo resultado de Cancelar.
- Si una vista se actualiza tras una acción, conservar filtros, contexto y foco cuando el elemento siga existiendo. Si cambia/elimina la fila, enfocar el siguiente elemento lógico o el encabezado de la lista.

## 7. Confirmaciones, diálogos y feedback

- Confirmar borrado permanente de tarea, nota, etiqueta si se habilitase, proyecto y hábito; mostrar nombre y consecuencias/restricciones conocidas.
- No pedir confirmación para completar/reabrir tarea, marcar hábito, ocultar un widget o archivar/restaurar un proyecto; son acciones reversibles y deben dar feedback claro.
- Diálogo con `role="dialog"`, `aria-modal="true"`, título asociado, foco inicial pertinente, trampa de Tab/Shift+Tab, Escape para cancelar cuando no hay operación en curso y restauración de foco.
- El clic fuera no confirma ni guarda. En un modal con cambios sin guardar, sigue la regla de confirmar descarte indicada en UX-02.
- `role="status"`/`aria-live="polite"` para éxitos; `role="alert"` para errores que requieren acción. No usar toasts como única ubicación de un error que impide completar un formulario.

## 8. Responsive, teclado y movimiento

- Desktop/tablet: preservar jerarquía; tablas pueden convertirse en listas si las columnas dejan de ser legibles.
- Móvil: reorganizar contenido, nunca limitarse a encoger; controles frecuentes con área objetivo mínima de 44×44 CSS px conforme a la dirección de arquitectura.
- Tab y Shift+Tab siguen el orden visual; Enter activa botones/submit; Escape cancela panel/modal; foco visible.
- Los botones iconográficos tienen nombre accesible; no usar hover-only.
- Panel colapsable usa botón con `aria-expanded`/`aria-controls` o disclosure HTML semántica.
- Transiciones breves para confirmar apertura, movimiento y guardado; `prefers-reduced-motion` elimina animación no esencial.
- Componentes usan los tokens de `vars.css` y estilos compartidos de `components.css`; mantener ambos temas.

## 9. Seguridad y límites

- Notas, nombres, descripciones y etiquetas son texto plano y se escapan/insertan mediante APIs seguras. No ejecutar HTML del usuario.
- No enviar contenido personal a servicios externos; no telemetría.
- No añadir dependencias de menú, modal, drag & drop, editor de texto o estado global.
- No alterar rutas/API ni modelo de datos bajo esta especificación salvo decisión y aprobación documentadas del PO.
- No implementar búsqueda global, subtareas, asignaciones, time tracking o Markdown enriquecido.

## 10. Criterios de aceptación

1. Cada módulo tiene una acción primaria inequívoca y la acción destructiva queda separada.
2. Ningún formulario de alta de Proyecto/Nota/Hábito queda permanentemente abierto sin necesidad; los paneles anuncian su estado y foco.
3. Se puede corregir una nota ya creada usando el contrato existente y el contenido permanece texto plano.
4. Una edición tiene Guardar/Cancelar claros; Escape no guarda cambios.
5. Los borradores sobreviven a validación, error HTTP y error de red; no hay doble envío.
6. Loading, vacío y error se distinguen en cada lista y widget.
7. Los diálogos mantienen y restauran foco; el teclado no escapa mientras el diálogo está abierto.
8. Las acciones frecuentes son utilizables con teclado y touch sin hover.
9. Filtros/contexto sobreviven a una actualización cuando aplique.
10. Los comportamientos visuales y textuales son consistentes entre Home, Tareas, Proyectos, Notas, Hábitos y Settings.
11. Los estados de dominio y las métricas siguen obteniéndose de backend; la UI no inventa progreso o historia.
12. Revisión en ambos temas y 1440×900, 768×1024, 390×844; verificar títulos largos, overflow, foco, errores y estados vacíos.

## 11. Dependencias y entrega

- UX-01 aplica el contrato a la organización de Home.
- UX-02 aplica el contrato a visibilidad, orden y guardado del catálogo de widgets.
- `PATCH /notes/{note_id}` ya existe; la edición de Notas no requiere endpoint nuevo según el código revisado.
- Reutilizar `showConfirm` de `app.js`, `openHabitEntryEditor` de `habit-entry.js` y los componentes/token existentes, sin crear una abstracción global innecesaria.
- Mimo implementa por módulos, evitando un refactor total. Si una interacción exige migración, dependencia o cambio de contrato, detiene solo esa parte y pide decisión al PO.
- Revisión UX/QA debe ser independiente de la implementación. Esta tarea queda en **REVIEW** hasta aceptación del PO.

## 12. Decisiones pendientes del PO

1. Aceptar la edición inline de título/prioridad/fecha de tarea como mejora posterior, o mantener únicamente el panel actual en la primera entrega. **Recomendación:** mantener primero el panel actual y unificar patrones; añadir inline solo si la validación de uso demuestra una mejora concreta.
2. Confirmar si los tres SPEC se ejecutarán como una sola iniciativa de diseño seguida por implementación escalonada, o se registrarán como tareas independientes en la cola. Esta especificación no altera la cola.
