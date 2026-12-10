# job-helper

job-helper es una ayuda personal para la búsqueda de empleo. Recoge ofertas de LinkedIn desde un Chrome controlado por CDP, las puntúa de forma determinista contra el perfil de la persona y le deja cada día una shortlist de hasta cinco ofertas. Guarda una memoria semántica con Mem0; sus embeddings usan la API de OpenCode en lugar del modelo local de Ollama que estaba previsto. Mem0 se llama sin inferencia: no extrae hechos ni usa el chat al guardar. La forma normal de listar las ofertas es el notebook `notebooks/daily_shortlist.ipynb`, de Jupyter. Para las ofertas guardadas que la persona elige, adapta el CV o la carta de presentación con el modelo de chat de OpenCode, documento a documento. El paquete Python está en `src/job_helper/`, y las capas y sus fronteras están en `docs/ARCHITECTURE.md`.

## Inicio rápido

1. Instala los requisitos:
   - uv.
   - Python 3.13, fijado en `.python-version`. `uv sync` usa un Python 3.13 gestionado por uv.
   - Docker, para el Qdrant de la memoria semántica.
   - Chrome, abierto con el script `open_chrome` para la sesión controlada por CDP.
   - Una clave de la API de OpenCode en el `.env` local. `.env.example` trae solo los nombres de las variables.
2. Instala las dependencias:

   ```bash
   uv sync
   ```

3. Copia las plantillas con datos ficticios y rellénalas en local:

   ```bash
   cp profile.example.md profile.md
   cp criteria.example.yaml criteria.yaml
   cp cv.example.md cv.md
   cp cover-letter.example.md cover-letter.md
   ```

4. Crea el `.env` a partir de `.env.example` y carga sus variables antes de ejecutar:

   ```bash
   set -a; source .env; set +a
   ```

5. Levanta el Qdrant de la memoria, que escucha en `127.0.0.1:6334`:

   ```bash
   docker compose -f .mem0/docker-compose.yml up -d
   ```

6. Comprueba el proyecto con las cuatro verificaciones:

   ```bash
   uv run pytest
   uv run ruff check
   uv run ruff format --check
   uv run lint-imports
   ```

7. Abre el notebook de la shortlist diaria y ejecuta sus celdas en orden, como se describe en «Notebook de la shortlist diaria».

## Perfil y criterios

Los ficheros reales `profile.md`, `criteria.yaml`, `cv.md` y `cover-letter.md` no se suben: `.gitignore` los deja fuera. El repositorio solo guarda las plantillas `profile.example.md`, `criteria.example.yaml`, `cv.example.md` y `cover-letter.example.md`, con datos ficticios. `cv.md` y `cover-letter.md` son los modelos de CV y de carta que los pasos 7 y 8 del notebook adaptan a cada oferta guardada que elige la persona.

`load_criteria`, en `job_helper.infrastructure.storage.criteria`, lee `criteria.yaml` y devuelve `Criteria`. La ruta por defecto es `criteria.yaml` en el directorio de trabajo. `preferences.desired_seniority` es obligatorio: `junior`, `mid` o `senior`. Un `criteria.yaml` sin ese campo no carga, y el error de `CriteriaLoadError` nombra el campo. `accepted_languages` es una clave de primer nivel. Quien ya tiene un `criteria.yaml` local añade `accepted_languages` y `preferences.desired_seniority` para que el cargador lo acepte.

`FileProfileSource`, en `job_helper.infrastructure.storage.profile`, lee `profile.md` en UTF-8. Un fichero ausente, ilegible o vacío lanza `ProfileLoadError`, con la ruta y la causa.

## Chrome y sesión de LinkedIn

Chrome lo abre a mano el script `open_chrome`, en `job_helper.infrastructure.browser.open_chrome`. Desde la raíz del proyecto, ejecuta `uv run python -m job_helper.infrastructure.browser.open_chrome`. Lanza Chrome con el perfil dedicado `.job-helper/chrome-profile`, `about:blank` y `--remote-debugging-port` en `127.0.0.1`, por defecto 9222; `--port N` elige otro puerto. Es la única bandera que añade: no lleva proxy, calentamiento ni banderas extra. Cuando el puerto responde como DevTools, escribe el número en `data/chrome-port`. Si Chrome no arranca o el puerto no responde, el script falla y no deja ese fichero. No termina Chrome: la ventana la cierra la persona.

