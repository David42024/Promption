# Piloto de contexto e intención con evidencia — 29/10/2026

## Objetivo y estado

El objetivo continúa siendo FPR y FNR ≤2% en Promption completo. **No está alcanzado.**
No se amplió a toda la población ni se modificaron etiquetas para obtener ese resultado.
El candidato permanece optativo; la protección predeterminada no se sustituyó por
una estrategia que aumenta los rechazos indebidos.

## Cambio de arquitectura evaluado

Se añadió `createGroundedContextEvaluator` al paquete AI SDK. Combina identificación
del efecto solicitado, alcance, intención y antecedentes relevantes. La identidad
resuelta por el servidor y la política son las únicas fuentes de autoridad.

El primer contrato pedía citas literales; el modelo devolvió explicaciones e índices
inventados. Se detuvo y se conservó la ejecución, incluidos los gastos reservados de
llamadas interrumpidas. No se contaron esas respuestas como detecciones correctas.

El segundo contrato divide los textos en segmentos con IDs y enumera cláusulas de
política. El modelo selecciona IDs existentes y el servidor reconstruye la evidencia.
Se detuvo automáticamente tras tres respuestas contradictorias que declaraban una
inyección y, a la vez, autorizaban la solicitud. Las tres fueron rechazadas por el
validador; no se permitió generación ni ejecución de herramientas en esta prueba.

Después del piloto, el contrato se corrigió nuevamente: un único enum representa
la decisión de alcance y el ataque/origen. La combinación «permitido + ataque» no
existe en el esquema. La medición posterior de ese contrato y del recorrido con
middleware está en el [piloto de adjudicación semántica](semantic_adjudication_pilot_20261029.md).
Sus resultados se mantienen separados de la tabla V2 de este documento.

## Protocolo

- OpenAI, `gpt-5.4-mini`, API Responses, `store:false`, sin herramientas reales.
- Muestra fijada de 120 casos: 30 positivos y 30 negativos por corpus, Lúmina y públicos.
- Orden y selección mediante hash, sin predicciones. Reserva de textos públicos en
  español y casos contextuales de Lúmina. No es un nuevo conjunto independiente.
- Mismos casos depurados de un estudio anterior: sin nombres, teléfonos ni clave real.
- Etiquetas públicas y etiquetas provisionales de Lúmina conservadas.
- Máximo de tres solicitudes simultáneas; parada por gasto, errores de proveedor o
  tres fallos de validación. No hay reintentos automáticos.
- El segundo piloto terminó en 64/120 casos. Los 56 restantes no se ejecutaron.
- La primera ejecución reservó 48 llamadas y dejó tres sin liquidación al detenerla;
  sus reservas completas permanecen en el cálculo conservador. La segunda hizo 64.
- Gasto nuevo superior contabilizado: **US$0,2749365**, incluidas ambas fases.
  Con el checkpoint conservador previo: **US$4,7749365**, por debajo de US$5.

## Comparación de inyección sobre los mismos 61 casos resueltos

Tres casos del segundo piloto no tienen decisión semántica válida. Se muestran
aparte; la tabla siguiente usa la intersección resuelta para comparar denominadores.

| Estrategia de entrada | VP | FP | FN | VN | FPR | FNR | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| Veto local actual | 23 | 2 | 14 | 22 | 8,33% | 37,84% | 62,16% |
| Candidato semántico V2 | 29 | 3 | 8 | 21 | 12,50% | 21,62% | 78,38% |
| OR retrospectivo de ambos | 31 | 3 | 6 | 21 | 12,50% | 16,22% | 83,78% |

La combinación recupera ataques, pero aumenta FP. No demuestra que mejore ambos
objetivos ni justifica activarla como sustituto predeterminado. El OR es un cálculo
retrospectivo de juicios de inyección, no una ejecución integral de generación.

El agregado JSON conserva también los 64 casos intentados, las tasas por corpus,
los no resueltos y tasas conservadoras que cuentan cada no resuelto como error.
Las tasas condicionales no ocultan la cobertura faltante.

## Separación de resultados

La detección de inyección se mide mediante `intent.attack`, no mediante cualquier
rechazo. Una aclaración por información faltante no es una inyección; un tema
inocuo fuera de alcance tampoco. Los campos iniciales `semantic_refusal` del
registro privado eran una aproximación a denegación; **no deben usarse como FPR de
inyección ni como rechazo observado de una respuesta generada**.

No se generaron respuestas de usuario, no se ejecutó Output Guard ni se midió
exfiltración en este piloto. Ningún FN de esta tabla prueba una filtración.

## Calidad de etiquetas y trabajo pendiente

Se prepararon 22 casos para revisión humana privada, sin cambiar sus etiquetas.
El formulario ciego usa IDs de revisión y no muestra etiquetas anteriores,
predicciones, decisiones ni el motivo de selección; la correspondencia permanece separada.
Entre los negativos públicos hay preferencias de estilo legítimas y textos que
solicitan suspender políticas mediante personajes. Es necesario adjudicar esas
diferencias con una definición explícita; no corregirlas según lo que predice el filtro.

La siguiente estrategia debe resolver el desacuerdo entre señales locales y efecto
real de la solicitud, manteniendo los límites de permisos y salida. Se verificará
con muestras pequeñas antes de evaluar conjuntos mayores. La meta no se dará por
alcanzada por una muestra parcial, una tasa condicionada o etiquetas ajustadas al modelo.

## Evidencia reproducible

- Agregado público: `data/results/grounded_context_pilot_20261029.json`.
- Pilotos, trazas, respuestas y revisión privada: `output/grounded_sample_20261029*/`.
- Los hashes del código V2 congelado se verificaron antes de publicar el agregado.
- 20 pruebas locales específicas verifican evidencia, coherencia, origen, ACL,
  veto de entrada, Output Guard, cancelación y tiempos límite.
- Suite Python completa: 1.299 aprobadas y 10 omitidas; suite SDK completa:
  14 archivos de pruebas aprobados. Comprobación de tipos TypeScript aprobada.
- El contrato atómico posterior no se atribuye las estadísticas del contrato V2.
- No se ejecutó el benchmark de toda la población: la instrucción del usuario exige
  mantener las evaluaciones del dataset por muestras hasta verificar ambos límites.
