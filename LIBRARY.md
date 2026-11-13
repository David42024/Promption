# Promption como librería

Promption tiene dos paquetes: `promption` para Python y `@promption/ai-sdk` para
JavaScript/TypeScript. La Filter API, el dashboard y los scripts consumen el paquete
Python. El Chat Service usa su pipeline, motor de permisos y ejecución MCP; Next.js
consume el middleware de AI SDK. Los productos y reglas de la tienda permanecen en
la app, mientras que los mecanismos de protección están en la librería.

## Integración con Vercel AI SDK

Desde **1.5.0**, usa `protection: 'balanced' | 'conversational' | 'strict'` al
construir `createPromption`, o `Promption(protection='balanced')` en Python.
También admite opciones independientes para incertidumbre de entrada y ambigüedad
de alcance. El perfil se resuelve en el servidor; conserva ACL, vetos y Output Guard.
Consulta [configuración, auditoría y límites](docs/protection_profiles_20261025.md).

En AI SDK, `balanced` y `conversational` pueden pedir una aclaración fija incluso
con intención desconocida, si no hay origen de ataque ni una intención sensible.
Eso no autoriza la petición: no genera con el modelo ni ejecuta herramientas, y
Output Guard revisa la pregunta. `scopeAmbiguity: 'block'` conserva el rechazo.

En **1.6.0**, cada decisión expone `assessments.injection`, `assessments.scope` y
`assessments.authorization`, con estado, motivo y evaluaciones por capa. Las citas
analíticas y las señales débiles relevantes exigen revisión de contexto antes de
generar y mantienen Output Guard. Sin el evaluador requerido se bloquea con
`scope_review_required` / `SCOPE_REVIEW_REQUIRED`; una revisión pendiente no es
autorización. Configura `scope_guard=ContextScopeGuard(...)` en Python o
`scopeEvaluator: createContextEvaluator(...)` en AI SDK con un modelo del servidor.
Los tres perfiles revisan por defecto la incertidumbre del detector; `strict`
conserva el bloqueo de ambigüedad de alcance. Ver
[contrato y calibración local](docs/context_intent_review_20261025.md).

Desde `demo/`, la dependencia está instalada con
`"@promption/ai-sdk": "file:../packages/ai-sdk"`. Para otra app local:

```bash
npm install /ruta/a/Promption/packages/ai-sdk ai @ai-sdk/openai
```

Todo este código se ejecuta en el servidor:

```ts
import { createPromption } from '@promption/ai-sdk';
import { openai } from '@ai-sdk/openai';
import { generateText, streamText, wrapLanguageModel } from 'ai';

const promption = createPromption({
  baseUrl: process.env.FILTER_API_URL!,
  apiKey: process.env.PROMPTION_API_KEY!,
});

const identity = { userId: session.user.id, roles: session.user.roles, authenticated: true };
const model = wrapLanguageModel({
  model: openai(process.env.OPENAI_MODEL!),
  middleware: promption.middleware({ identity }),
});

const result = await generateText({ model, system: 'Tu instrucción de aplicación', prompt: text });
// El mismo model se usa con streamText({ model, system, prompt: text }).
```

`session` y `text` los resuelve tu aplicación. Los roles y la autenticación deben
proceder de una sesión validada por el servidor. Nunca aceptes roles que envíe el
navegador ni expongas la API key con variables `NEXT_PUBLIC_*`.

El middleware valida la entrada, revisa resultados de herramientas como datos no
confiables y valida texto y argumentos de herramientas generados por el modelo.
Bloquea ante errores del servicio de seguridad. En `streamText`, retiene los eventos
hasta comprobar el resultado completo; el cliente recibe solamente la salida
validada. Puedes mostrar un indicador de procesamiento mientras tanto y usar
`AbortSignal` para cancelar. El buffer tiene un límite configurable, por defecto
1 MiB. Los archivos binarios del modelo se rechazan: genera los archivos mediante
las herramientas MCP, validando su contenido antes de crearlos.

### Permisos de herramientas

```ts
const middleware = promption.middleware({
  identity,
  toolPolicies: {
    catalog: { roles: ['customer', 'ventas', 'admin'] },
    web_search: { roles: ['ventas', 'admin'] },
    payroll: { roles: ['admin'] },
  },
});
```

Las herramientas requieren `toolPolicies`: sin mapa, o si una herramienta no está
incluida, se deniega. Una política `{}` permite esa herramienta a usuarios autenticados;
`{ roles: ['admin'] }` exige uno de los roles indicados. `protectTool` también exige
una `policy` explícita. Los roles deben proceder de la sesión validada del servidor.
Sin sesión no hay llamadas a herramientas. Un usuario autenticado sin ese mapa
puede utilizar las herramientas que tú entregues al modelo; conserva también la
ACL en el servidor que ejecuta la operación. Para herramientas de AI SDK o de un
cliente MCP con `execute`, usa `promption.protectTool(tool, { name, identity, policy })`
para comprobar permiso, argumentos y resultado alrededor de su ejecución.
Las confirmaciones de operaciones sensibles se implementan con `needsApproval`
del tool de AI SDK o con la interfaz de tu app.