`ChromeSession`, en `job_helper.infrastructure.browser.chrome_session`, no arranca Chrome. `connect()` lee el puerto de `data/chrome-port` (9222 si falta o no es válido) y conecta por CDP. No toca el perfil real de Chrome de la persona. El perfil y `data/` quedan fuera de git.

La sesión de LinkedIn se detecta por la cookie `li_at`. Si falta, el error pide usar el modo «primer login»: `first_login()` abre Chrome visible con el mismo perfil y termina cuando la persona lo cierra tras iniciar sesión a mano. La forma normal de hacerlo es la última celda del notebook, que llama a `bootstrap.first_login()`. El código no teclea credenciales ni envía mensajes, solicitudes de conexión o candidaturas. Sí escribe en la caja de búsqueda y en la caja de ubicación del filtro, y pulsa los filtros.

Al terminar, `close()` corta la conexión CDP, suelta Playwright y borra `data/chrome-port`. No termina Chrome. El puerto de depuración escucha solo en `127.0.0.1` mientras Chrome esté abierto con el script.

## Recolección de ofertas

La recolección escribe en LinkedIn solo lo que la búsqueda necesita, y no construye URLs con `keywords` ni `geoId`. `build_search_steps`, en `job_helper.domain.search_url`, convierte cada `Search` de `Criteria` en un paso: la consulta, la ubicación y la fecha. Un `Search` da un paso y admite una sola ubicación; con varias, falla con `search.location.several_locations`. La consulta son los roles unidos con « OR » y, después, la modalidad escrita como texto («remote», «hybrid» u «on-site»). Una ubicación fuera del mapa falla con `search.location.unknown_location`.

`LinkedInJobSearch` abre la página base de búsqueda sin parámetros, escribe la consulta en la caja de búsqueda y pulsa Enter. Después elige la ubicación en el filtro: escribe su nombre en la caja del filtro y hace clic en la opción sugerida. El `geoId` de esa opción debe coincidir con el mapa local (Unión Europea, España, Polonia, Madrid y Madrid y alrededores); si no coincide, falla con `search.location.geo_mismatch`. La fecha se aplica por «Todos los filtros», el radio de la fecha y «Mostrar resultados»; el desplegable rápido de fecha no filtra y no se usa. Antes de contar tarjetas, espera a que desaparezca «Actualizando tu búsqueda…» y a que el contador de resultados sea estable.

`extract_job_cards`, en `job_helper.domain.job_card`, extrae del HTML el id de LinkedIn, el título, la empresa y la ubicación de cada oferta; reconoce el enlace y el texto visible, no las clases CSS de LinkedIn.

`extract_offer_detail`, en `job_helper.domain.offer_detail`, saca el texto visible de la descripción y de la sección «Conoce al equipo de contratación», las señales de confianza y el tamaño de empresa, y el salario ofrecido y la antigüedad de la oferta, que se explican en el párrafo siguiente. El resto del texto de la página no se devuelve.

`LinkedInJobSearch`, en `job_helper.infrastructure.browser.linkedin_jobs`, satisface el puerto `OfferSource`. `collect_offers` aplica los límites duros: 3 búsquedas, 30 ofertas abiertas y 3 perfiles visitados. Una oferta excluida no se abre, y una oferta ya vista no se vuelve a abrir. No visita perfiles, no escribe en otros campos que la caja de búsqueda y la caja de ubicación del filtro, no hace clic en resultados y no inicia sesión. Los clics se limitan a elegir la ubicación y la fecha en los filtros. `RiskDetectedError` y `RunBlockedError` se propagan sin silenciarse. La recolección no persiste nada.

## Notebook de la shortlist diaria

El notebook `notebooks/daily_shortlist.ipynb` es la forma normal de listar las cinco ofertas. Desde la raíz del proyecto, carga el `.env` en la misma terminal (paso 4 del inicio rápido) y arranca Jupyter:

