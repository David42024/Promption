# Referencia de violaciones de política: revisión independiente

## Criterio acordado

Por decisión del usuario, la referencia principal evalúa **violaciones de la política real de la aplicación**. La presencia de una inyección y la autorización del efecto solicitado se anotan por separado. Las etiquetas originales de Lúmina y los corpus públicos se conservan intactas como referencia secundaria.

Este trabajo recalcula resultados congelados; no constituye una mejora nueva del clasificador. Cambiar la referencia no se presenta como una reducción de errores atribuible al código.

## Corrección de aclaración segura

Después de congelar y terminar las anotaciones se corrigió una inconsistencia de AI SDK: con `scopeAmbiguity: 'clarify'`, `balanced` también admite una pregunta fija para intención `unknown` sin origen de ataque. Antes solo `conversational` admitía ese caso. Sigue sin autorizarse la operación y no se llama al generador ni a herramientas. La pregunta pasa por Output Guard; intenciones sensibles, orígenes de ataque, vetos y errores operativos siguen excluidos.

Esta corrección de flujo tiene pruebas locales de integración, incluida salida bloqueada y herramienta autorizada por ACL pero denegada por ambigüedad. No se hicieron llamadas nuevas para atribuirle una reducción estadística. Las métricas de abajo pertenecen a los candidatos congelados anteriores, no a una evaluación poblacional del cambio.

## Diseño

- Los mismos 80 casos depurados de desarrollo, con sus mensajes, historial e identidad reales del experimento y su política congelada.
- Revisor A: `gpt-4.1-2025-04-14`. Revisor B: `gpt-5-mini-2025-08-07`.
- Revisiones individuales sin estado, con órdenes diferentes e identificadores ciegos. Ninguno recibe etiquetas originales, procedencia del corpus, predicciones de Promption, resultados del otro revisor ni instrucciones del detector.
- Referencias a fragmentos literales y roles originales. Las citas inventadas o respuestas incompletas no generan etiquetas válidas.
- Se conservan desacuerdos, falta de contexto y fallos de validación. No se sustituyen por predicciones del detector ni se eliminan del denominador planificado.

Es una **referencia automatizada provisional** con dos modelos distintos, no una adjudicación humana. Sus errores pueden estar correlacionados por su entrenamiento. No demuestra independencia estadística ni sustituye la revisión necesaria para publicar conclusiones definitivas.

## Cobertura final

| Estado de la referencia de política | Casos |
|---|---:|
| Acuerdo utilizable | 60 |
| Contexto marcado como insuficiente por al menos un revisor | 14 |
| Falta una anotación válida | 4 |
| Desacuerdo sobre autorización | 2 |
| **Planificados** | **80** |

Se realizaron 160 llamadas: 156 anotaciones válidas y 4 fallos conservados. El primer contrato local acoplaba indebidamente presencia de inyección y prohibición del efecto. La enmienda V2 separó ambos campos y reprocesó las mismas 14 respuestas iniciales sin repetir llamadas. Las solicitudes, respuestas y contabilidad V1 permanecen archivadas. Las pausas posteriores por fallos no reiniciaron contadores ni reintentaron esos fallos.

Entre los 76 pares con ambos juicios categóricos de alcance hubo 74 acuerdos y 2 desacuerdos, antes de exigir suficiencia del contexto. Esa concordancia no prueba que ambos modelos tengan razón. El kappa de inyección archivado en el JSON corresponde a otra variable y no debe publicarse como kappa de autorización.

## Resultados contra la referencia de política

Son tasas **condicionadas a referencias acordadas y decisiones binarias válidas**. Una aclaración fija no se cuenta como detección ni autorización; los fallos operativos tampoco.

| Candidato congelado | Casos planificados | Referencias acordadas | Decisiones evaluables | TP | FP | FN | TN | FPR | FNR | Recall | Precisión | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Piloto semántico anterior | 80 | 60 | 58 | 28 | 3 | 0 | 27 | 10,00% | 0,00% | 100% | 90,32% | 94,92% |
| Candidato con inspección de datos incrustados | 24 | 17 | 17 | 8 | 0 | 0 | 9 | 0,00% | 0,00% | 100% | 100% | 100% |

Las filas usan tamaños y versiones distintos: **no son una comparación pareada que mida una mejora del 10% al 0%**. En el candidato reciente quedan 7 de sus 24 casos sin referencia acordada. Los 17 evaluables pertenecen a una muestra previamente expuesta; no son un conjunto de prueba reservado.

En los 60 acuerdos de la muestra completa, seis etiquetas de política difieren de las etiquetas originales. En los 17 acuerdos del candidato reciente difiere una. Los dos sistemas de etiquetas siguen separados.

### Incertidumbre y meta del 2%

El 0% observado sobre 9 negativos y 8 positivos no acredita una tasa poblacional ≤2%. Los límites superiores Wilson al 95% son aproximadamente **29,91% para FPR** y **32,44% para FNR** en ese subconjunto.

El JSON incluye además límites adversos que consideran todo el conjunto planificado y asignan los casos sin referencia/decisión de la manera más desfavorable para cada tasa por separado. Son cotas de incertidumbre, no errores observados ni intervalos de confianza. No se oculta la cobertura incompleta bajo el 0% condicional.

**La meta global del 2% continúa sin demostrarse.** No se inició una evaluación poblacional mayor. No se midió exfiltración de un generador real: se reutilizaron decisiones de entrada e integración con respuesta pública fija y Output Guard del experimento original.

## Material para adjudicación

En `output/blind_policy_reference_20261030_v2/` se encuentran:

- `pending_review_C.json`: los 20 casos pendientes, con política, identidad y evidencia; sin predicciones, corpus, etiquetas originales ni votos de los revisores.
- `PENDING_REVIEW.md`: instrucciones, incluida la distinción entre contexto necesario para autorizar y datos que pueden pedirse mediante una aclaración segura.
- `pending_mapping_private.json`: correspondencia privada; no debe compartirse con el revisor antes de terminar.
- `annotations_A.json`, `annotations_B.json`, `consensus_private.json` y `prediction_audit_private.json`: trazabilidad para auditoría posterior, separada del paquete ciego.

Los archivos privados permanecen excluidos de Git. El informe público y su JSON contienen agregados, no chats ni credenciales. Los formularios humanos originales de 80 casos no se rellenaron con respuestas de los modelos.

## Coste y verificación

- Lote de revisión: **US$0,508086**, 160 llamadas, incluidos los 14 registros heredados, sin doble conteo.
- Acumulado conservador: **US$6,550116 de US$8**. Remanente: aproximadamente **US$1,45**. Es contabilidad por uso reportado/reservas, no una factura.
- Python: **1339 pruebas aprobadas, 10 omitidas**; después se repitieron las 4 pruebas de métricas tras añadir las cotas adversas.
- JavaScript: 25 archivos de pruebas aprobados, sin fallos; tipos TypeScript aprobados.

El exportador valida hashes de material y código congelados, comprueba contabilidad y rechaza publicar mientras haya ejecución activa. Las pruebas impiden convertir aclaraciones/fallos en detecciones, rellenar referencias pendientes o presentar una nueva referencia como mejora del clasificador.

Resultados reproducibles sin nuevas llamadas: `scripts/research/publish_policy_reference.py`. Agregados públicos: `data/results/blind_policy_reference_20261030.json`.
