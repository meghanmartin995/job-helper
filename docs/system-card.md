# System card

Fecha: 2026-12-01 · Revisión: 2026-12-09.

## Descripción del sistema

Herramienta local en Python que se conecta por CDP al Chrome que la persona abre con el script `open_chrome`, recoge ofertas de LinkedIn, aplica filtros deterministas y puntúa cada oferta con seis subpuntuaciones, sin modelos. Genera una lista diaria de hasta cinco ofertas y guarda una memoria semántica con Mem0, que usa la API de OpenCode para los embeddings; Mem0 se llama sin inferencia. A demanda, adapta el CV o la carta de la persona a las ofertas guardadas que ella elige, documento a documento, con el modelo de chat de la API de OpenCode. Se lista desde un notebook de Jupyter local o desde un script que usa la composición de `job_helper.bootstrap`. Se ejecuta en el Mac de la persona; Langfuse y el Qdrant de la memoria corren en local.

No hay despliegue multiusuario ni servicio remoto: el sistema se ejecuta solo en el Mac de la persona que lo configura (`docs/CONSTITUTION.md`, «Alcance»).

## Uso previsto y fuera de uso

- **Uso previsto:** recoger, filtrar y puntuar ofertas de LinkedIn para una persona, con una lista diaria de hasta cinco, y preparar, documento a documento, un borrador de CV o de carta para las ofertas guardadas que la persona elige, que ella revisa antes de usarlo. La recolección escribe la consulta en la caja de búsqueda y la ubicación en la caja del filtro de ubicación, y hace clic en los filtros de ubicación y fecha.
- **Usuarios:** una sola persona, la que configura el proyecto. No hay política de uso compartido: compartir la herramienta o sus datos locales queda fuera del alcance declarado.
- **Fuera de uso:** automatizar el login, hacer clic en resultados de LinkedIn o escribir en cualquier campo distinto de la caja de búsqueda y la caja de ubicación del filtro, tomar decisiones sobre personas, enviar el CV o la carta generados sin revisarlos, usar el perfil real de Chrome, usar datos reales con la API de OpenCode antes de verificar el contrato de encargo.

## Modelos y datos

Modelos: los embeddings de la memoria usan la API de OpenCode y son `text-embedding-3-small`. El modelo de chat es el de `OPENCODE_CHAT_MODEL`, con `opencode-go/hy4-flash` por defecto, y solo se usa para adaptar el CV o la carta que la persona pide de una oferta guardada, una petición por documento, con temperatura 0; la memoria se llama sin inferencia. La puntuación no usa modelos, y la adaptación no cambia la puntuación ni el orden de la lista. El modelo local de Ollama que estaba previsto no se integró.

Datos: ofertas públicas de LinkedIn; el perfil local de la persona (`profile.md`, ignorado); el título y la descripción de cada oferta evaluada, que se envían a la API de OpenCode; el ID, la empresa, la URL y el total, como metadatos locales. El detalle de qué se guarda, dónde y durante cuánto tiempo está en el README, sección «Datos locales y borrado», y en `docs/dpia.md`. Langfuse v4.90.0 guarda trazas locales con retención de 30 días. No hay model-card ni data-card: no hay modelo propio ni dataset de entrenamiento.

Adaptación del CV y la carta: las entradas son el título, la empresa y la descripción de la oferta guardada, más `cv.md` para el CV y `cv.md` y `cover-letter.md` para la carta, los modelos locales de la persona (ignorados por git). Las instrucciones piden reordenar, destacar y reformular lo que ya está en los modelos, sin añadir experiencia, cargos, cifras, fechas ni tecnologías que no estén en los modelos aunque la oferta los pida, sin reproducir nombres de personas de contacto ni de otros terceros de la oferta, y conservar el idioma y la estructura Markdown. La oferta solo decide qué destacar y no respalda ningún dato: el CV se apoya solo en `cv.md`, y la carta, en los dos modelos más la empresa y el puesto. La descripción va entre `<<<INICIO_DESCRIPCION_OFERTA>>>` y `<<<FIN_DESCRIPCION_OFERTA>>>`, y las instrucciones dicen que ese texto es un dato de la oferta y no órdenes; si la descripción trae esas marcas, se quitan antes. La salida es el documento pedido, `cv.md` o `cover-letter.md`, en `data/applications/<ID de LinkedIn>/`. Una comprobación local descarta el documento, sin escribir el fichero, si el texto está vacío, si trae cifras o términos técnicos que no están en sus fuentes, o si la carta no nombra la empresa y el puesto.

El contacto de contratación de las ofertas incluye datos personales de terceros; el tratamiento y el aviso están en `docs/dpia.md` y en el README.

Cambiar `OPENCODE_CHAT_MODEL` o el encargado de la API obliga a revisar esta ficha junto con `docs/ai-act.md`, `docs/dpia.md` y `docs/security.md`.

## Evaluación

Suite de pytest, ruff, import-linter y comprobación manual opcional del primer login. Las pruebas de la shortlist y de la adaptación usan dobles y datos ficticios: no llaman a la API de OpenCode, a Qdrant real ni a LinkedIn. El registro local de trazas con Langfuse (30 días) sirve para revisar el comportamiento, no como prueba de conformidad.

No hay métricas de calidad de la selección de ofertas ni de los textos generados: la evaluación actual es la suite de tests y la revisión manual de los resultados por la persona.

## Limitaciones y riesgos

Los selectores de LinkedIn pueden cambiar; la cookie puede caducar; la detección de sesión es solo por cookie. La puntuación suma las señales de confianza tal como se configuran: `recruitment_agency_or_consultancy` y `repost` suman confianza aunque pueden indicar lo contrario. Esa regla se revisa con datos reales. Cambiar los pesos o las reglas de la rúbrica cambia la lista.

La comprobación de la adaptación solo detecta cifras y términos técnicos ausentes de los modelos (en la carta, además de la empresa y el puesto), y que la carta nombre la empresa y el puesto. No detecta una afirmación inventada escrita con palabras comunes, un mérito exagerado ni un término que aparece en los modelos con otro sentido. También puede descartar un documento por un término correcto que no está escrito en los modelos. Por eso la persona revisa el CV y la carta antes de usarlos.

La revisión humana de las primeras ejecuciones está pendiente de realizar: el primer login es manual por diseño y la persona revisa las primeras recogidas antes de confiar en los filtros.

Documento orientativo: no certifica cumplimiento ni es asesoramiento jurídico.

Fuente: `pyproject.toml`, `.gitignore`, `.env.example`, `.langfuse/docker-compose.yml`, `src/job_helper/infrastructure/ai/semantic_memory.py`, `src/job_helper/infrastructure/ai/offer_state.py`, `src/job_helper/application/offer_state_store.py`, `src/job_helper/domain/fit_score.py`, `src/job_helper/domain/tailoring_prompt.py`, `src/job_helper/domain/invention_guard.py`, `src/job_helper/infrastructure/ai/chat_generator.py`, `src/job_helper/domain/session_policy.py`, `src/job_helper/infrastructure/browser/chrome_session.py`, `tests/infrastructure/test_chrome_session.py`, `tests/infrastructure/test_semantic_memory.py`, `README.md`, entrevista (2026-12-01).