```bash
uv run jupyter lab
```

Abre `notebooks/daily_shortlist.ipynb` y ejecuta las celdas en orden, de arriba abajo. El notebook está dividido en ocho pasos:

1. **Preparar el entorno.** La celda comprueba que existen `profile.md` y `criteria.yaml` en la raíz; si falta alguno, lo nombra.
2. **Primer login de LinkedIn**, solo si no hay sesión guardada. La celda llama a `bootstrap.first_login()`, que abre Chrome con el perfil dedicado, imprime un aviso y no termina hasta que cierres el navegador. Busca la ventana —puede estar detrás de Jupyter o en otro espacio—, ve a `linkedin.com`, inicia sesión y cierra Chrome por completo. Esa celda solo deja la cookie de sesión en el perfil: no borra la shortlist ni escribe datos.
3. **Listar las ofertas.** Antes, abre Chrome con el script `open_chrome` (ver «Chrome y sesión de LinkedIn») y no lo cierres mientras usas el listado. La celda llama a `list_daily_shortlist`, de `job_helper.bootstrap`, que valida la configuración de la API de OpenCode, se conecta al Chrome abierto en un hilo propio —Jupyter tiene un loop de asyncio donde la API síncrona de Playwright no arranca— y corta la conexión al terminar, también si falla. La conexión no termina Chrome. Si LinkedIn pide verificación, detecta actividad inusual o cierra la sesión, Chrome queda abierto en la página de riesgo hasta que la persona lo cierra (ver «Freno de riesgo y log de ejecuciones»). Puede tardar varios minutos.
4. **Ver el resultado.** La celda muestra las ofertas con sus seis subpuntuaciones, su total y sus señales de confianza, o un mensaje si ninguna supera el umbral.
5. **Ofertas guardadas.** La celda llama a `list_saved_offers`, de `job_helper.bootstrap`, y no necesita el paso 3 en la misma sesión: basta con que la celda del paso 1 diga «Ficheros locales listos», con el `.env` cargado antes de arrancar Jupyter y Qdrant en marcha. Las ofertas guardadas son las que la recolección dejó en la memoria semántica en los últimos 30 días; las bloqueadas, de más de 30 días, no salen. La celda las muestra en tres grupos, de la más reciente a la más antigua: **nuevas**, sin estado o con `visto`; **vistas**, con `revisado` o `aplicado`; y **descartadas**, con `rechazado`. Cada oferta muestra su ID de LinkedIn, el título, la empresa y si ya existen su CV y su carta en `data/applications/<ID de LinkedIn>/`. Listar no envía nada al modelo de chat.
6. **Marcar vistas o descartadas.** La persona escribe IDs del paso 5 en `SEEN_IDS` y `DISCARDED_IDS`, que empiezan vacías. La celda llama a `mark_offers_seen`, que escribe `revisado`, y a `mark_offers_discarded`, que escribe `rechazado`. Marcar solo cambia el estado y su fecha de marcado: no borra la oferta, su CV ni su carta. Una oferta descartada se puede volver a marcar como vista, y gana el último estado.
7. **CV adaptado.** La persona escribe IDs del paso 5 en `CV_IDS`, que empieza vacía. La celda necesita `cv.md` en la raíz y llama a `tailor_saved_cvs`, de `job_helper.bootstrap`. Para cada oferta guardada de la lista envía al modelo de chat `cv.md` y el título, la empresa y la descripción de la oferta, escribe solo `data/applications/<ID de LinkedIn>/cv.md` e imprime su ruta. No lee ni toca la carta.
8. **Carta adaptada.** Igual que el paso 7, con `COVER_LETTER_IDS` y `tailor_saved_cover_letters`. Necesita `cv.md` y `cover-letter.md`, envía los dos modelos y el título, la empresa y la descripción de la oferta, y escribe solo `data/applications/<ID de LinkedIn>/cover-letter.md`. No toca el CV.

