# Clasificación según el AI Act

Reglamento (UE) 2024/1689, CELEX 32024R1689. Fecha: 2026-12-01 · Revisión: 2026-12-09.

## Sistema evaluado

- **Descripción:** herramienta local que recoge, filtra y puntúa ofertas de LinkedIn para una persona. La puntuación es determinista: no usa modelos ni azar, y valora ofertas contra el perfil. La memoria semántica (Mem0) usa la API de OpenCode para los embeddings, con `text-embedding-3-small`. Mem0 se llama sin inferencia y el guardado no llama a un modelo de chat. A demanda, el sistema genera el CV o la carta adaptados, documento a documento, para las ofertas guardadas que elige la persona, con un modelo de propósito general, el de `OPENCODE_CHAT_MODEL` (por defecto `opencode-go/hy4-flash`), a través de la API de OpenCode. Es para uso personal de la persona en su búsqueda de empleo: lo generado queda en local como borrador que la persona revisa, y no cambia la puntuación ni el orden de la lista.
- **Rol de la persona responsable:** responsable del despliegue, la persona que configura y ejecuta el proyecto en su Mac. Proveedor: ninguno; el sistema no se comercializa ni se pone en servicio para terceros. `docs/CONSTITUTION.md` declara el rol en el tratamiento de datos (responsable).

## Categoría propuesta

- **Categoría:** riesgo mínimo.
- **Motivo:** La finalidad confirmada es recoger, filtrar y puntuar ofertas según el perfil de la persona usuaria y preparar borradores de su propio CV y su carta; no hay prácticas prohibidas, producto del anexo I ni uso del anexo III. La generación de texto no añade, de forma orientativa, obligaciones de transparencia del art. 50 a la persona, como se explica en la fila Transparencia.
- **Artículos y anexos:** art. 5, art. 6.1 y 6.2, anexos I y III, art. 50; ausencia de coincidencia según el paso 6 de la guía.

## Recorrido de la clasificación

| Paso | Pregunta | Respuesta | Artículo |
| --- | --- | --- | --- |
| 1 | Prácticas prohibidas | No: no hay manipulación, biometría, emociones ni puntuación ciudadana. | art. 5 |
| 2 | Producto del anexo I | No: no es componente de seguridad de un producto armonizado. | art. 6.1, anexo I |
| 3 | Ámbito del anexo III | No: la finalidad es recoger, filtrar y puntuar ofertas según el perfil. La puntuación valora ofertas, no selecciona ni evalúa personas. La adaptación del CV y la carta la usa la propia candidata para preparar su candidatura; no la usa quien contrata para seleccionar o evaluar candidatos (anexo III, punto 4). | art. 6.2, anexo III |
| 4 | Excepciones | No aplica: el paso 3 no dio alto riesgo. | art. 6.3 y 6.4 |
| 5 | Transparencia | Orientativo, no aplica a la persona: el sistema no interactúa con terceros. Genera texto sintético con un modelo de propósito general ajeno; el marcado del art. 50.2 corresponde al proveedor del sistema generativo, y la persona solo lo despliega. Lo generado es un borrador de su propio CV y su carta, que revisa y firma; no es texto publicado para informar al público sobre asuntos de interés público (art. 50.4). | art. 50 |

Al añadir la puntuación se repitieron los pasos 3 y 5; la clasificación no cambia. Al añadir la adaptación del CV y la carta con el modelo de chat se repitieron los pasos 3 y 5; la categoría propuesta sigue siendo riesgo mínimo. Al pasar a generar a demanda sobre las ofertas guardadas que elige la persona, y no sobre cada oferta de la lista, la finalidad no cambia y la categoría propuesta, orientativa, sigue siendo riesgo mínimo. Si la puntuación pasa a valorar personas, o un modelo empieza a decidir sobre ofertas, hay que repetir los pasos 3 y 5, porque la finalidad cambia.

## Obligaciones asociadas

Sin obligaciones específicas del Reglamento más allá de la alfabetización en IA y los códigos de conducta voluntarios. No se afirma que estén resueltas.

## Siguiente revisión

Al cambiar el modelo de chat o el encargado de la API de OpenCode, al añadir un modelo que puntúe o recomiende ofertas, o ante cualquier decisión sobre ofertas o personas.

Documento orientativo: no certifica cumplimiento ni es asesoramiento jurídico.

Fuente: `pyproject.toml`, `README.md`, `docs/CONSTITUTION.md`, `src/job_helper/domain/fit_score.py`, `src/job_helper/infrastructure/ai/semantic_memory.py`, `src/job_helper/infrastructure/ai/chat_generator.py`, `src/job_helper/bootstrap/daily_shortlist.py`; entrevista (2026-12-01).
