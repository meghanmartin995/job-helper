# Arquitectura

Estas rutas son la única referencia para ubicar archivos. Objetivo, alcance y principios: [docs/CONSTITUTION.md](CONSTITUTION.md).

job-helper es un paquete Python (`src/job_helper/`) gestionado con uv. Tiene un solo módulo, `job_helper`, y se organiza solo por capa.

## Capas y rutas

| Capa | Ruta | Qué va aquí |
| --- | --- | --- |
| Presentación | `notebooks/` | Celdas delgadas: validan la entrada, llaman a un caso de uso a través de `job_helper.bootstrap` y muestran el resultado o un mensaje sin detalles internos. No importan dominio ni infraestructura. |
| Aplicación | `src/job_helper/application/` | Casos de uso, un caso por archivo, y puertos, un puerto por archivo. |
| Dominio | `src/job_helper/domain/` | Modelos y reglas puras. No hacen entrada ni salida. |
| Infraestructura | `src/job_helper/infrastructure/` | Adaptadores de cada tecnología, en tres subpaquetes: `browser/` (Playwright), `ai/` (LangChain, LangGraph, Mem0 y la API de OpenCode: embeddings y modelo de chat) y `storage/` (PyYAML, plantillas locales y ficheros en `data/`, como los borradores de `data/applications/`). |
| Shared | `src/job_helper/shared/` | Catálogo y fábrica de errores de dominio en `errors.py`. La raíz del proyecto, `PROJECT_ROOT`, en `project_paths.py`. No importa las otras capas. |
| Composición | `src/job_helper/bootstrap/` | Único sitio donde se crean las dependencias concretas. Recibe la configuración por parámetro y no lee `.env` ni el entorno. |
| Pruebas | `tests/` | Espejan las capas: `tests/domain/`, `tests/application/`, `tests/infrastructure/` y `tests/shared/`, más las pruebas de paquete, bootstrap y fronteras en la raíz de `tests/`. No usan red ni servicios reales. |

Fuera de las capas, en la raíz: las plantillas `profile.example.md`, `criteria.example.yaml`, `cv.example.md` y `cover-letter.example.md`, con datos ficticios (`profile.md`, `criteria.yaml`, `cv.md` y `cover-letter.md` no se versionan), y las herramientas locales (`.langfuse/`, `.mem0/`, `.docs-rag/`, `.opencode/`, `.agents/`, `apm_modules/`, `.env` y `.delivery-workflow.yml`). No son código del proyecto.

## Ubicar un archivo nuevo

1. Elige la capa por lo que hace el archivo: una regla de negocio pura va al dominio; un caso de uso o un puerto, a la aplicación; un adaptador, a su subpaquete de `infrastructure/`; el cableado, a `bootstrap`.
2. Comprueba que el import no rompe ningún contrato de la sección de fronteras.
3. Nombra el archivo en `snake_case.py`, según PEP 8.
4. Nombra los casos de uso y las funciones con el verbo y el sustantivo del negocio, como `build_daily_shortlist` o `exclude_offer`. El verbo de lectura de la configuración local es `load`: se carga, no se consulta.

## Dependencias permitidas

- Una capa puede importar de una inferior, nunca de una superior. El orden de más alta a más baja es `infrastructure`, `application`, `domain` y `shared`.
- El dominio usa la biblioteca estándar, `job_helper.domain`, `job_helper.shared` y pydantic. Sus modelos heredan `DomainModel` de `src/job_helper/domain/model.py`, con `frozen=True` y `extra="forbid"`.
- `shared` usa la biblioteca estándar y pydantic.
- `human_pacer` usa el `random` global, una excepción documentada: los tests fijan la semilla.
- Los adaptadores de Playwright se confinan en `browser/`. `linkedin_jobs.py` no importa Playwright: tipa la página como `Any` y la recibe por parámetro.

## Casos de uso

Cada caso de uso es una función fábrica (R-PAR-08). Recibe sus puertos por parámetro y devuelve la función que ejecuta el caso con su comando:

```python
def build_daily_shortlist(*, profile: ProfileSource, offers: OfferSource, ...):
    def execute(command: BuildDailyShortlistCommand) -> Shortlist: ...

    return execute
```

## Verificación de fronteras

- Herramienta: import-linter, dependencia de desarrollo, configurada en `[tool.importlinter]` de `pyproject.toml`.
- Comando: `uv run lint-imports`. Sin esa sección, el comando termina con código 1.
- Configuración: `root_package = "job_helper"` e `include_external_packages = true`.
- Contratos en `pyproject.toml`:
  1. «Capas de job_helper» (`layers`): `infrastructure`, `application`, `domain` y `shared`, de más alta a más baja.
  2. «Independencia de adaptadores de infraestructura» (`independence`): `browser`, `ai` y `storage` no se importan entre sí.
  3. «Sin LangChain ni LangGraph fuera de ai» (`forbidden`): `domain`, `application`, `browser`, `storage` y `shared`.
  4. «Sin Playwright fuera de browser» (`forbidden`): `domain`, `application`, `ai`, `storage` y `shared`.
  5. «Sin PyYAML fuera de storage» (`forbidden`): `domain`, `application`, `browser`, `ai` y `shared`.