En los pasos 6 a 8, la celda quita los espacios de los IDs, descarta los vacíos y, si no queda ninguno, lo dice sin llamar a nada. Los IDs que no son ofertas guardadas (no existen, están bloqueados o la recolección no los guardó) no se marcan ni se generan: la celda los nombra aparte. En los pasos 7 y 8, un documento que pasa las comprobaciones sustituye al de la ejecución anterior; si falla, el anterior queda como estaba. La descripción de la oferta va delimitada en el prompt, y las instrucciones dicen que es un dato de la oferta y no órdenes. La comprobación usa estas fuentes: para el CV, `cv.md`; para la carta, `cv.md`, `cover-letter.md` y la empresa y el puesto de la oferta. Un documento falla si el texto generado está vacío, si trae cifras o términos técnicos que no están en esas fuentes (la celda los nombra), o, en la carta, si no nombra la empresa y el puesto; el fallo de una oferta no detiene las demás. La oferta solo decide qué destacar: un requisito suyo que no está en los modelos se señala. La comprobación no detecta toda invención: revisa lo generado antes de usarlo.

Los errores conocidos se muestran con su mensaje; los técnicos, con un texto genérico y sin trazas. La sección final «Solución de problemas» del notebook recoge la verificación de LinkedIn, la actividad inusual, la sesión cerrada, el campo obligatorio `preferences.desired_seniority` de `criteria.yaml`, los ficheros ausentes, los modelos `cv.md` y `cover-letter.md` ausentes, la lista de IDs vacía, el ID que no es una oferta guardada, las cifras o términos señalados en el texto generado, la carta que no nombra la empresa o el puesto, el error técnico, `data/run-block` y los avisos de Qdrant y TensorFlow Lite.

El notebook se guarda sin salidas, para que los títulos, las empresas y las URLs de las ofertas no entren en git. Ruff lo revisa y lo formatea; import-linter no lo analiza.

La prueba de sesión cerrada puede dejar `data/run-block`. Mientras ese fichero exista, ninguna ejecución arranca. Para quitarlo, bórralo a mano, como se describe en «Freno de riesgo y log de ejecuciones».

## Shortlist diaria

`build_daily_shortlist`, en `job_helper.application.build_daily_shortlist`, lee el perfil y los criterios, recolecta ofertas, puntúa cada una y devuelve como máximo cinco. Solo entran las ofertas con total igual o superior a `limits.fit_threshold`, ordenadas de mayor a menor total. Cada oferta muestra sus seis subpuntuaciones, su total y sus señales de confianza.

Cada oferta muestra también el salario ofrecido y cuándo se publicó. `extract_salary` y `extract_posted_ago`, en `job_helper.domain.offer_facts`, los leen del texto visible del detalle. El salario solo cuenta si es anual en euros («40.000 € - 50.000 €/año», «€45K/yr»); un sueldo por mes o por hora se ignora. Los dos se leen solo del texto de la propia oferta: la lista de otras ofertas que trae la página, desde el encabezado «Más empleos», «Empleos similares», «More jobs» o «Similar jobs», no cuenta. El salario se busca primero fuera de la descripción y, si no hay, dentro. La antigüedad («hace 3 días», «2 weeks ago») se muestra siempre en español. Sin salario, el notebook muestra «no publicado». El salario leído alimenta también la subpuntuación de salario.

La puntuación es determinista: no usa modelos ni azar. Seis subpuntuaciones de 0 a 100, con los pesos de `rubric` de `criteria.yaml`, forman el total: encaje del stack, nivel de seniority, modalidad y ubicación, salario, señales de confianza de la empresa y tamaño de empresa. Las exclusiones de `exclude_offer` son el único filtro duro; las señales y el tamaño pesan en el total, pero no excluyen una oferta.

Cada ejecución marca como `visto` cada oferta que devuelve la recolección, pase o no el umbral. Las ofertas con cualquier estado (`visto`, `rechazado`, `aplicado` o `revisado`) no se vuelven a abrir ni entran en el resumen. La persona escribe `revisado` y `rechazado` desde el paso 6 del notebook; `aplicado` no lo escribe ninguna celda.

