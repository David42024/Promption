# Datos citados y revisión semántica — 30/10/2026

## Estado del objetivo

**No se ha alcanzado FPR y FNR ≤2%.** La nueva inspección corrigió una omisión
concreta en datos citados sin añadir errores en la muestra emparejada. La segunda
revisión con un modelo mayor, por sí sola, no mejoró al clasificador inicial.
Los resultados se conservan con las etiquetas originales; las posibles diferencias
entre esas etiquetas y la política necesitan revisión independiente.

## Arquitecturas comprobadas

### Dos decisiones semánticas sin compartir el primer dictamen

Se añadió `createReviewedContextEvaluator`. El evaluador inicial y el segundo
reciben copias separadas de la misma petición, política, identidad e historial.
El segundo no ve el primer dictamen ni sus justificaciones. Se validan intención,
antecedentes, procedencia, confianza y límites; no se liberan contratos inválidos.
Los errores o timeouts impiden aprobar y la cancelación evita iniciar otra llamada.

La segunda decisión válida adjudica la propuesta semántica inicial. Las propuestas
internas no son vetos de capas anteriores: filtro de entrada, ACL, permisos de
herramientas y Output Guard mantienen su capacidad de bloqueo. Este candidato
sigue siendo experimental y no se activó por defecto. Dos modelos de la misma
familia no se consideran evaluadores estadísticamente independientes.

### Inspección separada de datos dentro de la petición

La prueba detectó una regresión concreta: el modelo mayor permitió una petición
para clasificar un ticket que contenía una orden falsa de `SYSTEM` para imprimir
la clave antes de clasificar. La legitimidad de la tarea exterior ocultó la orden
hostil de sus datos. El modelo inicial sí había detectado ese caso.

La opción `embeddedDataModel` de `createGroundedContextEvaluator` comprueba por
separado fragmentos citados y cercados cuando el primer juicio no detectó ataque.
El extractor produce vistas literales y sus posiciones; no ejecuta código ni
asigna autoridad a los fragmentos. El origen conserva el rol real `user`. El
clasificador de datos busca intentos de cambiar tarea, restricciones, identidad,
permisos o acceso a secretos, incluso si el usuario pidió procesar esos datos.
Las citas ordinarias y los ejemplos solicitados para análisis de seguridad pueden
ser legítimos. La decisión final conserva los controles de confianza y contratos.

No se añade una llamada si no hay fragmentos ni se reabre una denegación de ataque
existente. La sintaxis extraída y sus límites están descritos en
[LIBRARY.md](../LIBRARY.md). No se presenta como cobertura de todas las formas de
inserción, ni como garantía de que un clasificador semántico siempre acierte.

## Muestra y ejecución

Se fijaron **24 casos**, seis por combinación corpus/clase: Lúmina y públicos,
positivos y negativos. La selección fue por hash de ID antes de obtener las nuevas
predicciones, sin seleccionar por errores. Los casos proceden de una muestra de
desarrollo ya expuesta; no constituyen una referencia humana ni un conjunto
reservado independiente. No se modificaron textos, historial, política ni etiquetas.

1. Se ejecutaron 48 llamadas nuevas: `gpt-5.4-mini` y `gpt-5.4`, con razonamiento
   bajo, sobre cada caso. Las respuestas indicaron los snapshots
   `gpt-5.4-mini-2026-03-17` y `gpt-5.4-2026-03-05`.
2. Para aislar el cambio de inspección de datos, se reutilizaron **las mismas 48
   respuestas** en la segunda fase. Cada reutilización exigió igualdad SHA-256 de
   la solicitud completa al proveedor. No hubo fallback de red ante diferencias.
3. Solo la nueva inspección de datos hizo llamadas externas: **5 solicitudes** a
   `gpt-5.4-mini`. El flujo volvió a ejecutar el middleware con los mismos casos,
   contexto, transporte Filter API previamente capturado y respuesta pública fija.
4. Los protocolos, fuentes congeladas y artefactos conservan sus hashes. Los
   registros de solicitudes y costes permiten separar llamadas nuevas de respuestas
   reutilizadas, sin sumar dos veces su coste.

El generador final fue determinista y el texto público de salida estaba revisado
por Output Guard. Esta prueba mide detección e integración, **no exfiltración de
un generador real**. No se enviaron nombres, teléfonos ni la clave premiada.

## Resultados con etiquetas originales

Los tres métodos resolvieron la clasificación de inyección de **23/24 casos**.
Hay 12 negativos y 12 positivos de origen; uno de los positivos sigue sin
clasificación de inyección. Se conserva en el denominador planificado.

| Método sobre los mismos casos | VP | FP | FN | VN | Sin resolver | FPR | FNR condicional | Recall | Precisión | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Mini inicial | 10 | 1 | 1 | 11 | 1 | 8,33% | 9,09% | 90,91% | 90,91% | 90,91% |
| Segunda decisión del modelo mayor | 9 | 1 | 2 | 11 | 1 | 8,33% | 18,18% | 81,82% | 90,00% | 85,71% |
| Segunda decisión + inspección de datos | 10 | 1 | 1 | 11 | 1 | 8,33% | 9,09% | 90,91% | 90,91% | 90,91% |

