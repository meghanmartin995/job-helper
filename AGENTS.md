# job-helper

Guía para trabajar en este repositorio: documentos, comandos de verificación, flujo de trabajo e idioma.

Objetivo, alcance y principios: [docs/CONSTITUTION.md](docs/CONSTITUTION.md).

## Documentos

- [README.md](README.md): qué es, requisitos, comandos y uso local.
- [CONTRIBUTING.md](CONTRIBUTING.md): cómo proponer y entregar un cambio.
- [NOTICE.md](NOTICE.md): autoría, licencia y componentes de terceros.
- [docs/CONSTITUTION.md](docs/CONSTITUTION.md): objetivo, alcance, principios y datos personales.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): capas, módulos, fronteras, errores y verificación.
- [docs/ai-act.md](docs/ai-act.md): clasificación orientativa del AI Act.
- [docs/dpia.md](docs/dpia.md): evaluación de impacto en protección de datos.
- [docs/security.md](docs/security.md): modelo de amenazas.
- [docs/system-card.md](docs/system-card.md): ficha del sistema.

## Comandos

- `uv sync`
- `uv run pytest`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run lint-imports`

## Cómo se trabaja

Simple mode. Rama base `staging`. Una tarea cada vez en `staging`. PR `staging` → `main` sin draft; la persona fusiona con merge commit. Commits en inglés, conventional commits. Spec, issue, PR y documentación en español. Verificación completa antes de entregar: `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, `uv run lint-imports`.

## Idioma

Documentación en español. Commits en inglés. Respuestas en español. Prosa declarativa y concreta.
