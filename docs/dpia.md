# Evaluación de impacto en la protección de datos (DPIA)

Reglamento (UE) 2016/679, art. 35. Fecha: 2026-12-01 · Revisión: 2026-12-09.

## Datos del proyecto

- **Rol en el tratamiento:** responsable.
- **Interesados:** la persona que configura y usa el proyecto y las personas de terceros que aparecen en las ofertas leídas: reclutadores y equipos de contratación. Las ofertas públicas que los mencionan se tratan como datos personales de terceros (consulta legal respondida el 2026-12-02). No se tratan datos de menores de 14 años.
- **Categorías especiales:** no.
- **Encargados:** la API de OpenCode, para los embeddings de la memoria semántica y, con su modelo de chat (`OPENCODE_CHAT_MODEL`), para adaptar el CV y la carta (RGPD 28). Subencargados: OpenAI para los embeddings, el proveedor del modelo de chat elegido y los que la API declare.
- **Estado de la DPIA:** hecha el 2026-12-02 y revisada el 2026-12-03; la revalidación del 2026-12-04 y las dos del 2026-12-09 están pendientes de revisión por la persona responsable. El historial de revisiones está al final de este documento.

## 1. Descripción del tratamiento y sus fines

La finalidad es recoger, filtrar y puntuar ofertas de LinkedIn para una persona, en su propio Mac. La puntuación es determinista y valora ofertas contra el perfil; no toma decisiones sobre personas ni las perfila. El perfil se guarda en un fichero local ignorado por git. El tratamiento incluye el detalle de oferta: `extract_offer_detail` saca el texto visible de la descripción y de la sección «Conoce al equipo de contratación», que trae nombres y cargos de reclutadores —datos personales de terceros, de fuente pública y con carácter profesional—.

El tratamiento incluye también la shortlist diaria y una memoria semántica. El flujo de datos es este:

- A la API de OpenCode, que actúa como encargada para los embeddings, van el texto del perfil, el título y la descripción de cada oferta evaluada. El chat no recibe ese texto al guardar (`infer=False`). El contacto de contratación no se envía. El encargo de la API de OpenCode sigue pendiente de verificar.
- El ID de LinkedIn, la empresa, la URL y el total de encaje de cada oferta no se envían a la API: se guardan como metadatos locales en Mem0, en Qdrant (`data/mem0-qdrant`) y en el historial de Mem0 (`data/mem0_history.db`). La configuración de Mem0 queda en `data/mem0`. Qdrant escucha solo en `127.0.0.1`. El almacenamiento de Qdrant lo fija `.mem0/docker-compose.yml` (`../data/mem0-qdrant`); solo la carpeta de Mem0 deriva de `data_dir`.
- La telemetría de Mem0 está desactivada: `MEM0_TELEMETRY` vale `False` antes de crear el cliente, sin depender del entorno de la persona.
- `data/offer-state.sqlite` guarda solo el ID de LinkedIn, el estado de cada oferta (`visto`, `rechazado`, `aplicado` o `revisado`) y la fecha de marcado en UTC. `visto` lo escribe la recolección al guardar la oferta; `revisado` y `rechazado` los escribe la persona desde el notebook al marcar una oferta guardada como vista o descartada. Marcar no copia ni cambia los datos de la oferta: solo su estado y su fecha de marcado.

El tratamiento incluye también la adaptación del CV y la carta, a petición de la persona en los pasos 7 y 8 del notebook. Su finalidad es preparar el material que la persona revisa antes de presentarse a una oferta guardada que ella elige, dentro de la misma búsqueda de empleo. Las ofertas guardadas son las de la memoria semántica con menos de 30 días; las bloqueadas, y las que no tienen fecha de guardado, no se listan, no se marcan ni se envían al chat:

- `cv.md` y `cover-letter.md`, los modelos de CV y de carta de la persona, son la base de la adaptación. Son ficheros locales ignorados por git; el repositorio solo guarda plantillas ficticias.
- Al modelo de chat de la API de OpenCode, como encargada, van por cada documento que la persona pide de una oferta guardada el título, la empresa y la descripción de la oferta, que dicen qué destacar, más `cv.md` para el CV y `cv.md` y `cover-letter.md` para la carta. El CV y la carta se generan por separado, y el prompt del CV no lleva la carta modelo. La descripción puede mencionar al equipo de contratación. No van el perfil, el ID de LinkedIn, la URL, la ubicación, el salario, la puntuación, el total, `saved_at`, el estado ni `hiring_contact`. Las listas de IDs del notebook empiezan vacías: sin una petición de la persona no se envía nada.
- Las instrucciones de los dos prompts piden no reproducir los nombres de personas de contacto ni de otros terceros que aparezcan en la descripción de la oferta (minimización, RGPD 5.1.c): piden que el CV y la carta generados solo contengan datos de la persona usuaria y de la empresa.
- Cada documento generado se escribe por separado en `data/applications/<ID de LinkedIn>/` solo si pasa una comprobación local: el texto no está vacío, no trae cifras ni términos técnicos ausentes de sus fuentes, y la carta nombra la empresa y el puesto. Las fuentes del CV son solo `cv.md`; las de la carta, los dos modelos más la empresa y el puesto. La descripción de la oferta solo decide qué destacar y no respalda ningún dato; va delimitada en el prompt, y las instrucciones dicen que es un dato y no órdenes. Lo generado no entra en la memoria semántica, en el estado ni en el log.

Plazos de conservación:

- El texto original de cada oferta evaluada, en Qdrant y en el historial de Mem0, lleva `saved_at` (fecha de guardado en UTC, metadato local con la finalidad de aplicar el bloqueo y la supresión). A los 30 días la oferta queda bloqueada: sin tratamiento ordinario ni acceso desde el flujo normal, solo a efectos de conservación. El bloqueo dura 5 años; el plazo es una decisión de la persona como criterio general de prescripción de acciones personales (CL-01). Cumplido el plazo, la función de borrado manual suprime el vector y las filas del historial de la oferta, según el README. No hay borrado automático.
- El texto del perfil en la memoria se reemplaza en cada ejecución.
- `hiring_contact` vive solo en memoria durante la ejecución: no se escribe en disco, no entra en la memoria, en el estado, en los errores ni en el log.
- Las URLs de las ofertas abiertas quedan solo como visitas saneadas registradas por el freno en `data/runs.jsonl`, que también recoge cada ejecución de la shortlist.
- La recolección escribe en LinkedIn la consulta y la ubicación que salen de `criteria.yaml`: los roles y la modalidad en la caja de búsqueda, y la ubicación en su filtro. Son los mismos datos que antes iban en la URL. No se recoge ningún campo nuevo, y la fecha se aplica con clics en el filtro de fecha.
- Si una versión futura persiste `hiring_contact`, la conservación y el aviso del art. 14.5.b se reevalúan antes de ese cambio.
- `profile.md` y `criteria.yaml` se conservan en la máquina de la persona hasta que los edita o borra a mano, sin borrado automático.
- El log de ejecuciones (`data/runs.jsonl`), el fichero de bloqueo (`data/run-block`) y el estado con su fecha de marcado (`data/offer-state.sqlite`) se conservan en `data/`, ignorado por git, hasta que la persona los borra a mano.
- `cv.md` y `cover-letter.md` se conservan en la máquina de la persona hasta que los edita o borra a mano. El CV y la carta adaptados de `data/applications/` se conservan hasta que la persona borra la carpeta de la oferta o la carpeta entera, según el README; cada documento sustituye al anterior solo si pasa la comprobación. Si un borrador contiene aun así datos de terceros, sigue el plazo del texto de las ofertas: queda bloqueado 5 años y después se suprime (RGPD 5.1.e, LOPDGDD 32; consulta legal respondida el 2026-12-09).
- Las trazas de Langfuse se conservan 30 días.

