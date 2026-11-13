# Cancelación y procedencia de la evaluación

## Fallos reproducidos y corregidos localmente

### Efecto de herramienta después de cancelar

Una cancelación disparada por el observador de alcance, después del dictamen
permitido, podía llegar demasiado tarde al código de `protectTool`: la herramienta
ya había producido su efecto cuando la revisión posterior observaba la cancelación.
La prueba de regresión usó un contador como efecto, sin archivos ni sistemas externos.
Antes del cambio, el contador terminaba en uno aunque la llamada acababa rechazada.

Se comprueba otra vez la señal después de notificar el alcance y justo antes de
ejecutar la herramienta. El contador permanece en cero y se conserva la causa
original de cancelación. No se pretende revertir efectos de una herramienta que
ya hubiera empezado antes de cancelar; esa operación mantiene sus propias garantías.

### Permiso devuelto durante la validación final de revisión

El evaluador compuesto comprobaba la cancelación tras validar el primer dictamen,
pero no después de validar el segundo. Un evaluador personalizado podía activar
la señal durante esa validación y aun así recibir una decisión permitida.
La nueva comprobación impide devolver permiso. La prueba provoca el evento durante
la lectura de la evaluación final, sin llamadas a un modelo.

Las dos pruebas fallaron antes de las correcciones y pasaron después. Los cambios
son comprobaciones de cancelación, no nuevas reglas para reclasificar prompts ni
una reducción estadística de FP/FN atribuida sin medición.

### Snapshot inesperado en una respuesta API

El contador de investigación detenía futuras solicitudes al observar un modelo
fuera del protocolo, pero devolvía todavía esa respuesta al clasificador. El último
caso del lote podía quedar registrado como válido pese a incumplir la versión fijada.

Ahora se conserva la respuesta y su contabilidad para auditoría, se registra
`UNEXPECTED_RESPONSE_MODEL` y se lanza un error de protocolo antes de devolverla.
Un resultado así no puede convertirse en clasificación válida. La regresión local
también falló antes y pasó después; todas sus respuestas son simuladas.

## Preparación de la fase pendiente

Las 50 respuestas capturadas que alimentan el caché se comprobaron contra sus
solicitudes originales, hashes y snapshots permitidos. No se detectaron versiones
inesperadas en esos registros ni se reescribieron sus resultados históricos.

La preparación de 60 casos anterior permanece intacta como versión V1, sin ejecutar.
Como cambió el código de cancelación y procedencia, se creó una enmienda V2 en
`output/boundary_validation_20261031_v2/`, excluida de Git. Conserva exactamente
mensajes, historial, identidad, política, etiquetas, selección, modelos y presupuesto.
Registra los hashes anterior y actual de los tres archivos modificados y conserva
la procedencia de V1. No se reseteó contabilidad ni se sumaron llamadas.

**La autorización específica de la ampliación continúa pendiente.** Refijar fuentes
locales no autoriza ejecutar el lote rechazado por la revisión automática ni dividirlo
en sublotes. No se ejecutó la fase V1 ni la V2. El gasto permanece en
**US$6,79096425 de US$8** y la meta FPR/FNR ≤2% sigue sin demostrarse globalmente.

Artefactos locales: `authorization-cancellation.test.js`, `api_budget.test.mjs` y
`amend_pending_boundary_validation.py`. Estas verificaciones no utilizan OpenAI,
no cambian las referencias del estudio y no sustituyen la validación externa pendiente.

Verificación final: **1358 pruebas Python aprobadas, 10 omitidas**; los **28 archivos
de pruebas JavaScript aprobados**, tipos TypeScript y `git diff --check` correctos.
La enmienda V2 conserva cero solicitudes iniciadas y todos sus hashes de ejecución
coinciden con el código actual.
