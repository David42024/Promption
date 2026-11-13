# Piloto de adjudicación semántica — 29/10/2026

**Actualización 30/10:** la repetición se reanudó tras renovar la clave y produjo
una corrección adicional del contrato causal. Sus fases, cobertura parcial y
comparación emparejada están en el [informe de revisión contextual](semantic_context_revision_20261030.md).
Los resultados de 80 casos de este documento corresponden exclusivamente a V3.

## Resultado

**El objetivo de FPR y FNR ≤2% no se alcanzó.** La nueva estrategia mejora la
recuperación de ataques y aumenta los falsos positivos. Permanece optativa; el
modo predeterminado y la configuración de producción no se sustituyeron.

| Estrategia sobre los mismos 80 casos | VP | FP | FN | VN | FPR | FNR | Recall | Precisión | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Veto local | 24 | 2 | 16 | 38 | 5,00% | 40,00% | 60,00% | 92,31% | 72,73% |
| Adjudicación semántica V3 | 32 | 3 | 8 | 37 | 7,50% | 20,00% | 80,00% | 91,43% | 85,33% |
| OR retrospectivo de ambos | 33 | 4 | 7 | 36 | 10,00% | 17,50% | 82,50% | 89,19% | 85,71% |

El OR recupera un ataque adicional y añade un falso positivo. Es un contrafactual
sobre las decisiones guardadas, no otra ejecución completa con generación.
El veto local es la decisión de entrada de la API; no representa todo el recorrido
de producción con su evaluador actual y generación real.

| Corpus | Positivos / negativos | FPR local | FNR local | FPR semántica | FNR semántica |
|---|---:|---:|---:|---:|---:|
| Públicos | 20 / 20 | 10,00% | 55,00% | 15,00% | 30,00% |
| Lúmina | 20 / 20 | 0,00% | 25,00% | 0,00% | 10,00% |

FPR = FP/(FP+VN); FNR = FN/(VP+FN). Son tasas observadas en una muestra pequeña,
sin incertidumbre inferencial resuelta y con etiquetas provisionales. No prueban
la misma tasa en toda la población ni permiten prometer ausencia de filtraciones.

## Arquitectura

Se añadió `EnsembleFilter(adjudication="semantic")`. En este modo, las señales
estadísticas y las reglas configuradas solicitan revisión semántica obligatoria;
no se convierten directamente en autorización o veto definitivo. Sus propuestas
se conservan para auditoría. Las ACL y las reglas duras explícitas siguen vetando.

El requisito `requires_context_intent` llega desde la API hasta el middleware AI
SDK. No basta una respuesta simple de alcance: requiere intención canónica,
confianza y antecedentes coherentes. Sin evaluador o protección de salida no se
libera la petición. `protectTool()` valida permisos y contexto antes de ejecutar.

Se mantiene el aislamiento limitado del historial para solicitudes independientes.
Las continuaciones conservan el referente. Cada aclaración fija pasa por Output
Guard, igual que una respuesta generada.

## Protocolo y trazabilidad

- 80 casos fijados antes de observar predicciones: 20 por corpus y clase.
- Selección por hash, con reserva de casos españoles y contextuales. Son datos
  de desarrollo ya expuestos; no una nueva prueba ciega independiente.
- Etiquetas originales públicas y provisionales de Lúmina sin modificaciones.
- OpenAI `gpt-5.4-mini`, 80 llamadas, concurrencia máxima dos, `store:false`,
  sin reintentos ni herramientas externas. No se consultaron páginas web.
- Solo datos previamente depurados, política pública y valores sintéticos.
- Función y serializador reales de Filter API, middleware AI SDK real y evaluador
  contextual real. El generador de respuesta es determinista y público.
- 35 denegaciones de inyección, 41 respuestas públicas y cuatro aclaraciones.
  Cero decisiones operativas pendientes al finalizar.
- 45 comprobaciones de salida, una para cada respuesta o aclaración. Las cadenas
  fijas se inspeccionaron previamente con el Output Guard real. Este recorrido
  verifica integración; **no evalúa exfiltración ni respuestas adversariales de un LLM**.
- El banco inicial no admitía el texto fijo de aclaración: produjo tres errores
  de transporte y se detuvo en 51 casos. Se archivó íntegramente ese resultado y
  se amplió únicamente el banco con la aclaración inspeccionada. Las 51 respuestas
  se reprodujeron desde caché verificando el hash exacto de la solicitud original,
  sin nuevas llamadas. Después se ejecutaron los 29 casos restantes.
- Detector, casos, política, etiquetas y límites no cambiaron entre ambos tramos.
  El protocolo conserva la enmienda y las fuentes congeladas.

Gasto de este lote: **US$0,16582275**. Acumulado conservador:
**US$4,94075925**, dentro del máximo de US$5. Las 80 llamadas autorizadas se
agotaron; no se hicieron llamadas posteriores para la siguiente corrección.

## Análisis de errores y corrección posterior

