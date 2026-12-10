# Aviso

## Autoría

job-helper es una copia (fork) de [venturars/job-helper](https://github.com/venturars/job-helper), el proyecto original de Ventura Rodríguez (cuenta xFNighTMaRe, autor en `pyproject.toml`).

Esta copia, meghanmartin995/job-helper, añade aportaciones de Meghan Martin:

- El salario ofrecido y la antigüedad de la oferta en la shortlist.
- El CV y la carta de presentación adaptados por oferta guardada, con una comprobación contra datos inventados.
- Los estados de revisión de las ofertas y la adaptación del CV y la carta documento a documento.

Cada parte conserva la autoría de quien la escribió. El historial de git es la referencia de quién escribió cada cambio.

El proyecto se distribuye bajo la GNU General Public License v3.0. El texto completo está en [LICENSE](LICENSE).

## Componentes de terceros

job-helper usa estas dependencias directas, declaradas en `pyproject.toml`. La versión es la instalada y la licencia es la que declaran los metadatos de cada paquete. Cada paquete conserva su licencia y sus avisos.

| Paquete | Versión | Licencia declarada |
| --- | --- | --- |
| jupyter | 1.1.1 | BSD |
| langgraph-checkpoint-sqlite | 3.1.3 | MIT |
| mem0ai | 2.2.1 | Apache-2.0 |
| playwright | 1.65.2 | Apache-2.0 |
| pydantic | 2.14.4 | MIT |
| pyyaml | 6.0.4 | MIT |

Dependencias de desarrollo (grupo `dev`):

| Paquete | Versión | Licencia declarada |
| --- | --- | --- |
| import-linter | 2.17 | BSD-2-Clause |
| pytest | 9.2.0 | MIT |
| ruff | 0.17.6 | MIT |

Las dependencias transitivas no se listan; `uv.lock` las fija. Esta tabla recoge lo que declaran los paquetes y no es una auditoría legal de licencias.

## Modelos y servicios externos

job-helper no incluye modelos de IA. Usa estos servicios, cada uno sujeto a sus propias condiciones:

- **API de OpenCode:** genera los embeddings de la memoria Mem0 y, con el modelo de chat de `OPENCODE_CHAT_MODEL`, adapta el CV y la carta de presentación.
- **Qdrant:** guarda los vectores de la memoria. Corre en Docker en la máquina de la persona (`.mem0/docker-compose.yml`) y escucha en `127.0.0.1:6334`.
- **LinkedIn:** las ofertas se leen a través del Chrome de la persona, controlado por CDP. El uso queda sujeto a las condiciones de LinkedIn.

Qué datos recibe cada servicio está en la sección «Datos personales» de [docs/CONSTITUTION.md](docs/CONSTITUTION.md) y en [docs/dpia.md](docs/dpia.md).
