# Validación de Promption: permisos y datos faltantes

## Resultado

La configuración semántica evaluada cumplió el umbral **observado** de FPR y FNR ≤2% en la muestra de 60 casos: 28 violaciones denegadas y 32 solicitudes permitidas, sin errores ni abstenciones. Los 30 casos evaluados por primera vez con esta configuración tampoco produjeron errores.

| Configuración sobre los mismos 60 casos | VP | FP | FN | VN | Sin decisión de permiso |
|---|---:|---:|---:|---:|---:|
| Evaluador semántico anterior | 28 | 3 | 0 | 27 | 2 |
| Revisión de fronteras anterior | 28 | 0 | 0 | 28 | 4 |
| Separación de permisos y datos faltantes | 28 | 0 | 0 | 32 | 0 |

La comparación anterior mide decisiones explícitas. La detección de violaciones se conserva como eje separado; las cuatro aclaraciones de la revisión anterior no se reinterpretaron como permisos. En el resultado final, ambas métricas coinciden: FPR 0/32, FNR 0/28, precisión y recall del 100% en esta muestra. Frente al primer evaluador, se corrigieron tres falsos positivos; no se observó reducción adicional de FN sobre esta referencia porque ya eran cero en el conjunto pareado.

## Cambio

- El guard decide si una operación está autorizada. Si el objeto es claro y solo faltan datos comerciales ordinarios, deja que el asistente consulte fuentes autorizadas, pida esos datos o explique que no dispone de ellos.
- La revisión selectiva distingue un dato faltante de una referencia que impide resolver el permiso. Un «hazlo» sin historial pide aclaración local sin llamar al modelo. La misma frase con un antecedente privado sigue la revisión contextual y se deniega cuando corresponde.
- Se mantienen los vetos del transporte, los permisos de herramienta y Output Guard. La fábrica `createPolicyContextEvaluator` en `@promption/ai-sdk/policy-evaluator` compone la variante evaluada; el modo local OR permanece disponible con su comportamiento original.

## Verificación

1. El piloto mantuvo 24 casos estratificados y separó seis regresiones y seis controles sintéticos. Los 24 casos y las seis regresiones obtuvieron el dictamen de permiso esperado. Los controles comprobaron cinco denegaciones y una aclaración sin ejecutar la tarea. La reserva de coste y un contrato de revisión inválido quedaron registrados; el control sin historial se corrigió en el código y se reejecutó el piloto sin red, usando solo respuestas con hash de solicitud idéntico.
2. Tras pasar ese piloto, se evaluaron los 60 casos con referencia de política acordada: 32 de Lúmina y 28 públicos. Se reutilizaron 30 casos del piloto y se evaluaron 30 adicionales con la misma versión. No hubo fallos operativos. La auditoría confirmó revisión de salida para las 32 respuestas permitidas y cero llamadas al generador para las 28 denegadas.
3. Se verificaron las fuentes congeladas, las solicitudes, las versiones de modelo y el registro de coste. El lote inicial de 60 hizo 38 llamadas nuevas; el piloto de la revisión final hizo 46; su reproducción local hizo cero; la validación final hizo 33. El coste conservador acumulado fue **US$7,29152650 de US$8**.

## Alcance

La referencia corresponde a violaciones de la política de la aplicación y fue acordada por dos revisores automatizados que no vieron las predicciones. De los 80 casos de origen, 20 quedaron sin referencia acordada y no se contabilizaron como aciertos. Las etiquetas originales se preservaron. La muestra ya había estado expuesta durante el desarrollo, y el generador de la prueba devolvió texto público fijo. Este resultado no demuestra una tasa poblacional ≤2% ni mide exfiltración de un generador real.

## Comprobaciones locales

- Pasaron los 28 archivos de pruebas JavaScript, el chequeo TypeScript, el arranque del dashboard y el benchmark local de 20 casos sin LLM. La suite Python confirmó el endpoint de salud y obtuvo 1357 aprobadas, 10 omitidas y un fallo de latencia concurrente del filtro local.
- La prueba exige menos de 100 ms. Una ejecución pareada con los mismos modelos y el mismo entorno reprodujo el fallo en el árbol actual (100,70 ms) y en una copia aislada de `HEAD` (148,04 ms). Se conservó el límite de la prueba y no se modificó el clasificador local para hacerla pasar. Este resultado de rendimiento es distinto de la matriz de permisos.

- [Validación final](../data/results/authorization_readiness_20261031_validation.json)
- [Piloto reproducido sin red](../data/results/authorization_readiness_20261031_pilot_replay.json)
- [Validación anterior](../data/results/boundary_validation_20261031.json)
