# Constitución

## Objetivo

Ayuda personal de búsqueda de empleo que recolecta y filtra ofertas de LinkedIn para una persona. La herramienta lista hasta cinco ofertas al día con una puntuación determinista, y cubre también la recolección y el filtrado. Para cada oferta de la shortlist, genera un CV y una carta adaptados con el modelo de chat de OpenCode a partir de los modelos de la persona; la puntuación sigue siendo determinista y no usa ese modelo. Los embeddings de la memoria usan la API de OpenCode; Mem0 se llama sin inferencia y no extrae hechos. No es un servicio multiusuario.

## Alcance

Entra: una persona en su Mac; ofertas de LinkedIn; perfil local; criterios locales; sesión de Chrome dedicada, abierta a mano con un script; escritura en la caja de búsqueda y en la caja de ubicación del filtro de LinkedIn, y clics en los filtros de ubicación y fecha; filtros y puntuación deterministas; shortlist diaria; memoria semántica con Mem0 y Qdrant local; la API de OpenCode para los embeddings y, con su modelo de chat, para adaptar el CV y la carta a cada oferta de la shortlist, declarada en «Datos personales»; modelos locales de CV y de carta y sus versiones adaptadas en `data/applications/`; documentación local; agentes del repositorio. Queda fuera: login automatizado, clics en resultados de LinkedIn, escritura en cualquier otro campo de LinkedIn, decisiones sobre personas, perfilado de personas, servicio remoto, datos de menores y cualquier servicio de IA distinto de la API de OpenCode.

## Principios

- El dominio no hace entrada ni salida.
- Capas claras: dominio, aplicación, infraestructura y shared; composición única en `job_helper.bootstrap`.
- Playwright solo en `infrastructure/browser/`; LangChain/LangGraph solo en `infrastructure/ai/`; PyYAML solo en `infrastructure/storage/`.
- Coste: la API de OpenCode cobra por uso en los embeddings y en el chat que adapta el CV y la carta, con dos peticiones por oferta de la shortlist. Es la elección de la persona y sustituye al modelo local de Ollama previsto, así que el coste deja de ser cero en esa parte. La puntuación no usa modelos y no tiene coste de API.
- Sin servicio externo de IA distinto de la API de OpenCode, salvo lo que decida la persona.
- Privacidad: ficheros reales fuera de git; sin secretos en logs ni errores; puertos locales; en LinkedIn solo se escribe en la caja de búsqueda y en la caja de ubicación del filtro, y solo se hace clic en los filtros; trazas locales de Langfuse con retención de 30 días y borrado inmediato con `setup-langfuse reset --drop-data`.
- Honestidad: no afirmar cumplimiento legal; huecos declarados; no inventar datos.
- Riesgo aceptado: escribir en las cajas de LinkedIn y hacer clic en sus filtros puede contar como automatización que sus condiciones de uso no permiten. La persona usuaria conoce ese riesgo y lo acepta; no hay consulta legal sobre él.

## Datos personales

- **Rol en el tratamiento:** responsable
- **Interesados:** la persona que configura y usa el proyecto y las personas de terceros que aparecen en las ofertas leídas: reclutadores y equipos de contratación. Las ofertas públicas que mencionan personas sí se tratan como datos personales de terceros: su carácter profesional y su publicidad no excluyen el tratamiento (consulta legal respondida el 2026-12-02). No se tratan datos de menores de 14 años.
- **Base jurídica:** interés legítimo (RGPD 6.1.f) — la búsqueda de empleo de la persona usuaria. El test de tres partes (considerando 47) está documentado en `docs/dpia.md`.
- **Categorías especiales:** no
- **Encargados:** la API de OpenCode, como encargada del tratamiento (RGPD 28), para los embeddings de la memoria. El chat no recibe el texto al guardar. Recibe el texto del perfil y, por cada oferta evaluada, su título y su descripción. El ID de LinkedIn, la empresa, la URL y el total de encaje se guardan como metadatos locales en Mem0, con el mismo plazo de conservación. Nunca recibe `hiring_contact`, y ese contacto no se persiste. Por su modelo de chat (`OPENCODE_CHAT_MODEL`) recibe, para adaptar el CV y la carta a cada oferta de la shortlist, `cv.md`, `cover-letter.md` y el título, la empresa y la descripción de la oferta; no recibe el perfil, el ID de LinkedIn, la URL, la ubicación, el salario, la puntuación ni `hiring_contact`. Sus subencargados son OpenAI para los embeddings, el proveedor del modelo de chat elegido y los que la API declare. El contrato de encargo y las garantías de transferencia (RGPD 28.3, 44–46) están respondidos en consulta legal, pero su verificación sigue pendiente antes de usar datos reales.
- **Conservación:** el texto original del perfil y de cada oferta evaluada, con sus metadatos, lleva `saved_at`, la fecha de guardado en UTC. A los 30 días la oferta queda bloqueada: se conserva en Qdrant y en el historial local de Mem0, dentro de `data/`, sin tratamiento ordinario ni acceso desde el flujo normal, solo a efectos de conservación. El bloqueo dura 5 años; después, el borrado manual según el README suprime la oferta (RGPD 5.1.e; LOPDGDD 32.1). El plazo de 5 años es una decisión de la persona como criterio general de prescripción de acciones personales (CL-01). El perfil se reemplaza en cada ejecución. El CV y la carta adaptados de cada oferta se guardan en `data/applications/<ID de LinkedIn>/` hasta que la persona los borra a mano; un borrador que aun así contenga datos de terceros queda bloqueado 5 años y después se suprime (`docs/dpia.md`). Una ejecución los sustituye solo si la oferta pasa las comprobaciones.
- **Estado de la DPIA:** hecha el 2026-12-02 y revisada el 2026-12-03. Hay una revalidación del 2026-12-04, por el cambio de la recolección, y otra del 2026-12-09, por la adaptación del CV y la carta con el chat de OpenCode, pendientes de revisión por la persona responsable. El historial de revisiones está en `docs/dpia.md`.