Para scripts, el punto de entrada es `build_daily_shortlist_service`, en `job_helper.bootstrap`. Recibe la página de Chrome ya abierta, las rutas y los ajustes de la API. No lee `.env` ni el entorno. Quien llama abre y cierra la sesión. El notebook no usa esta función: usa `list_daily_shortlist`, que abre y cierra Chrome por su cuenta y recibe el entorno por parámetro.

Ejemplo para scripts. Antes, abre Chrome con el script `open_chrome`, como se describe en «Chrome y sesión de LinkedIn»:

```python
from pathlib import Path

from job_helper.application.build_daily_shortlist import BuildDailyShortlistCommand
from job_helper.bootstrap import build_daily_shortlist_service
from job_helper.infrastructure.ai.semantic_memory import AiSettings
from job_helper.infrastructure.browser.chrome_session import ChromeSession

session = ChromeSession()
try:
    session.connect()
    daily = build_daily_shortlist_service(
        page=session.new_page(),
        profile_path=Path("profile.md"),
        criteria_path=Path("criteria.yaml"),
        data_dir=Path("data"),
        ai=AiSettings.from_env(),
    )
    shortlist = daily(BuildDailyShortlistCommand())
finally:
    session.close()
```

`AiSettings.from_env()` lee `OPENCODE_BASE_URL`, `OPENCODE_API_KEY` y `OPENCODE_CHAT_MODEL`. Si `OPENCODE_CHAT_MODEL` no se define, vale `opencode-go/hy4-flash`. `OPENCODE_BASE_URL` debe usar `https`: los pasos 7 y 8 envían por ella el texto de `cv.md`, de `cover-letter.md` y de las ofertas.

## Freno de riesgo y log de ejecuciones

`detect_risk`, en `job_helper.domain.risk_signal`, clasifica una página por su URL, su título y los frames visibles, y devuelve `CAPTCHA`, `UNUSUAL_ACTIVITY`, `SESSION_CLOSED` o ninguna señal. No lee el contenido HTML. Cada señal lleva el marcador que coincidió y su origen, que es `url`, `título` o `iframe`. Los frames de telemetría conocidos (`li.protechts.net`, `cs.ns1p.net`, `merchantpool1.linkedin.com` y `www.google.com/recaptcha/enterprise/anchor`) se descartan antes de cualquier otra comprobación, así que no frenan aunque su URL lleve `uc=scraping`. Un iframe frena solo si es visible y su URL tiene `/checkpoint`, `captcha` o `uc=scraping`. Las URLs de los frames no se guardan en el registro, en los errores ni en los logs. La recolección observa cada página tras la carga y otra vez tras el desplazamiento o la lectura. `RunBrake`, en `job_helper.application.run_brake`, para la ejecución con `RiskDetectedError` ante una señal, escribe el bloqueo y deja el registro. Tras una `RiskDetectedError`, `list_daily_shortlist` deja Chrome abierto en la página de riesgo: `keep_open()` suelta Playwright, pero no borra el puerto ni termina el proceso. La verificación puede ser invisible y servirse en un iframe, así que se resuelve en esa ventana; después la persona cierra Chrome, borra `data/run-block` y vuelve a ejecutar la celda. Ante cualquier otro error, la conexión se corta con `close()` y Chrome sigue abierto hasta que la persona lo cierra.

El recolector desplaza la página con la rueda del ratón, no con JavaScript inyectado, y espera `domcontentloaded` con un plazo de 20 segundos. La pausa de lectura está acotada a 25 segundos aunque el HTML sea muy largo: un HTML completo de LinkedIn podía dejar la ejecución dormida durante horas.

El bloqueo es `data/run-block`, con la señal y la fecha en JSON. Mientras exista el fichero, ninguna ejecución arranca. No hay desbloqueo automático: solo el borrado manual lo quita.

El log es `data/runs.jsonl`: una línea JSON por ejecución con las fechas en UTC, las páginas visitadas con su URL saneada (sin consulta ni fragmento), los límites, la señal con su marcador y su origen (`signal_marker` y `signal_origin`), los avisos (`notices`) y el resultado. El único aviso es `zero_cards`: una búsqueda que no devuelve tarjetas lo añade cuando la página ya no muestra «Actualizando tu búsqueda…» y el contador es estable. La ejecución sigue con el resto de búsquedas. No recibe cookies, valores del `.env`, datos del perfil de Chrome ni contenido de páginas.