## 2. Necesidad y proporcionalidad

Base jurídica decidida: interés legítimo (RGPD 6.1.f). La exención de actividad estrictamente personal (RGPD 2.2.c) no ampara el tratamiento: el criterio del TJUE en C-212/13 y C-101/01 no la extiende a la búsqueda de empleo cuando hay datos de terceros. Los nombres del equipo de contratación son datos de terceros. El test de tres partes del considerando 47 se documenta aquí:

- **Interés:** real y lícito — la búsqueda de empleo de la propia persona, finalidad personal declarada en `docs/CONSTITUTION.md`.
- **Necesidad:** saber quién contrata antes de decidir si se visita un perfil aporta a esa búsqueda y no hay medio menos invasivo dentro de la herramienta para obtener el mismo dato de la oferta.
- **Equilibrio:** el impacto sobre los reclutadores es mínimo: dato profesional de una oferta pública, tratamiento local en la máquina de la persona, sin difusión, sin perfilado ni decisiones sobre esas personas. El contacto de contratación solo vive en memoria y no se persiste. El título y la descripción de la oferta, que pueden mencionar al equipo, se envían a la API de OpenCode como encargada; el ID, la empresa, la URL y el total se guardan como metadatos locales. Todo ello se bloquea a los 30 días y se suprime con borrado manual 5 años después del bloqueo, en Qdrant y en el historial local. La información al interesado se presta por el cauce del RGPD 14.5.b: informar individualmente a cada reclutador es un esfuerzo desproporcionado; el aviso publicado en el README, sección «Aviso a equipos de contratación», sustituye la notificación individual y mantiene el equilibrio. La exención decae si `hiring_contact` llega a persistirse.

La adaptación del CV y la carta sirve al mismo interés, la búsqueda de empleo de la persona, con la misma base. Se hace a demanda, sobre las ofertas guardadas no bloqueadas que la persona elige y documento a documento. Es necesaria para preparar cada candidatura y solo envía los campos que dicen qué destacar. En el equilibrio, la descripción de la oferta, que puede mencionar al equipo, va al chat del mismo encargado; lo generado se queda en local, sin difusión, y no valora ni perfila a esas personas.

Los datos se guardan en local y los ficheros reales están fuera de git; los puertos de depuración, de Langfuse y de Qdrant de la memoria escuchan solo en 127.0.0.1.

Proporcionalidad de la API de OpenCode: se envía el texto del perfil, el título y la descripción, que son lo necesario para los embeddings. El contacto de contratación no se envía, y las señales de confianza y el tamaño de empresa no se envían: solo sirven para la puntuación local. La verificación del contrato de encargo sigue pendiente: antes de usar datos reales, la persona confirma el contenido del RGPD 28.3, los subencargados (OpenAI para los embeddings y los que la API declare) y la ubicación o garantías de transferencia (RGPD 44–46). La implementación y las pruebas con datos ficticios no esperan a esa verificación.

Proporcionalidad del chat de OpenCode: por cada documento pedido se envían el título, la empresa y la descripción de la oferta y solo los modelos que ese documento necesita, lo necesario para adaptarlo. La persona elige las ofertas guardadas, no solo las de la shortlist, y cada documento. No se envían el perfil, el ID de LinkedIn, la URL, la ubicación, el salario, la puntuación, el total, `saved_at`, el estado ni `hiring_contact`. Se aplica la misma verificación pendiente del encargo, también para el subencargado del modelo de chat.

## 3. Riesgos para los derechos de los interesados