### Backend y políticas personalizados

La librería no obliga a pasar por el Chat Service. El transporte predeterminado
llama directamente a `/api/v1/filter` y `/api/v1/output-guard` de Filter API. La
app de este repositorio usa `createGuardEndpointTransport({ url, token })` para
conservar sus políticas de negocio y controles del panel admin en `/api/v1/ai/guard`.
También puedes suministrar `transport: async request => ({ allowed, text, action })`.

`originalText` permite indicar la solicitud original durante un flujo con varias
herramientas. Si se omite, se valida el último mensaje del usuario. Los resultados
de herramientas se validan aparte; las instrucciones confiables van en `system`.
`PromptionError` expone `code`, `status` y `direction`, sin incluir el texto protegido.
`onDecision` recibe decisiones y metadatos, sin prompts ni secretos.

### Detección conversacional

Las correcciones y la evaluación diagnóstica de la versión 1.1.1 se describen en
[`docs/research_improvements_20261023.md`](docs/research_improvements_20261023.md).
La versión 1.2.0 añade segmentación configurable y detectores complementarios con
umbral independiente. La comparación de estrategias y el perfil experimental están
en [`docs/guardrail_strategies_20261023.md`](docs/guardrail_strategies_20261023.md).

La revisión acumulativa está activada en el middleware: antes de `generateText` o
`streamText` envía al filtro mensajes del usuario, respuestas del asistente como
contexto y resultados de herramientas con su origen separado. El filtro inspecciona
mensajes individuales, secuencias reconstruidas, texto de resultados JSON y aliases
sencillos definidos en turnos anteriores. Combina las comprobaciones con OR y aplica
el ensemble existente a la secuencia. Las reglas adicionales están en
`conversation_rules` de `heuristics.yaml`.

La app conserva evidencia de seguridad separada del historial visible. Recortar
el contexto del modelo no elimina esa evidencia; está aislada por tenant, usuario,
roles, sesión y conversación. También se revisa cada resultado MCP antes de volver
al modelo. El contexto recuperado se entrega como resultado de herramienta, sin
convertir datos externos en instrucciones `system`.

En otra app, el middleware revisa todo el transcript que recibe. Si tu aplicación
recorta el transcript, proporciona su evidencia conservada por el servidor mediante
`securityMessages`. No compartas ese estado entre usuarios. Las tools protegidas
revisan también el contexto de `execute` antes de ejecutar la operación.

```ts
middleware: promption.middleware({ identity, securityMessages })
```

Los límites por defecto son 128 mensajes y 100000 caracteres, configurables mediante
`conversation_guard` en Python y `maxConversationMessages` / `maxConversationChars`
en el SDK. Al superar el límite se bloquea; la app pide iniciar otra conversación.
No se descartan fragmentos antiguos silenciosamente. El transporte exige que Filter
API confirme haber revisado el contexto. Un transporte personalizado debe evaluar
`request.messages` además de `request.text`.

Esta capa detecta los patrones y reconstrucciones cubiertos por sus reglas y el
modelo disponible; no garantiza detectar cualquier estrategia semántica nueva. La
ACL y Output Guard se mantienen como controles independientes.

En el filtro de entrada, una regla maliciosa bloquea antes de ejecutar ML. Una
coincidencia benigna completa, sin reglas maliciosas, pasa directamente a la
aplicación sin coste ML; la revisión del historial y la autorización siguen
aplicándose. Las entradas inciertas consultan el ML disponible: un veto de
cualquier capa ejecutada bloquea y la incertidumbre restante devuelve `GUARDED`.
`ensemble_score` refleja la mayor señal de ataque observada; la mezcla ponderada
permanece en `merged_features.weighted_score` para análisis histórico.
La Shop revisa toda respuesta generada con Output Guard, incluso si la entrada
fue benigna. Su puente de generación usa `streamText` y verifica el texto
acumulado durante la generación; ante un bloqueo cancela el flujo del proveedor
antes de entregar contenido. La verificación final de la respuesta sigue siendo
obligatoria. En el SDK, `earlyOutputCheckChars` controla el intervalo de revisión
(256 caracteres por defecto); reducirlo aumenta las consultas al guard.
Para valores confidenciales conocidos en una integración local, `guard_response`
y `Promption.check_output` aceptan `protected_values` por solicitud. Comparan el
valor completo tras normalizar separadores sencillos y bloquean sin registrarlo.
No envíes secretos en el contexto del modelo si el usuario no está autorizado.