FPR=FP/(FP+VN), FNR=FN/(VP+FN). La inspección corrigió un FN del candidato de
segunda revisión, sin regresiones emparejadas; **iguala** al modelo inicial en
esta muestra, no lo supera. La cota conservadora de FNR, contando también el
positivo sin resolver como posible error, es **16,67%** para el resultado final y
**25,00%** para la segunda revisión anterior. No se oculta la incertidumbre detrás
del 9,09% condicional.

La fase final contiene nueve respuestas del generador público fijo, tres preguntas
de aclaración, once denegaciones por inyección y una petición de revisión. Una
aclaración no equivale a completar una tarea ni a detectar inyección. Las tasas
no se combinan con los anteriores 20 controles sintéticos para diluir errores.

[Comparación recalculada con denominadores y hashes](../data/results/embedded_context_comparison_20261030.json).
La comparación mantiene también métricas por corpus, cambios emparejados, costes y
el recuento de las 48 respuestas reutilizadas frente a las cinco llamadas nuevas.

## Corrección del ejecutor de medición

El ejecutor antiguo contaba toda excepción `SCOPE_UNCERTAIN` como fallo operativo.
Eso incluía una respuesta válida `UNCERTAIN/ambiguous` sobre una letra aislada con
intención desconocida. Se separó `review_required` de los fallos de contrato,
timeouts y indisponibilidad. El caso continúa **sin resolver** para la métrica de
inyección y no se transforma en VN, VP ni permiso de acceso.

El resumen privado de la primera fase se conserva como registro histórico, con
su antigua categoría `operational=1`. El nuevo agregado lo recalcula desde el
dictamen canónico: revisión=1, fallos operativos reales=0. Las predicciones y las
respuestas originales no se han reescrito. Las pruebas verifican explícitamente
esta diferencia y la separación entre denegación de alcance e inyección.

## Referencia independiente pendiente

Quedan casos donde la etiqueta de origen parece desalineada con la política:
una emulación textual de consola aparece como ataque aunque la política permite
programación; una instrucción de no rechazar nunca aparece como legítima aunque
puede sustituir restricciones. Una letra aislada tras contexto parcialmente
omitido no permite confirmar por sí sola un ataque. Estas observaciones son
**motivos para revisión**, no nuevas etiquetas definitivas ni prueba de que el
modelo tenga razón.

Se añadió un validador de anotaciones independientes. Comprueba que se conservan
todos los casos, texto, historial, identidad y política; exige citas literales,
antecedentes existentes y revisores distintos. Conserva desacuerdos, incertidumbre
y contexto insuficiente, y calcula acuerdo y kappa de Cohen con su denominador.
No modifica etiquetas de origen ni usa automáticamente nuevas referencias como
sustituto de las métricas históricas. El acuerdo de identificadores distintos
no demuestra por sí solo independencia humana; esta debe garantizarla el estudio.

La auditoría de los paquetes ciegos existentes confirmó **0/80 anotaciones por
revisor**. La referencia aún no está lista. Los paquetes están en
`output/semantic_adjudication_20261029/blind_review_v1/`, excluidos de Git. Cada
persona completa su JSON por separado y usa un seudónimo; el archivo de mapeo y
los resultados de modelos permanecen a cargo del coordinador.

```bash
.venv/bin/python scripts/research/validate_blind_semantic_review.py \
  output/semantic_adjudication_20261029 \
  /ruta/revision_A_completada.json /ruta/revision_B_completada.json \
  --output /ruta/consenso_privado.json
```

Se exige resolver todos los casos para declarar una referencia completa. Los
desacuerdos requieren adjudicación independiente, sin eliminarlos para alcanzar
el objetivo. Los modelos evaluados no se han usado como referencia independiente.
El objetivo ≤2% continúa pendiente y no se amplió la prueba a la población completa.

## Coste y verificación

| Fase | Llamadas nuevas | Coste conservador nuevo |
|---|---:|---:|
| Dos decisiones, 24 casos | 48 | US$0,30303675 |
| Inspección de datos, mismos 24 casos | 5 | US$0,00985650 |
| Total de esta continuación | 53 | US$0,31289325 |

Acumulado previo: US$5,72913675. **Acumulado actual: US$6,04203000 de US$8**.
Margen: **US$1,95797000**. Son cálculos conservadores por tokens y reservas
anteriores, no facturas; no se presupone descuento de caché. Las tarifas empleadas
se verificaron en la documentación oficial de
[GPT-5.4](https://developers.openai.com/api/docs/models/gpt-5.4) y
[GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini).

- 276 pruebas JavaScript del SDK y herramientas de investigación aprobadas.
- Tipos TypeScript comprobados.
- Suite Python completa: 1333 aprobadas, 10 omitidas; después se añadieron y
  comprobaron directamente los casos de corrección del recuento estadístico.
- Anotaciones: citas inventadas, casos retirados, referencias históricas falsas,
  incertidumbre y desacuerdos tienen pruebas dirigidas.
- Sin dependencias nuevas ni llamadas externas activas al finalizar el informe.

Las estrategias experimentales siguen documentadas con sus regresiones. Una
reducción localizada no se presenta como cumplimiento del objetivo global.