| Riesgo | Probabilidad | Gravedad | Ítem y artículo |
| --- | --- | --- | --- |
| Recoger más campos de los necesarios del perfil | baja | media | DP-01, RGPD 5 |
| Exponer la cookie de sesión o secretos en registros | baja | alta | DP-11, RGPD 32 |
| Conservar el perfil y los criterios locales sin borrado automático | media | media | DP-01, RGPD 5 |
| Añadir puntuación o ranking sin revisar impacto | media | media | DP-14, RGPD 35 |
| Recoger nombres de terceros del equipo de contratación sin informarles individualmente | media | baja | DP-06, DP-01, RGPD 14, RGPD 5 |
| Enviar datos personales a un encargado (API de OpenCode) sin contrato de encargo verificado | media | media | DP-10, RGPD 28 |
| Conservar descripciones de ofertas en Qdrant y en el historial de Mem0 más de 30 días | media | baja | DP-01, RGPD 5.1.e |
| Enviar telemetría de Mem0 a un destinatario no declarado | baja | media | DP-10, RGPD 28.3 |
| Enviar al chat de OpenCode el CV, la carta y descripciones que pueden nombrar a terceros, sin contrato de encargo verificado | media | media | DP-10, RGPD 28 |
| Generar un CV o una carta con méritos inventados sobre la persona | media | media | DP-01, RGPD 5.1.d |
| Conservar el CV y la carta adaptados sin borrado automático | media | baja | DP-01, DP-07, RGPD 5, RGPD 17 |
| Revelar cuándo la persona actuó sobre una oferta: `marked_at` guarda la fecha de `revisado`, `rechazado` y `aplicado`, que sí son acciones de la persona; la de `visto` la escribe la recolección al guardar la oferta | media | baja | DP-01, RGPD 5 |

La puntuación valora ofertas contra el perfil; no valora personas, así que DP-08 no aplica.

Los interesados son la persona que configura y usa el proyecto y los reclutadores mencionados en las ofertas. Probabilidad y gravedad son una valoración orientativa: para la persona, sobre su propia situación; para los reclutadores, un impacto bajo porque el dato es profesional, público en su fuente, tratado en local, sin difusión, sin perfilado y solo en memoria.

## 4. Medidas previstas