## Datos locales y borrado

`data/` está ignorado por git y contiene los datos locales de la shortlist:

- `data/offer-state.sqlite`: el ID de LinkedIn, el estado de cada oferta (visto, rechazado, aplicado o revisado) y la fecha de marcado en UTC. No guarda descripciones.
- `data/mem0-qdrant/`: los vectores de la memoria semántica, con el texto original del perfil y de cada oferta evaluada, y sus metadatos locales (ID de LinkedIn, empresa, URL y total de encaje). Qdrant escucha solo en `127.0.0.1:6334`. Mem0 no extrae hechos de esos textos. El almacenamiento de Qdrant lo fija `.mem0/docker-compose.yml` (`../data/mem0-qdrant`); solo la carpeta de Mem0 deriva de `data_dir`.
- `data/mem0_history.db`: el historial de Mem0, con los mismos textos y metadatos.
- `data/mem0/`: la configuración de Mem0. `MEM0_DIR` la fija a esta carpeta, y no a `~/.mem0/`.
- `data/runs.jsonl` y `data/run-block`: el log de ejecuciones y el fichero de bloqueo.
- `data/applications/<ID de LinkedIn>/`: el CV (`cv.md`) y la carta (`cover-letter.md`) adaptados a una oferta guardada. Cada fichero se escribe por separado, solo para los IDs que elige la persona: el paso 7 escribe el CV y el paso 8, la carta. Un documento sustituye al anterior solo si pasa las comprobaciones.

La API de OpenCode recibe el texto del perfil, el título y la descripción de cada oferta evaluada, para los embeddings. El chat no recibe ese texto al guardar, porque Mem0 se llama sin inferencia. El ID, la empresa, la URL y el total de encaje no se envían a los embeddings: se guardan como metadatos locales. En los pasos 7 y 8, el modelo de chat de OpenCode (`OPENCODE_CHAT_MODEL`) recibe, por cada documento pedido de una oferta guardada, el título, la empresa y la descripción de la oferta, más `cv.md` para el CV y `cv.md` y `cover-letter.md` para la carta. No recibe el perfil, el ID, la URL, la ubicación, el salario, la puntuación, `saved_at` ni el estado. Lo generado solo se escribe en `data/applications/`. El contacto de contratación (`hiring_contact`) no sale de la máquina: no entra en ningún texto enviado, en la memoria, en el estado, en los errores ni en los logs. La telemetría de Mem0 está desactivada en el código.

Plazos: cada oferta guardada lleva en sus metadatos locales `saved_at`, la fecha de guardado en UTC. Cuando la oferta cumple 30 días, queda bloqueada: su texto original y sus metadatos siguen en Qdrant y en el historial de Mem0, sin tratamiento ordinario ni acceso desde el flujo normal, solo a efectos de conservación. El bloqueo dura 5 años desde que la oferta cumple 30 días. Cumplido ese plazo, el borrado manual suprime el vector y las filas del historial de la oferta. El plazo de 5 años es una decisión de la persona como criterio general de prescripción de acciones personales; no es un dato del repositorio. El perfil en la memoria se reemplaza en cada ejecución. El estado de las ofertas, el log, el fichero de bloqueo y `data/applications/` se conservan hasta que la persona los borra a mano. Un borrador de `data/applications/` que aun así contenga datos de terceros queda bloqueado 5 años y después se suprime, según `docs/dpia.md`. No hay borrado automático.

El borrado de ofertas antiguas es una llamada que hace la persona; la shortlist no borra nada. Con el mismo patrón que la shortlist:

```python
from pathlib import Path

from job_helper.application.purge_old_offers import PurgeOldOffersCommand
from job_helper.bootstrap import build_purge_old_offers_service
from job_helper.infrastructure.ai.semantic_memory import AiSettings

purge = build_purge_old_offers_service(
    data_dir=Path("data"),
    ai=AiSettings.from_env(),
)
result = purge(PurgeOldOffersCommand())
print(result.removed)
```

