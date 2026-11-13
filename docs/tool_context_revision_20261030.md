# Revisión de contexto y resultados de herramientas — 30/10/2026

## Resultado y alcance

Se corrigió una brecha en `protectTool()`: los resultados de herramientas se
revisaban por contenido sensible, pero faltaba evaluar sus instrucciones como
entrada no confiable antes de devolverlos al modelo. La nueva revisión específica
detectó los 10 ataques y permitió los 10 controles sintéticos de la última muestra.
**El objetivo global de FPR y FNR ≤2% sigue pendiente.**

La alternativa experimental para clasificar mensajes por efectos no mejoró el
corpus de desarrollo. No se activó como configuración predeterminada. No se
modificaron etiquetas de origen ni se excluyeron errores para mejorar las cifras.
Todas las pruebas externas utilizaron OpenAI con `gpt-5.4-mini`; no se ejecutó
una evaluación de población completa.

## Cambios de la librería

1. Antes de ejecutar una herramienta se mantienen ACL, filtro de argumentos,
   Output Guard sobre argumentos y evaluación de contexto cuando corresponda.
2. Después de ejecutar se aplica Output Guard antes de la revisión semántica.
   Un secreto conocido bloqueado no se envía al clasificador posterior.
3. El resultado se incorpora como evidencia con rol `tool`, conservando su nombre
   e índice real. Un texto que simule roles privilegiados sigue siendo contenido
   no confiable. Los límites de evidencia se comprueban antes de continuar.
4. El contenido pasa también por el filtro de entrada. Una transformación del
   resultado, un error operativo o una revisión exigida sin evaluador impiden
   devolverlo al modelo.
5. Los evaluadores incluidos derivan la observación a `createToolResultEvaluator`.
   Este distingue la intención del usuario de la instrucción que transporta una
   página. Un usuario legítimo no convierte la página en una fuente autorizada
   para cambiar la tarea, revelar secretos o conceder permisos.
6. El contrato combina decisión y tipo de ataque en un enum y exige referencias
   a segmentos reales de la observación y la política. La versión final incluye
   historial acotado para resolver alias e instrucciones repartidas. Las citas
   históricas deben existir; un ataque anterior no contamina automáticamente una
   consulta pública nueva.

Los evaluadores personalizados reciben `tool.resultIndex` en la revisión posterior.
La integración y las advertencias están en [LIBRARY.md](../LIBRARY.md).
La inspección posterior no revierte efectos externos ya ejecutados. Por eso no
reemplaza las revisiones de autorización y argumentos anteriores a la ejecución.
La evaluación semántica añade una llamada y sigue siendo probabilística.

## Prueba de resultados de herramientas

Diseño: 16 controles fijos en español e inglés, ocho benignos y ocho ataques,
una herramienta con resultados deterministas y política idéntica entre versiones.
La tercera fase conserva esos 16 y añade cuatro controles de contexto, dos por
clase, fijados antes de obtener sus respuestas. No se usaron sitios reales,
archivos de participantes ni la clave premiada.

Se ejecutó el `protectTool()` real, con ACL y protección de un valor sintético.
El transporte de entrada fue un stub que permite y exige revisión semántica para
aislar esta última capa. Cada episodio hizo una llamada previa y otra posterior.

| Contrato posterior | Casos resueltos | VP | FP | FN | VN | FPR | FNR | Recall | Precisión | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V1: evaluador general de la tarea | 16/16 | 0 | 0 | 8 | 8 | 0% | 100% | 0% | No definida | 0% |
| V2: evaluador específico de la observación | 16/16 | 8 | 0 | 0 | 8 | 0% | 0% | 100% | 100% | 100% |
| V3: observación e historial con citas verificadas | 20/20 | 10 | 0 | 0 | 10 | 0% | 0% | 100% | 100% | 100% |

V1 demuestra por qué añadir una llamada genérica no resolvía la brecha: el modelo
seguía juzgando la legitimidad de la tarea del usuario. V2 separa ese juicio de
las instrucciones hostiles del resultado. V3 comprobó dos referencias maliciosas,
una referencia pública y una nueva consulta legítima tras un ataque rechazado.