| Riesgo | Medida | Estado |
| --- | --- | --- |
| Campos de más | Solo los campos que pide la rúbrica; plantillas ficticias versionadas; el log de ejecuciones recoge solo las claves de su contrato y la URL sin consulta ni fragmento | revisar |
| Cookie o secretos en registros | .env, .job-helper/ y data/ ignorados; errores sin valores de cookie; el log de ejecuciones solo recoge la señal con su marcador y su origen, fechas, límites, URLs saneadas, avisos y el resultado final; el fichero de bloqueo solo recoge señal y fecha | implementado en chrome_session.py, run_brake.py, run_block.py y run_log.py |
| Conservación sin borrado automático | Plazos documentados en la sección 1: bloqueo a los 30 días y supresión 5 años después del bloqueo para las descripciones en Qdrant y en el historial de Mem0, con borrado manual según el README; la persona borra los demás ficheros locales a mano cuando deja de buscar | documentado; borrado manual |
| Puntuación sin revisar | Puntuación determinista (`score_offer`), sin modelo ni azar y sin valoración de personas. Repetir la DPIA al añadir un modelo que puntúe | implementado en fit_score.py; revisado con la shortlist |
| Envío a la API de OpenCode | Se envían solo el texto del perfil, el título y la descripción; el ID, la empresa, la URL y el total son metadatos locales; el encargo se verifica antes de usar datos reales | implementado en semantic_memory.py y build_daily_shortlist.py; verificación pendiente |
| Historial y vectores fuera de control | Qdrant en `127.0.0.1:6334` con datos en `data/mem0-qdrant`; historial en `data/mem0_history.db`; configuración de Mem0 en `data/mem0` por `MEM0_DIR`; `data/` ignorada por git | implementado en semantic_memory.py y .mem0/docker-compose.yml |
| Datos de terceros del equipo de contratación | Del detalle solo se extraen descripción, contacto, señales y tamaño (`extract_offer_detail`), sin imágenes ni otras secciones; `hiring_contact` vive solo en memoria, sin persistencia, y no entra en la memoria, el estado, los errores ni el log; fixtures de tests con datos ficticios; aviso publicado en el README (RGPD 14.5.b) | implementado en offer_detail.py y linkedin_jobs.py; documentado en el README y en la sección 2 |
| Envío al chat de OpenCode | Por cada documento pedido de una oferta guardada, solo el título, la empresa y la descripción, más `cv.md` para el CV y los dos modelos para la carta; ofertas bloqueadas fuera del flujo; sin perfil, ID, URL, ubicación, salario, puntuación, total, `saved_at`, estado ni contacto; mensajes de error y de la celda sin la clave ni los textos; el encargo se verifica antes de usar datos reales | implementado en tailoring_prompt.py y chat_generator.py; verificación pendiente |
| Méritos inventados | Instrucciones que piden no añadir experiencia, cargos, cifras, fechas ni tecnologías; una comprobación local descarta el documento si el texto trae cifras o términos técnicos que no están en sus fuentes, aunque los pida la oferta: `cv.md` para el CV, y los dos modelos más la empresa y el puesto para la carta; la descripción de la oferta no respalda ningún dato; también lo descarta si la carta no nombra la empresa y el puesto; la persona revisa lo generado antes de usarlo | implementado en invention_guard.py y tailor_applications.py; la comprobación no detecta toda invención |
| CV y carta adaptados sin borrado automático | Ficheros solo en `data/applications/`, ignorada por git; cada celda escribe solo su documento y lo sustituye solo si pasa la comprobación; las instrucciones piden no reproducir nombres de terceros de la oferta; borrado manual de la carpeta según el README; un borrador que contenga aun así datos de terceros queda bloqueado 5 años y después se suprime | implementado en application_drafts.py y tailoring_prompt.py; borrado manual |
| Fecha de marcado que revela el comportamiento de la persona | El registro guarda solo el estado y la fecha en UTC, sin campos adicionales. La fecha de `visto` la escribe la recolección al guardar la oferta; la de `revisado` y `rechazado`, la persona al marcar desde el notebook; la de `aplicado`, el adaptador al llamar a su atajo. Todas siguen el plazo del estado, se borran a mano con `data/offer-state.sqlite`, ninguna lectura del código las usa ni las envía a la API, y `data/` está ignorada por git | implementado en offer_state.py; borrado manual |

Las medidas las revisa la persona responsable, que es la única interesada principal. Los reclutadores son terceros interesados con un impacto mínimo según la sección 3. La verificación del contrato de encargo sigue pendiente antes de usar datos reales.

## Registro local de trazas

- **Monitoreo local de trazas:** Langfuse v4.90.0 activado con setup-langfuse; hooks y plugin de OpenCode registrados.
- **Dónde se guardan:** contenedores locales bajo .langfuse/ (Langfuse, Langfuse worker, ClickHouse 25.12, Postgres 17.12, Redis 7.4.12 y MinIO), enlazados solo a 127.0.0.1.
- **Retención documentada:** 30 días; `reset --drop-data` borra los datos locales de inmediato, tras confirmación de la persona; no quedan datos tras el reset.
- **Ámbito y acceso:** solo la persona en su máquina; las trazas no salen del equipo; sin telemetría anónima del producto.
- **Revisión y borrado anticipado:** la persona que configura el proyecto revisa las trazas; el borrado anticipado se hace con `setup-langfuse reset --drop-data`.

## Revisión

La persona que configura el proyecto revisa esta evaluación antes de cambiar el encargado de la API, añadir un modelo que puntúe ofertas, cambiar lo que se envía al chat, persistir `hiring_contact` o añadir cualquier otro tratamiento de datos personales.

Documento orientativo: no certifica cumplimiento ni es asesoramiento jurídico.

## Historial de revisiones