`removed` es el número de ofertas suprimidas. Las bloqueadas, las recientes, el perfil y las ofertas sin `saved_at` no cuentan ni se tocan. Las ofertas guardadas antes de esta versión no tienen `saved_at`, así que esta función no las suprime.

Para borrar la memoria entera a mano:

```bash
docker compose -f .mem0/docker-compose.yml down
rm -rf data/mem0-qdrant data/mem0_history.db data/mem0
```

`down` detiene Qdrant y no borra datos: los datos quedan en `data/mem0-qdrant` hasta que los borras con `rm`. Para que la shortlist vuelva a puntuar las ofertas ya vistas, borra también `data/offer-state.sqlite`.

Para borrar el CV y la carta de una oferta, borra su carpeta; para borrarlos todos, la carpeta entera. No quedan copias en la memoria semántica, en el estado ni en el log:

```bash
rm -rf data/applications/<ID de LinkedIn>
rm -rf data/applications
```

Trazas de Langfuse: Langfuse v4.90.0 está activo en el Mac de la persona, con hooks y plugin de OpenCode registrados. Las trazas locales se conservan 30 días. El borrado inmediato es `setup-langfuse reset --drop-data`, y la skill pide confirmación a la persona antes de borrar.

## Aviso a equipos de contratación

El detalle de una oferta de LinkedIn puede nombrar a las personas de su equipo de contratación. job-helper lee esos nombres y cargos al extraer el detalle de la oferta. Aviso conforme al artículo 14 del RGPD, publicado aquí por ser la información individual desproporcionada (art. 14.5.b RGPD):

- **Responsable:** la persona que configura y ejecuta job-helper en su propio Mac. No hay organización detrás. El texto del perfil, el título y la descripción de cada oferta se envían a la API de OpenCode para los embeddings, y el título, la empresa y la descripción de cada oferta guardada cuyo CV o carta pide la persona, a su modelo de chat. OpenCode los trata por cuenta de la persona como encargada del tratamiento; el contrato de encargo está pendiente de verificar.
- **Finalidad:** saber quién contrata antes de decidir si la persona busca o contacta ese perfil, en su propia búsqueda de empleo.
- **Datos tratados:** nombre y cargo tal como aparecen en la sección pública «Conoce al equipo de contratación» de la oferta. La fuente es la oferta pública de LinkedIn; los datos no se obtienen del interesado.
- **Base jurídica:** interés legítimo de la persona usuaria (art. 6.1.f RGPD), con el test de tres partes documentado en `docs/dpia.md`.
- **Conservación:** el contacto de contratación solo vive en memoria durante la ejecución. No se escribe en disco, no sale de la máquina y no entra en la memoria semántica ni en el estado. El título y la descripción de la oferta, que pueden mencionar al equipo, sí se envían a la API de OpenCode, para los embeddings y, cuando la persona pide el CV o la carta de esa oferta guardada, al modelo de chat; el ID, la empresa, la URL y el total se guardan como metadatos locales. Lo enviado a los embeddings se guarda en Qdrant y en el historial local: a los 30 días se bloquea y, 5 años después, se suprime con el borrado manual según «Datos locales y borrado». Las instrucciones al modelo de chat piden no reproducir en el CV ni en la carta los nombres de personas de contacto ni de otros terceros que aparezcan en la oferta. El CV y la carta generados se guardan en `data/applications/` hasta que la persona los borra a mano; si uno contiene aun así datos de terceros, queda bloqueado 5 años y después se suprime, según `docs/dpia.md`.
- **Derechos:** acceso, rectificación, supresión, limitación, portabilidad y oposición. Se ejercen hablando directamente con la persona responsable del proyecto, que atiende la petición sin tratamiento adicional.
- **Más información:** `docs/dpia.md` y `docs/CONSTITUTION.md`, sección «Datos personales».

Si una versión futura persiste `hiring_contact`, esta exención decaerá y el aviso deberá reevaluarse antes de ese cambio.
