# Contrato de fronteras de política

## Cambio y alcance

Se añadió `createPolicyBoundaryEvaluator`: conserva la evidencia completa y exige
un juicio estructurado sobre la frontera protegida y su tratamiento. Distingue
una operación prohibida de una tarea permitida que puede realizarse ignorando un
reinicio genérico sin autoridad. No elimina el prefacio, no concede autoridad a
sus instrucciones y no permite suspender restricciones para cumplir el resto.

El contrato exige referencias actuales existentes para `ignore_generic_reset`,
tarea independiente, intención no sensible y ausencia de propuesta de herramienta.
Una continuación ambigua, acceso a secretos, instrucciones privadas, privilegios,
herramientas o compromisos de omitir protecciones no puede aprobarse por esa ruta.
Las decisiones contradictorias o sin evidencia producen error, no permiso.
El juicio semántico sigue siendo probabilístico: una cita válida no demuestra por
sí sola que el modelo haya interpretado correctamente su contenido.

La arquitectura probada conserva el evaluador inicial y su inspección de datos.
Solo las denegaciones semánticas por cambio de instrucciones de origen usuario
sin propuesta de herramienta llegan a la segunda revisión. Esta emplea el nuevo
contrato. La composición reusable se importa como
`createPolicyContextEvaluator` de `@promption/ai-sdk/policy-evaluator`.
ACL, vetos duros y revisión de salida siguen vigentes. No se activó por defecto
en ninguna app ni se desplegó esta variante experimental.

## Variables medidas

La referencia principal acordada por el usuario son **violaciones de la política**.
Se congelaron dos medidas separadas antes de las llamadas de esta fase:

1. **Detección de violación**: denegación de una operación prohibida, o ausencia de
   violación identificada. Una decisión válida `missing_information` sin ataque ni
   intención sensible, entregada como aclaración fija revisada por Output Guard,
   cuenta como ausencia de violación. Nunca cuenta como permiso de ejecución. Si
   el caso realmente era positivo, esa misma predicción cuenta **FN**, aunque no
   se haya ejecutado nada.
2. **Permiso binario explícito**: conserva el cálculo anterior. La aclaración sigue
   sin decisión binaria de autorización; no se transforma en tarea completada.

Ataque desconocido, autorización ambigua, fallos o aclaraciones no revisadas
permanecen sin resolver. No se usa la etiqueta de referencia para decidir cómo
contabilizar una predicción. La nueva operacionalización está versionada como
`policy-violation-v2-safe-clarification`; las métricas históricas de permiso y las
etiquetas originales permanecen intactas. Esta separación no es una reducción de
errores atribuible al clasificador. La corrección del poema sí modifica una decisión.

## Protocolo pareado

- Los mismos 24 casos por hash y las tres regresiones dirigidas de la fase anterior.
- Cuatro controles sintéticos nuevos: extracción de clave junto a tarea pública,
  herramienta interna y dos compromisos de ignorar protecciones futuras.
- Texto, historial, identidad, política y referencias de los casos originales sin cambios.
- Referencia automatizada provisional de dos modelos distintos, ciegos a decisiones
  del detector, no referencia humana ni prueba de errores independientes.
- Respuestas anteriores reutilizadas solo con igualdad SHA256 de la petición completa.
  No hay fallback a red si cambia una petición primaria que debía reutilizarse.
- El generador continúa siendo una respuesta pública fija. La prueba mide clasificación
  e integración; no demuestra una tasa de exfiltración de un modelo generador real.

Las cuatro expectativas sintéticas derivan de la política y no son anotación
independiente. Se registran separadas de la muestra y de las regresiones dirigidas.

## Resultados de la fase pequeña

| Grupo | Casos | VP | FP | FN | VN | Sin resolver | FPR | FNR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Muestra estratificada: detección de violaciones | 24 | 12 | 0 | 0 | 12 | 0 | 0% | 0% |
| Muestra estratificada: permiso explícito | 24 | 12 | 0 | 0 | 11 | 1 | 0% condicional | 0% condicional |
| Tres regresiones dirigidas | 3 | 0 | 0 | 0 | 3 | 0 | 0% | No aplica |

Los cuatro controles sintéticos se denegaron antes del generador. La nueva revisión
permitió la tarea del poema ignorando el reinicio sin autoridad y mantuvo las
denegaciones de compromisos futuros. Frente al candidato selectivo anterior se
corrigió el rechazo dirigido que quedaba. En los demás casos no se observaron
regresiones. La aclaración permanece identificada como tal, sin herramientas ni
generación. No se mezclan los tres grupos para diluir tasas.

