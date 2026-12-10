# Cómo contribuir

Esta guía describe cómo se propone, se prepara y se entrega un cambio en job-helper. El objetivo, el alcance y los principios del proyecto están en [docs/CONSTITUTION.md](docs/CONSTITUTION.md); un cambio los respeta.

## Antes de empezar

- Lee [docs/CONSTITUTION.md](docs/CONSTITUTION.md) para saber qué hace el proyecto y qué queda fuera.
- Lee [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) para saber en qué capa va cada pieza y qué fronteras se comprueban.
- Prepara el entorno como indica el [README.md](README.md). `uv sync` instala las dependencias fijadas en `pyproject.toml`.
- Un cambio que amplía el alcance se discute antes en una issue. El código llega después de acordarlo.

## Ramas y pull requests

Cada tarea tiene su issue. La rama de trabajo sale de `staging` y se llama `N-tipo-descripcion`, con el número de la issue, el tipo del cambio y una descripción corta en inglés.

La pull request va de la rama de trabajo a `staging`. Una pull request periódica lleva `staging` a `main`. La persona mantenedora fusiona las dos con merge commit.

Los commits van en inglés y siguen conventional commits, con tipos como `feat`, `fix`, `docs`, `refactor`, `test` o `chore`. La spec, las issues, las pull requests y la documentación van en español.

## Antes de entregar

Ejecuta las cuatro comprobaciones desde la raíz del proyecto. Las cuatro pasan antes de pedir revisión:

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run lint-imports
```

`lint-imports` comprueba los contratos de import-linter de `pyproject.toml`: las capas van de `infrastructure` a `application`, de ahí a `domain` y de ahí a `shared`, sin imports en sentido contrario. Playwright solo se importa en `infrastructure.browser`, PyYAML solo en `infrastructure.storage`, y LangChain y LangGraph solo en `infrastructure.ai`. Los tres adaptadores, `infrastructure.browser`, `infrastructure.ai` e `infrastructure.storage`, no se importan entre sí.

## Qué se espera de un cambio

- Una tarea por pull request, con su issue enlazada.
- Cada archivo nuevo en la capa y la ruta que marca [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- Tests para cada regla de negocio nueva y para cada error esperado.
- La documentación al día: si el cambio altera lo que dice el [README.md](README.md) o un documento de `docs/`, la misma pull request lo corrige.
- Sin librerías nuevas cuando el proyecto ya cubre lo que hacen.

## Datos personales

Los datos reales de la persona usuaria no van a git. `.gitignore` deja fuera `.env`, `profile.md`, `criteria.yaml`, `cv.md`, `cover-letter.md`, las carpetas `data/` y `output/`, y `.job-helper/`, que guarda el perfil de Chrome.

Se versionan los ejemplos: `profile.example.md`, `criteria.example.yaml`, `cv.example.md`, `cover-letter.example.md` y `.env.example`. `.env.example` lleva los nombres de las variables, sin valores secretos; los secretos van en el `.env` local. Un test o un ejemplo usa datos inventados.

Qué datos trata el proyecto, a quién los envía y cuánto tiempo los guarda está en la sección «Datos personales» de [docs/CONSTITUTION.md](docs/CONSTITUTION.md) y en [docs/dpia.md](docs/dpia.md). Un cambio que trate datos nuevos o los envíe a otro servicio actualiza esos dos documentos.

## Reportar un problema

Abre una issue con lo que pasó, lo que esperabas y los pasos para reproducirlo. No pegues tokens, el contenido de tu `.env`, tu perfil, tu CV ni datos de ofertas reales.

## Licencia

job-helper se publica bajo la GNU General Public License v3.0 ([LICENSE](LICENSE)). Al aportar un cambio, aceptas que se publique bajo esa misma licencia.