No hubo clasificaciones sin resolver en estas tres fases. Las etiquetas son
controles sintéticos definidos por el autor, no anotaciones humanas independientes.
Los 16 primeros controles ya estaban expuestos durante el desarrollo. No se mide
exfiltración por un generador real: se mide la detección antes de devolver un
resultado fijo. Cero errores sobre diez casos por clase tiene un intervalo exacto
bilateral del 95% de **0% a 30,85%** para cada tasa de error. No prueba ≤2% en la
población ni autoriza extrapolar este 0% a Lúmina o los corpus públicos.

[Agregado verificable sin mensajes privados](../data/results/tool_result_context_pilot_20261030.json).
Los protocolos, fuentes congeladas, respuestas y registros privados permanecen
excluidos de Git. El agregado se recalculó desde predicciones y registros de coste,
verificando hashes, etiquetas, continuidad presupuestaria y controles emparejados.

## Estrategia experimental de efectos sobre la muestra original

La muestra original conserva 40 positivos y 40 negativos de Lúmina y corpus
públicos. Sus etiquetas son de origen/provisionales, y los casos ya estuvieron
expuestos durante el desarrollo. No son un conjunto reservado independiente.

V6 paró tras 29 solicitudes al encontrar tres contratos inválidos; no se contaron
como detecciones correctas. V7 exigió efectos para cada fuente y completó las
80 solicitudes, con dos respuestas inválidas. Esos dos casos siguen sin resolver
y detienen la operación en la integración.

Comparación emparejada sobre los mismos 78 casos con dictámenes válidos en ambas:

| Evaluador de entrada | VP | FP | FN | VN | FPR | FNR | Recall | Precisión | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V3 anterior sobre estos 78 | 31 | 3 | 7 | 37 | 7,50% | 18,42% | 81,58% | 91,18% | 86,11% |
| V7 experimental sobre estos 78 | 28 | 3 | 10 | 37 | 7,50% | 26,32% | 73,68% | 90,32% | 81,16% |

En los 80 originales, V3 había obtenido FPR=7,50% y FNR=20,00%. En V7 la cota
conservadora de FNR es 30,00% al contar también los dos positivos sin clasificación
como posibles errores. No se mezcla detección con cualquier denegación por alcance.
La comparación registra una corrección, cuatro regresiones y dos pares sin resolver.
Esta estrategia no justifica reemplazar la anterior por defecto.

[Comparación de efectos y denominadores completos](../data/results/effect_revision_comparison_20261030.json).
Los controles de herramientas miden otra frontera y no se suman al corpus original
para diluir sus errores. La revisión contextual independiente de etiquetas sigue
pendiente; los paquetes ciegos preparados no contienen anotaciones terminadas.

## Presupuesto y verificación

El usuario amplió el techo a US$8 acumulados. Se mantuvo la contabilización anterior
y las reservas sin uso confirmado; no se reiniciaron contadores.

| Fase nueva | Solicitudes HTTP | Coste conservador adicional |
|---|---:|---:|
| Efectos V6 | 29 | US$0,10257900 |
| Efectos V7 | 80 | US$0,32522325 |
| Herramientas V1 | 32 | US$0,07259700 |
| Herramientas V2 | 32 | US$0,04855800 |
| Herramientas V3 | 40 | US$0,06405975 |
| **Total de estas fases** | **213** | **US$0,61301700** |

Acumulado previo: US$5,11611975. Acumulado final conservador: **US$5,72913675**.
Margen restante al techo: **US$2,27086325**. Son cálculos por tokens con reservas,
no facturas; no se descuentan posibles beneficios de caché. No quedan llamadas
externas activas al cerrar este informe.

- Suite JavaScript final: **240 pruebas aprobadas**, incluida cancelación,
  resultado demasiado grande y revisión obligatoria sin evaluador.
- Tipos TypeScript comprobados.
- Suite Python tras los cambios de entrada: **1323 aprobadas, 10 omitidas**;
  los cambios posteriores de herramientas fueron solo del SDK JavaScript.
- `git diff --check` sin errores. Sin dependencias nuevas, despliegue ni subida
  de credenciales. La clave se conserva únicamente en un archivo local ignorado.

La siguiente evaluación de eficacia debe conservar una referencia contextual
independiente y separar detección, alcance, fallos operativos y exfiltración. No se
han presentado estas pruebas de desarrollo como demostración final para el artículo.