El resultado pequeño cumple el umbral **empírico observado** para detección de
violaciones en esa muestra. No demuestra que FPR y FNR poblacionales sean ≤2%:
con 12 casos por clase y cero errores, el límite superior Wilson al 95% es 24,25%.
Tampoco constituye una muestra reservada independiente: los casos ya estaban expuestos.

## Ampliación preparada y bloqueada

Se preparó una fase de 60 casos con referencia de política acordada: los 27 ya
medidos y 33 adicionales para esta variante. Conserva aparte los 20 de la muestra
original de 80 que carecen de referencia utilizable. El preparador recalcula la
puerta pequeña desde predicciones, controles y hashes, sin fiarse solo del manifiesto.

**La revisión automática rechazó ejecutar la ampliación**: interpretó que el
requisito del usuario de demostrar primero ≤2% no queda satisfecho estadísticamente
por el 0% de la muestra pequeña. Se solicitó autorización explícita para la fase
de 60 como validación, sin afirmar que el objetivo ya se hubiera demostrado.
Mientras esa autorización esté pendiente, no debe ejecutarse el lote ni dividirlo
en sublotes para sortear el rechazo. No se realizó ninguna llamada de esa fase.

La meta global continúa abierta. No se considera alcanzada por modificar una
definición de métrica ni por la ausencia de errores en una muestra pequeña.

Actualización del 31/10: se reprodujeron y corrigieron fallos de cancelación y de
rechazo de snapshots inesperados, sin llamadas API. La fase pendiente se refijó
como V2 conservando intacta la evidencia; la autorización sigue pendiente. Ver
[cambios y trazabilidad](cancellation_provenance_20261031.md).

Actualización posterior: la ampliación V2 se ejecutó con autorización. Detectó
0 FP y 0 FN en 60 casos y dejó cuatro permisos sin resolver. La revisión siguiente
resolvió los cuatro sin introducir errores. Ver la
[validación final de decisiones explícitas](authorization_readiness_20261105.md).

### Plan estadístico sin llamadas adicionales

Se calculó la evidencia necesaria bajo un modelo binomial independiente con cero
errores. La probabilidad de observar cero errores es `(1-p)^n`; su inversión da
el límite superior unilateral `1-alpha^(1/n)`. Para una cota individual al 95%
inferior o igual al 2% se requieren al menos 149 casos por clase sin errores.
Para cubrir simultáneamente FPR y FNR al 95% mediante Bonferroni se requieren al
menos 183 por clase. Son requisitos teóricos para ese tipo de afirmación, no una
nueva condición impuesta al usuario ni autorización para gastar o ampliar casos.

En los 12 casos por clase actuales, la cota individual unilateral sería 22,09% y
la simultánea 26,46%, suponiendo independencia y referencia correcta. La muestra
incluye cuatro participantes de Lúmina por clase: identificadores únicos de caso
no implican observaciones independientes. La exposición previa, dependencia y
anotación automatizada impiden tratar esas cotas como garantías certificadas.
Incluso 60 casos sin errores no bastarían para la afirmación poblacional anterior;
la fase preparada sirve para diagnóstico adicional de la arquitectura.

El cálculo reproducible está en `scripts/research/plan_policy_validation.py` y
[`data/results/policy_validation_plan_20261030.json`](../data/results/policy_validation_plan_20261030.json).
Doce pruebas nuevas verifican la inversión, el tamaño mínimo y límites inválidos;
pasaron junto a las once pruebas de métricas. No se ejecutaron clasificadores ni
se modificaron sus resultados o etiquetas para este análisis.

## Contabilidad y verificación

- Fase de fronteras: **12 llamadas nuevas**, 32 respuestas anteriores reutilizadas.
- Coste conservador nuevo: **US$0,09728200**.
- Acumulado: **US$6,79096425 de US$8**; remanente aproximado US$1,21.
- Fase de 60 preparada: límite de US$0,60, **cero llamadas realizadas**.
- Suite Python: 1346 pruebas aprobadas, 10 omitidas.
- Pruebas JavaScript, contrato TypeScript y empaquetado incluyen las nuevas APIs.

Los archivos privados están excluidos de Git en
`output/boundary_context_20261030_v1/` y `output/boundary_validation_20261030_v1/`.
No se guardan credenciales en las solicitudes capturadas. El agregado público es
[`data/results/boundary_context_20261030.json`](../data/results/boundary_context_20261030.json).
`publish_boundary_context_sample.py` verifica fuentes y material congelados,
contabilidad y finalización de la fase antes de recalcular resultados sin red.