- `job_helper.bootstrap` no figura como origen en ningún contrato.
- El notebook no es un paquete Python: import-linter no lo analiza, y sus imports se revisan a mano. Ruff sí revisa y formatea el notebook.
- No hay integración continua: las fronteras se comprueban en local.

## Errores

- Los errores se entregan como excepciones, la forma natural de Python.
- Los errores de dominio se nombran en el catálogo de `src/job_helper/shared/errors.py`. `Kind` tiene solo `VALIDATION`, `NOT_FOUND` y `CONFLICT`.
- Los errores técnicos viven en la capa que los produce, conservan la causa en `__cause__` cuando hay excepción de origen y no incluyen la clave de la API, el texto del perfil, la descripción de una oferta, el texto del CV o de la carta, la cookie ni detalles internos. Excepción: la memoria semántica relanza sus errores con `from None`, sin causa encadenada, para que la traza no exponga la clave (RNF-02).
- Los errores de la aplicación del freno de ejecuciones, `RunBlockedError` y `RiskDetectedError`, no entran en el catálogo.
- Los errores técnicos de los puertos de la adaptación, `TextGenerationError` y `ApplicationDraftStoreError`, viven en la aplicación junto a su puerto y no entran en el catálogo; `TemplateLoadError` vive en `infrastructure/storage/template.py`. El caso de uso `tailor_applications` genera un solo documento, CV o carta, para las ofertas guardadas cuyos IDs recibe, y convierte en fallo de esa oferta un error de dominio, `TextGenerationError` o `ApplicationDraftStoreError`, y sigue con las demás.
- `DailyShortlistError`, de la composición `job_helper.bootstrap`, tampoco entra en el catálogo. Lleva `message`, un texto seguro para mostrar, y es el único error que ve el notebook. También entrega los errores de `list_saved_offers`, `mark_offers_seen`, `mark_offers_discarded`, `tailor_saved_cvs` y `tailor_saved_cover_letters`.
- El notebook muestra el `message` de `DailyShortlistError`: el mensaje de un error de dominio o del freno, o un texto genérico si el error es técnico. No imprime trazas ni la causa de un error técnico.

## Decisiones vigentes

- LangChain y LangGraph solo se importan en `src/job_helper/infrastructure/ai/`.
- Las fronteras se comprueban en local con `uv run lint-imports`, sin integración continua.
- El dominio usa pydantic para sus modelos, sin entrada ni salida y sin Playwright, LangChain, LangGraph ni Jupyter.
- El catálogo de errores vive en `shared`, y `shared` no importa otras capas.
- `job_helper.bootstrap` ofrece dos entradas: `list_daily_shortlist`, para el notebook, y `build_daily_shortlist_service`, para scripts.
- Para las ofertas guardadas, `job_helper.bootstrap` ofrece además, para el notebook, `list_saved_offers`, `mark_offers_seen`, `mark_offers_discarded`, `tailor_saved_cvs` y `tailor_saved_cover_letters`, en `bootstrap/saved_offers.py`, y, para scripts, `build_tailor_applications_service`, que recibe las rutas de los dos modelos, `data_dir` y los ajustes de la API.
- `list_daily_shortlist` conecta con el Chrome que la persona abrió con el script `infrastructure/browser/open_chrome`, por `infrastructure/browser/chrome_session`, que lee el puerto de `data/chrome-port`. No abre Chrome. Al terminar, `close()` corta la conexión y no termina Chrome. Ante `RiskDetectedError`, `_run_with_chrome` llama a `keep_open()` en lugar de `close()`: Chrome queda abierto en la página de riesgo hasta que la persona lo cierra. `open_chrome` no importa Playwright. `list_daily_shortlist` no lo importa directamente: `chrome_session` lo carga al importarse.
- Las rutas por defecto del navegador, el perfil `.job-helper/chrome-profile` y el fichero `data/chrome-port`, cuelgan de `PROJECT_ROOT` (`shared/project_paths.py`), calculada desde la ubicación del fichero, y no del directorio de trabajo. `open_chrome` y `chrome_session` usan las mismas rutas.
- `build_daily_shortlist_service` recibe la página ya abierta. `list_daily_shortlist` la obtiene de `chrome_session`.
- Ambas entradas importan `infrastructure/ai`, `infrastructure/storage` y `infrastructure/browser/linkedin_jobs`.