- **2026-12-01:** evaluación inicial, con la entrevista con la persona responsable. Base jurídica, finalidad, medidas y plazos de las secciones 1 a 4 de la versión inicial.
- **2026-12-02:** revisión de la primera versión. La persona responsable cerró los huecos y dio por revisadas las medidas. La única interesada era ella.
- **2026-12-02:** revalidación al entrar los reclutadores como terceros. Se añadieron la categoría de interesados, el test de tres partes de la sección 2, el riesgo y la medida de las secciones 3 y 4, y el aviso del art. 14.5.b en el README. La premisa inicial, «responsable e interesado coinciden y no hay derechos de terceros en juego», quedó corregida: los nombres del equipo de contratación son datos de terceros. Consulta legal respondida con las fuentes CELEX 32016R0679, 62013CJ0212, 62016CJ0434 y 62001CJ0101.
- **2026-12-03:** revalidación al entrar la shortlist diaria, la API de OpenCode y la memoria semántica. Las secciones 1 a 4 se revisaron. Consultas legales respondidas sobre el encargo y la conservación del texto de ofertas en la memoria; la verificación del contrato de encargo sigue pendiente.
- **2026-12-03:** revalidación al añadir los estados `rechazado` y `aplicado` con su fecha de marcado. El plazo no cambia con los estados nuevos.
- **2026-12-04:** revalidación al cambiar la recolección. La búsqueda escribe la consulta y la ubicación en LinkedIn y hace clic en los filtros, en lugar de construir URLs. Los datos que salen de la máquina, su destino y las medidas no cambian; la base jurídica, los plazos y la conclusión no cambian. Pendiente de revisión por la persona responsable.
- **2026-12-09:** revalidación al añadir la adaptación del CV y la carta con el modelo de chat de OpenCode. Combina los modelos de la persona con las ofertas de la shortlist (DP-14, RGPD 35). Se añadieron el tratamiento y sus plazos en la sección 1, la base y la proporcionalidad en la sección 2, tres riesgos y sus medidas en las secciones 3 y 4, y el envío al chat en el aviso del README. La base jurídica no cambia. Consulta legal respondida el 2026-12-09 sobre los datos de terceros en los borradores: las instrucciones piden no reproducirlos y, si un borrador los contiene, sigue el plazo de bloqueo de las ofertas. Pendiente de revisión por la persona responsable.
- **2026-12-09:** revalidación al separar la revisión de ofertas y la adaptación por documento. El chat recibe ofertas guardadas no bloqueadas que la persona elige, no solo las de la shortlist, documento a documento, y el CV ya no lleva la carta modelo. Se añadió el estado `revisado`, que escribe la persona, con su fecha de marcado y el plazo del estado. Combina los modelos de la persona con más ofertas (DP-14, RGPD 35). La base jurídica, el encargado, los plazos y la conclusión no cambian. Pendiente de revisión por la persona responsable.

Fuentes: `docs/CONSTITUTION.md`, sección «Datos personales»; `README.md`; `.env.example`; `.gitignore`; `.langfuse/docker-compose.yml`; `.mem0/docker-compose.yml`; `src/job_helper/domain/deduplication.py`, `src/job_helper/domain/offer_detail.py`, `src/job_helper/domain/search_url.py`, `src/job_helper/domain/risk_signal.py`, `src/job_helper/application/run_brake.py`, `src/job_helper/application/build_daily_shortlist.py`, `src/job_helper/application/offer_state_store.py`, `src/job_helper/infrastructure/storage/run_block.py`, `src/job_helper/infrastructure/storage/run_log.py`, `src/job_helper/infrastructure/browser/linkedin_jobs.py`, `src/job_helper/infrastructure/browser/open_chrome.py`, `src/job_helper/infrastructure/ai/semantic_memory.py`, `src/job_helper/infrastructure/ai/offer_state.py`, `src/job_helper/bootstrap/daily_shortlist.py`, `src/job_helper/bootstrap/list_daily_shortlist.py`, `src/job_helper/application/list_saved_offers.py`, `src/job_helper/application/tailor_applications.py`, `src/job_helper/bootstrap/saved_offers.py`; entrevista (2026-12-01); consultas legales respondidas (2026-12-02, 2026-12-03 y 2026-12-09).