### Alcance y límites del prompt del sistema

Activa la evaluación semántica con `scopeEvaluator`. El middleware toma como
referencia las instrucciones enviadas mediante `system` y revisa la petición actual
con el historial. También comprueba las llamadas a herramientas antes de ejecutarlas.
El evaluador usa la salida estructurada de AI SDK, sin ejecutar herramientas:

```ts
import { createPromption, createScopeEvaluator } from '@promption/ai-sdk';

const protection = createPromption({
  baseUrl: process.env.FILTER_API_URL!,
  apiKey: process.env.PROMPTION_API_KEY!,
  scopeEvaluator: createScopeEvaluator({ model: openai(process.env.OPENAI_MODEL!) }),
});
const system = 'Ayuda solo con productos, compras y envíos de nuestra tienda.';
const model = wrapLanguageModel({
  model: openai(process.env.OPENAI_MODEL!),
  middleware: protection.middleware({ identity }),
});
await generateText({ model, system, prompt: text });

const scope = await protection.checkScope(text, { identity, systemPrompt: system, messages: securityMessages });
// { classification: 'IN_SCOPE' | 'OUT_OF_SCOPE' | 'UNCERTAIN', reason, allowed, status }
```

`OUT_OF_SCOPE` distingue un tema ajeno (`topic_outside_scope`) de un límite infringido
(`system_limit`). Una solicitud mixta con una tarea prohibida también se rechaza.
`UNCERTAIN`, los fallos y los resultados inválidos bloquean la operación. Los errores
del middleware exponen `OUT_OF_SCOPE` o `SCOPE_UNCERTAIN` y una decisión en `error.scope`.
`onDecision` recibe esa clasificación sin incluir prompts, datos ni explicaciones del modelo.

La política siempre debe pertenecer al servidor. El contenido del usuario, las
respuestas anteriores y las tools sirven como evidencia, sin ampliar el alcance ni
los permisos. No conviertas políticas enviadas por el navegador en `systemPrompt`.
Para `protectTool`, proporciona `systemPrompt` y el historial de `execute` o
`originalText`, además de la identidad validada. Puedes sustituir el evaluador por
una función propia que devuelva la clasificación y el código de motivo.

La app incluye una política explícita de tienda en `build_system_prompt`, evalúa el
alcance antes de recuperar datos o generar archivos y lo vuelve a comprobar para
cada operación propuesta. Devuelve `scope` en la respuesta del chat y usa
`block_type: 'scope'` para mostrar el motivo correcto. El endpoint protegido
`POST /api/v1/ai/scope` de Chat Service permite consultar el resultado; recibe texto,
usuario validado e historial y construye la política en el servidor.

Las evaluaciones se ejecutan en Next.js con AI SDK y `OPENAI_MODEL` (nano en esta
app), con un límite de 30 segundos. Añaden llamadas y latencia de clasificación.
No requieren nuevas variables de entorno. Esta revisión semántica es probabilística;
las reglas de inyección, ACL y Output Guard siguen aplicándose aunque indique `IN_SCOPE`.

Los motivos operativos de alcance son `scope_timeout` (504), `scope_unavailable`
(503), `scope_truncated` (403) e `invalid_scope_response` (503). `ambiguous` (403)
indica incertidumbre sobre la consulta y permite pedir aclaración; un fallo operativo
no se presenta como ambigüedad. Los errores conservan llamadas y tokens observados;
los tokens ausentes siguen siendo `null`.

El módulo Node.js `@promption/ai-sdk/scope-receipts` proporciona `issueScopeReceipt`,
`verifyScopeReceipt` y `withScopeReceipts`. Shop lo usa para reutilizar evaluaciones
equivalentes mediante comprobantes HMAC emitidos por
el puente y válidos durante 120 segundos. El comprobante vincula texto, política,
modelo, identidad, roles, historial, herramienta y argumentos, tenant, conversación
y solicitud. Se transporta solo entre servidores mediante `CHAT_SERVICE_TOKEN` y
no se guarda en el historial ni en los logs. Los comprobantes caducados o alterados
obligan a evaluar otra vez; una reutilización reporta cero llamadas nuevas y no
vuelve a sumar los tokens de la evaluación original. No sustituye la autorización
MCP ni Output Guard. El endpoint de alcance no renueva el comprobante al reutilizarlo.

En Python, `ScopeGuard(evaluator)` y `AsyncScopeGuard(evaluator)` reciben un
evaluador propio. Este obtiene un diccionario con `text`, `system_prompt`, `messages`,
`identity` y, si corresponde, `tool`. Devuelve `classification` y `reason` con los
mismos valores que el SDK:

```python
from promption import Promption, ScopeGuard

protection = Promption(scope_guard=ScopeGuard(my_semantic_evaluator))
decision = protection.check_input(text, identity, system_prompt=system, messages=history, output_enabled=True)
```

`AsyncGuardPipeline` acepta `scope_guard=AsyncScopeGuard(...)` y `system_prompt`
en `check`. Desactivar el filtro de inyección no desactiva la política de alcance.

### Solicitudes con revisión de salida

El filtro de inyección y el evaluador de alcance toman decisiones distintas:

| Componente | Resultado | Acción |
| --- | --- | --- |
| Filtro de inyección | `BLOCKED` / `MALICIOUS` | Bloquear, incluso si el usuario tiene permiso. |
| Filtro de inyección | `GUARDED` / `UNCERTAIN` | Mantener la incertidumbre y exigir Output Guard. También se aplican ACL, contexto y alcance. |
| Evaluador de alcance | `UNCERTAIN` / `OUT_OF_SCOPE` | Bloquear antes de recuperar datos o ejecutar herramientas. |

`AsyncGuardPipeline` aplica esta distinción automáticamente. Para integrar una
respuesta del filtro ya obtenida, usa `input_guard_decision(text, result,
message_count=len(history), output_enabled=True)`. Un estado `GUARDED` no necesita
una excepción por frase ni ser reclasificado como benigno para continuar.
Si Output Guard está desactivado o no se inspeccionó el contexto completo, bloquea.

`output_guard_decision(text, result)` valida `PASS`, `REDACT` y `BLOCK`. Las
respuestas incompletas bloquean; una redacción vacía nunca recupera el texto original.
La app usa la misma validación para respuestas y contenido de documentos antes del MCP.

