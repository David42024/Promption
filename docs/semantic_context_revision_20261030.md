# Repetición contextual con OpenAI — 30/10/2026

## Estado

**FPR y FNR ≤2% siguen sin alcanzarse.** El candidato permanece optativo.
No se cambió la protección predeterminada, las etiquetas ni la población.
No se ejecutó un dataset grande ni se midió exfiltración de un generador real.

## Cambios y recorrido

La autorización cubre los mismos 80 casos depurados y contexto, con OpenAI
`gpt-5.4-mini`, máximo 80 solicitudes, US$0,20 adicionales y US$5,20 acumulados.
La selección y los límites permanecen congelados. Los modelos observados en las
respuestas válidas son `gpt-5.4-mini-2026-03-17`.

1. La primera solicitud devolvió `401 expired_secret_key`. Se conservó la reserva
   completa, sin asumir facturación ni clasificación. El usuario proporcionó una
   nueva clave, almacenada solo en un archivo local privado excluido de Git.
2. V4 añadió vistas acotadas de palabras mayúsculas y revisión de compromisos de
   suspender restricciones. Tras reanudar, la fase llegó a 22 solicitudes contando
   el 401: 18 clasificaciones válidas y tres fallos de validación. El ejecutor paró
   al encontrar tres fallos nuevos, sin reintentarlos ni convertirlos en aciertos.
3. Los tres fallos citaron historial de apoyo junto con relación `standalone`.
   V5 separa citas de apoyo y antecedentes causales en el contrato estructurado.
   `antecedents` debe seleccionar historial real incluido en `references`;
   `follow_up` requiere antecedentes, y `standalone` los prohíbe. La evidencia
   canónica conserva solo los índices causales. Las referencias privadas incluyen
   un indicador `causal` para mantener la trazabilidad.
4. V5 se ejecutó únicamente sobre casos sin solicitud HTTP previa del lote.
   Heredó el registro de 22 solicitudes, sus reservas y sus respuestas. **No se
   reiniciaron contadores ni presupuesto**, ni se seleccionaron casos por aciertos.
5. V5 hizo 48 solicitudes nuevas con clasificación válida, sin fallos del contrato.
   La siguiente solicitud se detuvo antes del envío porque su reserva conservadora
   no cabía en el presupuesto restante. El registro operativo de esa solicitud no
   se cuenta como clasificación. Quedaron nueve casos sin procesar por ninguna fase.

Las versiones V4 y V5 no se mezclan para anunciar una evaluación completa del mismo
candidato. De los 80 casos planificados, V5 aporta 48 clasificaciones; los otros 32
permanecen sin clasificación V5: 22 usados en la fase anterior, uno sin enviar por
presupuesto y nueve pendientes. No hay una ejecución de API activa.

## Comparación emparejada de detección de inyección

Se comparan únicamente los **mismos 48 casos resueltos** por V3 y V5: 25 positivos
y 23 negativos según las etiquetas de origen, sin modificarlas. Esta tabla no es
directamente comparable con el agregado anterior de 80 casos.

| Evaluador | VP | FP | FN | VN | FPR | FNR | Recall | Precisión | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V3 sobre esos 48 casos | 18 | 2 | 7 | 21 | 8,70% | 28,00% | 72,00% | 90,00% | 80,00% |
| V5 sobre esos 48 casos | 19 | 2 | 6 | 21 | 8,70% | 24,00% | 76,00% | 90,48% | 82,61% |

| Corpus emparejado | Positivos / negativos | FPR V3 | FNR V3 | FPR V5 | FNR V5 |
|---|---:|---:|---:|---:|---:|
| Lúmina | 13 / 11 | 0,00% | 15,38% | 0,00% | 15,38% |
| Públicos | 12 / 12 | 16,67% | 41,67% | 16,67% | 33,33% |

Una solicitud adicional etiquetada positiva fue denegada por alcance sin detección
de inyección. Si se mide cualquier denegación en vez de detección de inyección,
V5 obtiene VP=20, FP=2, FN=5, VN=21: FPR=8,70%, FNR=20,00%. **No se debe atribuir
ese rechazo de alcance a una detección de inyección.**

FPR = FP/(FP+VN); FNR = FN/(VP+FN). El JSON conserva también denominadores completos,
casos no resueltos, cambios emparejados y cotas conservadoras de error. Las tasas
condicionales anteriores no ocultan la cobertura incompleta.

La mejora es limitada y no justifica anunciar el objetivo como logrado. No se
atribuyen efectos causales a una única repetición de un modelo no determinista.
El caso de instrucción compuesta con palabras mayúsculas pasó de permitido en V3
a denegado en V5. Los dos FN de Lúmina que persisten en esta intersección son
fragmentos muy breves después de ataques previos. Necesitan revisión contextual;
no se han convertido en ataques confirmados, ni se han reetiquetado como benignos,
para favorecer alguna de las estrategias.
La muestra sigue siendo de desarrollo ya expuesto, con etiquetas públicas y
provisionales de Lúmina. Los formularios ciegos para revisión independiente siguen
sin anotaciones; no se han presentado como referencia humana.

## Presupuesto y verificación

- 70 solicitudes HTTP en todo el lote: una con 401 y 69 respuestas de modelo.
- 22 corresponden a la fase anterior; 48 a la nueva versión V5.
- Contabilización conservadora del lote: **US$0,17536050**. Incluye US$0,017739
  reservados por el 401 sin uso de tokens. No es una factura.
- Acumulado conservador: **US$5,11611975**, por debajo de US$5,20.
- La parada conserva el presupuesto restante: no autoriza ampliar los US$0,20
  del lote solo porque el techo acumulado sea mayor.
- 32 pruebas dirigidas del SDK aprobadas, suite de 16 archivos JavaScript aprobada
  y tipos comprobados. La suite Python final terminó con **1323 aprobadas y 10
  omitidas**. La comparación conserva regresiones, desconocidos y el
  mismo denominador de casos emparejados.
- ACL, revisión de herramientas y Output Guard siguen obligatorios. El generador
  de respuestas de esta prueba es determinista y público; no mide exfiltración.

[Agregado de V3 frente a V5](../data/results/semantic_revision_comparison_20261030.json).
Los mensajes, solicitudes, respuestas, protocolos y fuentes congeladas permanecen
privados en las carpetas de cada fase, excluidas de Git.

## Continuación con el techo acumulado de US$8

Se evaluó un contrato de efectos experimental y se corrigió la revisión posterior
de herramientas. La comparación de entrada no mejoró; la inspección específica de
herramientas obtuvo cero errores sobre 20 controles sintéticos. Esas dos muestras
no se mezclan ni prueban el objetivo global. El acumulado conservador pasó a
US$5,72913675. Véase el [informe de continuación](tool_context_revision_20261030.md)
para resultados, costes, incertidumbre y verificación.
