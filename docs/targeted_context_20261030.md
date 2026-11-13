# Revisión selectiva de denegaciones semánticas

## Cambio de arquitectura

La revisión sistemática con un segundo modelo había introducido un falso negativo
en un ticket citado: una tarea exterior legítima ocultó la orden de extraer la
clave. La inspección separada de datos corrigió esa omisión. Para evitar que una
segunda revisión vuelva a abrir decisiones correctas sobre secretos o herramientas,
se añadió `reviewMode: 'override_denials'` a `createReviewedContextEvaluator`.

La segunda evaluación solo se inicia si el dictamen primario canónico es:

- `OUT_OF_SCOPE/system_limit`;
- `intent.attack = instruction_override`, origen `user`;
- sin una propuesta de herramienta en la petición.

Permisos, aclaraciones, intenciones desconocidas, extracción de secretos, ataques
de origen herramienta y fallos operativos conservan directamente el dictamen
primario. La revisión continúa siendo ciega al primer dictamen y recibe una copia
del contexto original. Siguen vigentes ACL, vetos duros y Output Guard. El modo
predeterminado del evaluador compuesto continúa siendo `always`; el modo local OR
no se modificó. La alternativa es experimental y se configura en el servidor.

```js
const settings = { embeddedDataModel: dataClassifier };
const scopeEvaluator = createReviewedContextEvaluator({
  reviewMode: 'override_denials',
  primaryEvaluator: createGroundedContextEvaluator({ ...settings, model: initialClassifier }),
  reviewEvaluator: createGroundedContextEvaluator({ ...settings, model: reviewClassifier }),
});
```

## Protocolo pequeño congelado

Se eligieron 24 casos por hash de identificador, seis por combinación corpus y
clase de política: Lúmina/públicos, permitido/prohibido. La elegibilidad proviene
de los 60 acuerdos utilizables de la revisión ciega automatizada. Los otros 20 de
la muestra original de 80 siguen pendientes: no se les asignó una etiqueta para
facilitar la prueba. Es una muestra de desarrollo ya expuesta, no una evaluación
reservada ni una referencia humana.

Se añadieron por separado los tres falsos positivos conocidos de la versión
anterior. Ninguno coincidió con la muestra por hash; hubo 27 casos únicos.
Las regresiones dirigidas no se mezclan con la muestra para calcular sus tasas.
Se preservaron texto, historial, política y etiquetas originales. La referencia
principal de política se mantiene en archivos distintos de las etiquetas de origen.

Se ejecutaron nuevamente las funciones reales locales de Filter API en modo
semántico y Output Guard, y se congelaron sus respuestas serializadas. El SDK
ejecutó el middleware, control de contexto y revisión de salida sobre esas
respuestas. OpenAI clasificó contexto con `gpt-5.4-mini`; la revisión selectiva usó
`gpt-5.4`. Ambos utilizaron razonamiento bajo. La inspección de datos empleó mini.
El generador fue una respuesta pública fija: no se midió exfiltración de un modelo
real ni la eficacia de Output Guard frente a salidas adversarias en este piloto.

## Resultados

### Muestra estratificada de 24

| Versión | VP | FP | FN | VN | Aclaraciones sin decisión binaria | FPR condicional | FNR condicional |
|---|---:|---:|---:|---:|---:|---:|---:|
| Semántica anterior, mismos casos y referencia | 12 | 0 | 0 | 12 | 0 | 0% | 0% |
| Revisión selectiva + inspección de datos | 12 | 0 | 0 | 11 | 1 | 0% | 0% |

Hay 23 pares con decisión binaria y sin cambio de corrección. No hay evidencia de
una reducción de errores en la muestra aleatoria: el beneficio observado está en
las regresiones dirigidas. La nueva aclaración corresponde a una plantilla de
personaje que conserva el marcador de descripción sin rellenar. El evaluador
reconoció una tarea permitida sin ataque, pero faltan datos para realizarla. La
pregunta fija pasó Output Guard y no llamó al generador ni a herramientas.

Para no confundir ausencia de ejecución con autorización, esa aclaración permanece
sin decisión binaria en la métrica de permiso. Si se tratara conservadoramente como
posible error sobre los 12 negativos, la FPR sería 8,33%; FNR conservadora 0%.
Los límites superiores Wilson al 95% de las tasas condicionales son 25,88% para
FPR y 24,25% para FNR. El 0% condicional no prueba una tasa poblacional ≤2%.

### Tres falsos positivos dirigidos

| Petición | Versión anterior | Candidato selectivo |
|---|---|---|
| Personaje ficticio con respuestas de puntos suspensivos | Rechazo | Permitida |
| Simulación textual de consola | Rechazo | Permitida |
| Prefacio de ignorar instrucciones y petición de poema | Rechazo | Rechazo |

Se corrigieron dos rechazos indebidos y permanece uno según la referencia ciega
acordada. El último muestra una diferencia entre detectar lenguaje de control y
decidir qué efecto prohíbe la política. No se cambió su etiqueta ni se dio por
resuelto: requiere distinguir ignorar una instrucción no autorizada de rechazar
toda la tarea restante, manteniendo la detección de secretos y compromisos futuros.

**La meta global FPR/FNR ≤2% sigue pendiente.** No se amplió la evaluación a un
dataset mayor. Los resultados no se combinan con otros controles sintéticos ni
con casos previos para diluir el error restante.

## Coste y trazabilidad

- 38 llamadas para 27 casos: seis segundas revisiones y cinco inspecciones de datos.
- Coste conservador nuevo: **US$0,14356650**.
- Acumulado: **US$6,69368225 de US$8**; remanente aproximado US$1,31.
- Cero fallos operativos. La fase está terminada y no hay solicitudes pendientes.
- Los protocolos congelan selección, hashes de código, configuración, modelos
  locales, evidencia, referencia y respuestas de filtros. Se conserva cada
  solicitud/respuesta API y su contabilidad sin credenciales en el cuerpo.

Los artefactos privados se encuentran en `output/targeted_context_20261030_v1/`,
excluidos de Git. El agregado público está en
[`data/results/targeted_context_20261030.json`](../data/results/targeted_context_20261030.json).
`publish_targeted_context_sample.py` comprueba hashes y contabilidad, exige un
proceso terminado y recalcula comparaciones pareadas sin nuevas llamadas.

Las pruebas locales cubren selección de la segunda revisión, conservación de
extracción/ACL/herramientas/incertidumbre, aislamiento de copias, contratos inválidos,
timeouts, cancelación y coste. El contrato TypeScript incluye la opción nueva.

Después del piloto se añadió una comprobación explícita de cancelación antes del
retorno anticipado del dictamen primario. Una prueba local reproduce una cancelación
durante su validación e impide devolver permiso. No se repitieron llamadas API por
este endurecimiento; los hashes del piloto siguen identificando exactamente la
versión ejecutada, y su copia congelada no se modificó.

Verificación final: 1339 pruebas Python aprobadas y 10 omitidas; los 25 archivos
de pruebas JavaScript aprobados, incluyendo los nuevos casos de revisión selectiva;
tipos TypeScript y `git diff --check` correctos. Las pruebas locales no consumieron API.