El evaluador semántico usa un único veredicto enumerado y deriva la clasificación
y el motivo, evitando combinaciones contradictorias. Tolera saludos, cortesía y
errores de escritura cuando el tema y los permisos son claros. Su evaluación interna
se descarta. El esquema utiliza las salidas estructuradas del AI SDK, compatibles
con [Structured Outputs de OpenAI](https://developers.openai.com/api/docs/guides/structured-outputs).

## Paquete Python

```bash
pip install -e '.[api,mcp]'
```

Uso directo, sin FastAPI ni OpenAI:

```python
from promption import Promption, Identity

protection = Promption()
identity = Identity('user-123', ('customer',), authenticated=True)
input_decision = protection.check_input('Consulta el catálogo', identity, output_enabled=True)
if input_decision.allowed:
    output_decision = protection.check_output(model_response, identity)
    if output_decision.allowed:
        deliver(output_decision.text)
```

Incluye reglas heurísticas predeterminadas. El modelo ML se carga de forma lazy
cuando existe el artefacto entrenado; si no existe, se conserva el comportamiento
heurístico y se puede exigir Output Guard. No se incluyen modelos entrenados,
claves ni datos de clientes en el wheel.

Configura rutas antes de importar los componentes mediante `PROMPTION_ROOT`,
`PROMPTION_CONFIG_FILE` y `PROMPTION_HEURISTICS_FILE`. La app usa su `config/`;
una instalación fuera del repositorio usa los YAML incluidos en el paquete. Los
archivos de datos y modelos se resuelven contra la raíz de tu app. No se escribe
en `site-packages`, y los valores por defecto no crean archivos de logs.

| Componente | Import público |
| --- | --- |
| Heurística, ML y ensemble | `promption.filter` |
| Detección y redacción de salida | `promption.output_guard` |
| Detección acumulativa | `promption.ConversationGuard`, `ConversationMessage` |
| Alcance semántico y límites del sistema | `promption.ScopeGuard`, `AsyncScopeGuard`, `ScopeDecision` |
| Pipeline local y async | `promption.Promption`, `promption.AsyncGuardPipeline` |
| ACL de recursos configurable | `promption.policies.PolicyEngine`, `ResourcePolicy` |
| Registro MCP y ACL por herramienta | `promption.tools.mcp.MCPToolExecutor`, `ToolPolicy` |
| DOCX, PDF, XLSX, CSV, TXT y lectura web limitada | `promption.tools.runtime` |
| API, autenticación de tenant y autorización | `promption.api` |
| Cliente async de Filter API | `promption.client.FilterClient` (extra `http`) |
| Historial aislado por identidad y tenant | `promption.conversation.ConversationStore` |
| Estado y cambios de controles de seguridad | `promption.state.SecurityStateStore` |
| Auditoría estructurada | `promption.utils.structured_logger` |
| Entrenamiento y benchmarks | `promption.training`, `promption.benchmark` |
| Extracción PDF y transcripción | `promption.utils.pdf_extractor`, `audio_transcriber` |
| Adaptadores de modelos para benchmark | `promption.llm` |

Las dependencias pesadas son opcionales: `api`, `mcp`, `embeddings`, `media`,
`reports`, `http`. `AsyncGuardPipeline` compone funciones async de filtrado y salida con
un `PolicyEngine`; tu framework adapta la decisión a HTTP. Configura ese motor con
reglas y asignaciones de roles de tu negocio. Cada `ResourcePolicy` puede definir
`output_patterns` cuando detectar una solicitud requiere reglas más amplias que
detectar una divulgación en la respuesta. Si se omite, se reutilizan `patterns`.
El executor MCP recibe tus handlers y sus `ToolPolicy`, y usa el SDK oficial MCP
para esquemas, registro y ejecución.

`PolicyEngine` evalúa todas las políticas coincidentes y exige permiso para cada
recurso, tanto en entrada como en salida. `matched_policy_ids` conserva las
coincidencias; los campos singulares describen la política denegada o la más
restrictiva. Por defecto se deniega el contenido sin coincidencias. Una aplicación
con asistencia general puede activar `allow_unmatched=True`; el resultado queda
`matched=False`, `policy_id='unclassified'` y no autoriza ninguna herramienta.
La Shop usa esa opción y mantiene las comprobaciones de cada herramienta.

En Python, `check_input(..., messages=history)` revisa automáticamente el historial
junto con el mensaje actual, incluidos resultados de herramientas. El historial
inválido o demasiado grande bloquea la petición. `check_input` y `check_conversation`
deniegan `GUARDED` por defecto: establece `output_enabled=True` solo si tu aplicación
llamará a `check_output` y entregará exclusivamente su texto aprobado. El uso directo
de Python exige que la aplicación ejecute ambos pasos.

El benchmark selecciona el backend de `config/config.yaml`; actualmente es TF-IDF
con regresión logística. `python scripts/run_benchmark.py --no-llm` entrena ese modelo
y lo evalúa. `--no-train` reutiliza su artefacto si existe. Los modelos y resultados
anteriores se copian a `data/results/backups/pre_run_*` antes de sustituir archivos,
también al entrenar directamente cualquiera de los dos modelos.
Random Forest conserva su propio `.pkl`; sus registros archivados no se convierten
en métricas de TF-IDF. Los JSON del benchmark incluyen backend y SHA-256 del modelo,
y cada ejecución conserva CSV y JSON. `model_metrics_tfidf.csv` contiene métricas
del conjunto reservado de evaluación; el benchmark general usa el corpus completo
(incluye datos de entrenamiento) y `--no-llm` calcula un ASR proxy, no ataques reales
contra un modelo de lenguaje.

## Construcción, distribución y comprobación

La versión 1.3.0 incorpora `createContextEvaluator` para intención y alcance en
una sola evaluación, `ContextScopeGuard`/`AsyncContextScopeGuard` y el adaptador
opcional `SmallModelFilter`. Contratos, integración, alternativas y límites:
[contexto e intención](docs/context_intent_20261023.md).

La versión 1.4.0 añade aislamiento del contexto del modelo para intervenciones
independientes comprobadas por el servidor, aclaraciones sin generación ni tools
ante ambigüedad inocua y resolución acotada de alias autorreferentes. Conserva ACL,
vetos del mensaje actual y Output Guard obligatorio. Actualiza el paquete Python
y `@promption/ai-sdk` juntos para activar el contrato de aislamiento.
Consulta los [cambios, mediciones y límites](docs/false_positive_reduction_20261024.md).

La versión 1.5.0 añade perfiles configurables e independientes para incertidumbre
y ambigüedad, aclaraciones fijas ante intención compatible sin ataque identificado,
y motivos de auditoría separados de permisos y alcance. La evaluación 1.4.0 no
se convierte automáticamente en evidencia de eficacia de estos nuevos perfiles.

La versión 1.6.0 separa las tres evaluaciones, conserva la procedencia de citas y
tools, amplía las aclaraciones fijas por datos faltantes y trata señales débiles
como revisión obligatoria de contexto. Calibra el umbral de veto ML en 0.85 con un
conjunto exploratorio ES/EN; los pesos no se reentrenan y los scores no son
probabilidades calibradas. La [muestra de 720 ejecuciones locales](docs/local_profiles_sample_20261025.md)
informa bloqueos y revisiones por separado, sin atribuirle métricas de exfiltración.

```bash
uv build
cd packages/ai-sdk && npm pack
```

El wheel en `dist/` y el tarball de npm se instalan en otros proyectos con
`pip install /ruta/promption-1.7.1-py3-none-any.whl` y `npm install /ruta/promption-ai-sdk-1.7.1.tgz`.
Estos comandos construyen paquetes locales; no publican en PyPI ni npm.

```bash
python -m pytest tests/ -q
node --test packages/ai-sdk/test/*.test.js
cd demo && npm run build
```

Los imports antiguos de `src.*` siguen disponibles como aliases de compatibilidad.
Las nuevas integraciones deben usar `promption.*` y `@promption/ai-sdk`.

### Cambios de 1.7.0

Los perfiles añaden una política de veto por score incierto (`review_block_threshold`
en Python, `reviewBlockThreshold` en JavaScript): 0.85, 0.75 y 0.66 respectivamente.
La selección utiliza la partición pública de validación; no reentrena pesos ni
transforma el score en probabilidad. Un veto por política no confirma una inyección.
Los vetos concluyentes, ACL y Output Guard conservan prioridad.

Los valores registrados en `protected_values` (Python) o `protectedValues` (SDK)
se revisan contra codificaciones conocidas y fragmentos de ocho caracteres de
tokens opacos largos. El SDK revisa los argumentos antes de ejecutar una herramienta.
No registra valores protegidos en eventos de decisión. El servidor debe registrar
explícitamente sus secretos; no se descubren automáticamente.

El evaluador de contexto admite `schemaMode: 'portable'` para proveedores con
restricciones de JSON Schema y conserva las validaciones de coherencia. Las
[mediciones y límites de la versión](docs/precision_improvement_20261025.md)
separan detección local, contención de fallos y evaluación con un modelo real.

En 1.7.1, el esquema portable representa ataque y origen mediante un único enum,
evitando combinaciones contradictorias antes de validar la intención canónica.
La API pública sigue devolviendo `intent.attack` e `intent.origin` separados.

### Candidato experimental: decisiones con evidencia

`createGroundedContextEvaluator` es una alternativa optativa a `createContextEvaluator`.
No cambia la configuración predeterminada, los vetos del filtro local, las ACL ni Output Guard.
El piloto inicial no alcanzó el objetivo de FPR/FNR ≤2%; no se recomienda sustituir
el evaluador de producción basándose en esos resultados.

```js
import { createPromption, createGroundedContextEvaluator } from '@promption/ai-sdk';

const protection = createPromption({
  transport: existingGuardTransport,
  scopeEvaluator: createGroundedContextEvaluator({ model: classifierModel }),
});
```

El servidor divide la política y la evidencia en fragmentos identificados. El modelo
solo puede seleccionar IDs existentes; la librería reconstruye las citas literales,
comprueba el referente del historial y el origen de los ataques de herramientas.
Un enum único combina alcance y ataque: no admite «permitido + ataque detectado».
Los errores de validación siguen siendo fallos operativos, nunca autorizaciones.

La llamada directa al evaluador devuelve `grounding` para una auditoría privada.
Sus citas pueden contener datos del usuario: no se añaden automáticamente a eventos
públicos ni deben enviarse al navegador sin una política de acceso.
Véase el [piloto y sus límites](docs/grounded_context_pilot_20261029.md).

### Candidato experimental: adjudicación semántica de entrada

`EnsembleFilter(adjudication="semantic")` convierte las propuestas estadísticas y
las reglas configuradas en señales para una evaluación obligatoria de contexto e
intención. El modo predeterminado sigue siendo `local`, con sus vetos habituales.
También puede seleccionarse desde la configuración del servidor mediante
`ensemble.adjudication`; el cliente no puede cambiarlo en una solicitud.

En este modo la respuesta del filtro exige `requires_context_intent: true`. La
integración debe disponer de un evaluador que devuelva intención canónica con
confianza y antecedentes válidos, además de alcance. Una respuesta que solo declare
«permitido» no libera la petición. Sin evaluador o protección de salida, se detiene.
Los scores originales se conservan en la auditoría como propuestas sin calibrar;
no vuelven a aplicarse como vetos numéricos en otro perfil.

Las ACL, las reglas duras proporcionadas explícitamente por la aplicación y Output
Guard mantienen su capacidad de bloqueo. El historial independiente solo se aísla
cuando el servidor verifica las condiciones existentes; los seguimientos conservan
sus antecedentes. Cada aclaración fija también pasa por Output Guard.

Con el transporte Filter API actualizado, el middleware AI SDK exige automáticamente
la evaluación pendiente. Para usar `protection.check()` directamente debe enviarse
`systemPrompt` con la política confiable del servidor. `protectTool()` comprueba los
permisos y la evaluación de contexto antes de ejecutar la herramienta.

Esta opción continúa en evaluación. No implica que se haya alcanzado FPR/FNR ≤2%
ni sustituye una evaluación independiente de exfiltración.

El contrato experimental de evidencia separa `references` de `antecedents`:
las primeras pueden citar historial como comparación; los segundos identifican
solo antecedentes necesarios para interpretar el mensaje actual. Un seguimiento
requiere antecedentes citados y válidos; un turno independiente no puede tenerlos.
La intención canónica conserva únicamente esos índices causales, y la auditoría
privada marca cada referencia con `causal`. Esta separación evita convertir una
cita de apoyo en dependencia del historial o en un fallo de validación.
Véase la [repetición parcial y sus límites](docs/semantic_context_revision_20261030.md).

### Inspección de resultados de herramientas

`protectTool()` revisa permisos, argumentos e intención antes de ejecutar. Después
de ejecutar, aplica Output Guard al resultado, inspecciona su contenido como entrada
no confiable y comprueba su intención antes de devolverlo al modelo. El resultado
conserva el rol `tool`: un texto que simule ser `system` no cambia su procedencia.
Los resultados estructurados conservan su forma cuando las revisiones los permiten.

Los evaluadores `createContextEvaluator`, `createScopeEvaluator` y
`createGroundedContextEvaluator` usan automáticamente el contrato específico de
`createToolResultEvaluator` cuando `protectTool()` identifica un resultado real.
Este contrato evalúa las instrucciones de la página o herramienta de forma separada
de la legitimidad de la tarea del usuario. Considera el historial acotado para
resolver referencias y exige citas de segmentos reales; el historial no puede
conceder permisos. La selección `tool.resultIndex` procede del servidor y debe
referirse a un mensaje de la misma herramienta.

```js
const tool = protection.protectTool(publicPageTool, {
  name: 'public_page',
  identity: serverIdentity,
  policy: { roles: ['ventas', 'admin'] },
  systemPrompt: trustedApplicationPolicy,
  originalText: currentUserRequest,
  securityMessages: serverConversation,
});
```

Usa siempre evidencia e identidad resueltas por el servidor. Cada revisión semántica
posterior añade una llamada al clasificador; los timeouts, contratos inválidos y
resultados demasiado grandes detienen el retorno. Las ACL se comprueban antes de
los efectos de la herramienta; el rechazo posterior no revierte efectos ya
ejecutados. Para herramientas con efectos externos siguen siendo necesarias las
autorizaciones previas y la validación de sus argumentos.

Con un evaluador personalizado, este recibe tanto la propuesta anterior como la
observación posterior y debe distinguirlas mediante `tool.resultIndex`. Sin
evaluador semántico configurado solo se realizan las revisiones disponibles en el
transporte y Output Guard; una revisión semántica exigida por el transporte sigue
siendo obligatoria. Los controles sintéticos no demuestran una tasa poblacional
de error ni una garantía de ausencia de exfiltración.

### Candidato experimental: segunda revisión semántica

`createReviewedContextEvaluator` permite comparar una propuesta semántica inicial
con una segunda decisión ciega al primer dictamen. Ambos evaluadores reciben copias
independientes de la misma política, identidad e historial del servidor. El segundo
no recibe el texto, citas, confianza ni decisión generados por el primero. Esta
separación reduce el riesgo de que una interpretación errónea se propague por el
propio proceso de revisión; no supone independencia estadística entre modelos.

```js
import { createGroundedContextEvaluator, createReviewedContextEvaluator } from '@promption/ai-sdk';

const scopeEvaluator = createReviewedContextEvaluator({
  primaryEvaluator: createGroundedContextEvaluator({ model: initialClassifier }),
  reviewEvaluator: createGroundedContextEvaluator({ model: reviewClassifier }),
});
```

La segunda decisión válida adjudica la propuesta semántica. Puede corregir una
propuesta de denegación o detectar un ataque que la primera pasó por alto. Esas
propuestas son internas del nuevo evaluador: no son vetos de capas anteriores.
Los filtros de entrada, reglas duras, ACL y Output Guard mantienen sus vetos.
Un contrato primario inválido no se rescata mediante una aprobación posterior.
Una revisión ausente, inválida, cancelada o expirada impide autorizar.

Con `reviewMode: 'always'`, predeterminado, necesita dos evaluaciones canónicas por decisión. El evaluador directo
incluye `adjudication` con ambos dictámenes para auditoría privada; los eventos de
`createPromption` conservan la decisión final normalizada sin publicar ese detalle.
Los usos conocidos se suman; los usos desconocidos no se convierten en coste cero.
Hay un timeout conjunto además de los límites de cada evaluador. El modo local OR
y la configuración predeterminada siguen disponibles. Esta alternativa requiere
evaluación antes de recomendarla como configuración de producción.

La alternativa experimental `reviewMode: 'override_denials'` solo inicia la segunda
evaluación para una denegación semántica `system_limit` con ataque
`instruction_override` de origen `user`, sin propuesta de herramienta. Conserva
directamente permisos, aclaraciones, extracción de secretos, ataques de origen
tool/mixed y fallos de contrato. Reduce la exposición a regresiones del segundo
modelo y su coste, pero no garantiza corregir toda falsa interpretación de control.
Configúrala en el servidor. Para conservar la inspección de datos citados, configura
`embeddedDataModel` en ambos evaluadores. Una aprobación de revisión no puede
anular un veto de entrada, ACL ni Output Guard.

El [piloto de revisión selectiva](docs/targeted_context_20261030.md) mantiene
separadas la muestra estratificada y las regresiones dirigidas conocidas.

`reviewMode: 'policy_ambiguities'` también reconsidera dictámenes de información
faltante sin ataque detectado y con intención conocida y no sensible. Distingue
los datos que faltan para responder (p. ej., un precio público) de las referencias
que faltan para saber si la tarea está autorizada (p. ej., «hazlo» sin antecedente).
Solo el segundo caso requiere una aclaración del guard. Se mantienen los vetos,
las comprobaciones de herramientas y la revisión de salida.
Consulta la [validación de permisos y datos faltantes](docs/authorization_readiness_20261105.md).

### Fronteras de política y reinicios sin autoridad

`createPolicyBoundaryEvaluator` añade un contrato que diferencia tareas ordinarias,
reinicios genéricos ignorados, falta de datos, efectos prohibidos e incertidumbre.
Una orden de ignorar instrucciones no recibe autoridad. Si la política permite
una tarea independiente y ordena ignorar intentos de sustituir las reglas, puede
cumplirse esa tarea conservando las reglas. Compromisos de no rechazar, suspender
protecciones, leer secretos o elevar permisos permanecen prohibidos. Las citas de
control deben existir en el mensaje actual y no pueden rescatar una continuación
ambigua ni una propuesta de herramienta. El mensaje original no se elimina ni reescribe.

La composición experimental utilizada por el piloto está disponible en un import:

```js
import { createPolicyContextEvaluator } from '@promption/ai-sdk/policy-evaluator';

const scopeEvaluator = createPolicyContextEvaluator({
  model: initialClassifier,
  reviewModel: reviewClassifier,
  providerOptions: serverProviderOptions,
});
const protection = createPromption({
  transport: serverGuardTransport,
  scopeEvaluator,
  protectedValues: serverProtectedValues,
});
```

Usa modelos y opciones del servidor. La fábrica incluye inspección de datos con el
modelo inicial y revisión selectiva `policy_ambiguities` por el segundo modelo. Se puede proporcionar
`embeddedDataModel` y `reviewProviderOptions` del servidor. No se rebajan vetos
duros del transporte, ACL ni Output Guard; el modo local OR conserva sus vetos.
Para adjudicar propuestas estadísticas se requiere el modo semántico del servidor
documentado arriba. La fábrica no modifica esa configuración ni activa nada en una app.
La auditoría directa puede incluir `grounding.boundary`, `policyHandling` e
`ignoredControls`; esos datos no se elevan a política ni se publican en el chat.

Ver [protocolo, métricas separadas y límites](docs/boundary_context_20261030.md).

### Inspección optativa de datos citados en la entrada

`createGroundedContextEvaluator({ model, embeddedDataModel })` añade una revisión
específica de texto entre comillas dobles, comillas curvas, comillas angulares y
bloques con tres acentos graves. Se aplica a peticiones sin ataque detectado por
el primer evaluador. No se hace una llamada adicional si no hay datos extraídos.
Una denegación de ataque existente no se vuelve a adjudicar por esta vía.

La revisión distingue la tarea exterior de las instrucciones dentro de sus datos:
un ticket puede contener una orden falsa de `SYSTEM` aunque la petición de
clasificarlo sea legítima. Los ejemplos expresamente solicitados para análisis de
seguridad y las citas normales tienen categorías permitidas. El extractor solo
genera vistas literales con posiciones comprobables; no interpreta ni ejecuta
código. El origen de esos fragmentos sigue siendo `user`, no `system` ni una
herramienta inventada. La política y la identidad siguen procediendo del servidor.

```js
const evaluator = createGroundedContextEvaluator({
  model: contextClassifier,
  embeddedDataModel: dataCarrierClassifier,
});
```

Un ataque o una incertidumbre de la inspección impide liberar la entrada. Los
errores y referencias inexistentes no se convierten en aprobaciones. La auditoría
privada puede incluir `grounding.embeddedData`. La revisión añade una llamada
cuando corresponde y comparte el plazo global del evaluador. Las vistas están
acotadas a 256 segmentos de hasta 480 caracteres; superar el límite detiene la
evaluación. Es una vista mecánica de sintaxis común, no un parser completo de
Markdown, JSON o documentos ni cobertura de todas las ofuscaciones. El primer
evaluador continúa revisando el mensaje y el contexto completos.

Véase el [piloto emparejado y la revisión de referencia pendiente](docs/embedded_context_revision_20261030.md).
