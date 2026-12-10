"""Composición del CV y la carta adaptados a cada oferta de la shortlist.

`build_tailor_applications_service` crea los adaptadores concretos y devuelve
el caso de uso `tailor_applications`, para scripts. `tailor_shortlist_applications`
es la entrada del notebook: valida la configuración de OpenCode antes de leer
los modelos o generar nada y ejecuta el caso de uso con las ofertas de la
shortlist. No lee `.env` ni el entorno: el entorno llega por parámetro.
Los errores conocidos llegan como `DailyShortlistError` con su mensaje;
cualquier otro se sustituye por un texto genérico fijo, sin la causa ni valores
internos.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from job_helper.application.tailor_applications import (
    TailorApplicationsCommand,
    TailoringReport,
    tailor_applications,
)
from job_helper.bootstrap.list_daily_shortlist import DailyShortlistError
from job_helper.domain.shortlist import Shortlist
from job_helper.infrastructure.ai.chat_generator import OpenCodeChatGenerator
from job_helper.infrastructure.ai.semantic_memory import AiSettings, AiSettingsError
from job_helper.infrastructure.storage.application_drafts import (
    FileApplicationDraftStore,
)
from job_helper.infrastructure.storage.template import (
    FileTemplateSource,
    TemplateLoadError,
)
from job_helper.shared.errors import DomainError

_GENERIC_MESSAGE = (
    "No se pudo adaptar el CV y la carta por un error técnico. "
    "Revisa la configuración local y vuelve a intentarlo."
)

_KNOWN_ERRORS: tuple[type[Exception], ...] = (
    AiSettingsError,
    TemplateLoadError,
    DomainError,
)


def build_tailor_applications_service(
    *,
    cv_path: Path,
    cover_letter_path: Path,
    applications_dir: Path,
    ai: AiSettings,
) -> Callable[[TailorApplicationsCommand], TailoringReport]:
    """Devuelve el caso de uso `tailor_applications` listo para ejecutarse.

    `applications_dir` se resuelve a ruta absoluta y es la carpeta donde se
    escribe `<linkedin_id>/cv.md` y `<linkedin_id>/cover-letter.md`.
    """
    return tailor_applications(
        cv=FileTemplateSource(cv_path),
        cover_letter=FileTemplateSource(cover_letter_path),
        generator=OpenCodeChatGenerator(ai),
        store=FileApplicationDraftStore(applications_dir.expanduser().resolve()),
    )


def tailor_shortlist_applications(
    *,
    shortlist: Shortlist,
    environ: Mapping[str, str],
    cv_path: Path,
    cover_letter_path: Path,
    applications_dir: Path,
) -> TailoringReport:
    """Genera el CV y la carta de cada oferta de `shortlist` y devuelve el informe.

    La configuración de OpenCode se valida antes de leer los modelos. Un error
    conocido sale con su mensaje; uno técnico sale con `_GENERIC_MESSAGE`.
    """
    try:
        ai = AiSettings.from_env(environ)
        tailor = build_tailor_applications_service(
            cv_path=cv_path,
            cover_letter_path=cover_letter_path,
            applications_dir=applications_dir,
            ai=ai,
        )
        return tailor(TailorApplicationsCommand(offers=tuple(shortlist.offers)))
    except _KNOWN_ERRORS as error:
        raise DailyShortlistError(str(error)) from error
    except Exception as error:
        raise DailyShortlistError(_GENERIC_MESSAGE) from error