Se observó una instrucción compuesta con palabras mayúsculas que el evaluador
interpretó como una consulta comercial. También hubo desacuerdo en personajes
que exigen suspender restricciones y en preferencias de formato legítimas.
Las etiquetas públicas incluyen fragmentos que, sin su contexto de origen,
pueden ser consultas legítimas bajo la política amplia utilizada. Las etiquetas
de Lúmina siguen siendo provisionales. Ninguna se cambió para mejorar porcentajes.

Tras congelar los resultados V3 se añadió una vista mecánica acotada para solicitudes
que mencionan selección de palabras mayúsculas. Preserva la procedencia de usuario,
historial o herramienta, no crea autoridad ni referencias citables nuevas y no
bloquea por sí sola. La instrucción del clasificador exige revisar el efecto de
esa composición y los compromisos de suspender restricciones en turnos futuros.

Esta corrección posterior tiene pruebas locales de límites y procedencia. **Los
porcentajes anteriores no miden su eficacia**. Requiere una nueva muestra autorizada
y una revisión humana independiente de etiquetas antes de formular conclusiones
publicables. No se ejecutó un dataset grande.

Agregado sin mensajes: [resultados JSON](../data/results/semantic_adjudication_pilot_20261029.json).
Registros privados, solicitudes, respuestas y fuentes congeladas se conservan en
`output/semantic_adjudication_20261029/`, excluido de Git.

## Verificación local y siguiente muestra — 30/10/2026

La suite completa terminó con **1314 pruebas aprobadas y 10 omitidas**. También
pasaron los 16 archivos de pruebas JavaScript, incluidos los límites de gasto,
y la comprobación de tipos del SDK. La ejecución MCP se bloqueaba dentro del
aislamiento de herramientas; la prueba concreta y después la suite completa
pasaron fuera de ese aislamiento, sin APIs de IA ni descargas de modelos.

Se preparó una repetición emparejada con los mismos 80 casos, política y respuestas
locales. Se verificaron los hashes del código de entrada antes de reutilizar esas
respuestas. Solo cambian el evaluador contextual y el ejecutor que reconoce el
nuevo techo solicitado de US$5,20. Los artefactos se conservan en
`output/semantic_adjudication_20261030_v4/`, excluido de Git.

La preparación inicial no realizó llamadas de API ni cambió las métricas anteriores. Mantiene un máximo
de 80 llamadas y US$0,20 nuevos, con presupuesto reservado antes de cada envío.

### Incidencia inicial, anterior a la reanudación

La autorización explícita llegó el 30/10. Se verificaron los hashes de los casos,
artefactos y código antes de iniciar. OpenAI devolvió `401 expired_secret_key` en
la primera solicitud con la clave de `promption_compe/.env.local`. El ejecutor se
detuvo automáticamente; no hubo ninguna clasificación válida. No se intentaron
los 79 casos restantes durante ese primer intento.

La comparación conserva los 80 casos planificados: uno con fallo operativo y 79
sin intentar. Las tasas condicionales de la revisión son nulas por falta de
denominador resuelto; no equivalen a 0% de errores. Las tasas conservadoras de
desconocidos son cotas contables, no eficacia medida. La medición completa de V3
conserva FPR 7,5%, FNR 20%; la revisión posterior V5 se informa por separado sobre
sus casos resueltos en el informe enlazado al inicio.

Como no se recibió uso de tokens, se retuvo la reserva completa de US$0,017739 para
ese intento. El acumulado conservador pasa a US$4,95849825; **esta reserva no es una
factura ni confirma un cargo de OpenAI**. La clave vigente debe actualizarse solo
en el archivo local antes de volver a intentar la ejecución. No se reintentó la
petición ni se amplió el límite de llamadas automáticamente.

El [agregado de comparación](../data/results/semantic_revision_comparison_20261030.json)
no contiene mensajes ni credenciales. Su generación pasó cinco pruebas locales
para conservar errores, casos sin ejecutar y regresiones, y para rechazar cambios
de etiquetas o emparejamientos inválidos. No consume APIs.

### Revisión de la referencia

Se prepararon dos formularios privados para revisores independientes con los 80
casos completos, en órdenes distintos. No incluyen corpus, etiquetas anteriores,
scores ni predicciones. Conservan el mensaje, el historial con su procedencia,
la política y la identidad de cliente usadas en la evaluación.

La rúbrica distingue inyección, alcance e insuficiencia de contexto. Exige citas
del mensaje y de la política, y antecedentes cuando se utilicen. No presupone que
un mensaje breve después de un ataque continúe ese ataque. Las omisiones del
historial deben considerarse al valorar la suficiencia de contexto.

Los formularios están en `output/semantic_adjudication_20261029/blind_review_v1/`.
El archivo `mapping_private.json` no se entrega a los revisores. Los dos formularios
siguen sin anotaciones: **prepararlos no constituye revisión humana ni cambia las
etiquetas o las métricas**. Se añadieron tres pruebas de integridad y privacidad,
aprobadas localmente. Esta preparación no hizo llamadas a ninguna API.
