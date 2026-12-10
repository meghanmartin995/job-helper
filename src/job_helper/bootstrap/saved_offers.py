"""Entradas del notebook para las ofertas guardadas: listar, marcar y adaptar.

Cada entrada valida los ajustes de OpenCode con `AiSettings.from_env` antes de
leer nada, crea los adaptadores concretos y ejecuta su caso de uso. No lee
`.env` ni el entorno: el entorno llega por parámetro. Los errores conocidos
salen como `DailyShortlistError` con su mensaje; cualquier otro, con un texto
genérico fijo de la entrada, sin la causa ni valores internos.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from job_helper.application.list_saved_offers import (
    ListSavedOffersCommand,
    SavedOffersOverview,
)
from job_helper.application.list_saved_offers import (
    list_saved_offers as list_saved_offers_case,
)
from job_helper.application.mark_saved_offers import (
    MarkedOffers,
    MarkSavedOffersCommand,
    mark_saved_offers,
)
from job_helper.application.tailor_applications import (
    TailorApplicationsCommand,
    TailoringReport,
)
from job_helper.bootstrap.list_daily_shortlist import DailyShortlistError
from job_helper.bootstrap.tailor_applications import build_tailor_applications_service
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.offer_state import OfferState
from job_helper.infrastructure.ai.offer_state import SqliteOfferStateStore
from job_helper.infrastructure.ai.semantic_memory import (
    MEM0_HISTORY_FILE,
    AiSettings,
    AiSettingsError,
    Mem0SemanticMemory,
    build_mem0_memory,
)
from job_helper.infrastructure.storage.application_drafts import (
    FileApplicationDraftStore,
)
from job_helper.infrastructure.storage.template import TemplateLoadError
from job_helper.shared.errors import DomainError

_LIST_MESSAGE = (
    "No se pudieron listar las ofertas guardadas por un error técnico. "
    "Comprueba el .env y que Qdrant está en marcha, y vuelve a intentarlo."
)
_MARK_MESSAGE = (
    "No se pudieron marcar las ofertas por un error técnico. "
    "Comprueba el .env y que Qdrant está en marcha, y vuelve a intentarlo."
)
_CV_MESSAGE = (
    "No se pudo adaptar el CV por un error técnico. "
    "Comprueba el .env y que Qdrant está en marcha, y vuelve a intentarlo."
)
_COVER_LETTER_MESSAGE = (
    "No se pudo adaptar la carta por un error técnico. "
    "Comprueba el .env y que Qdrant está en marcha, y vuelve a intentarlo."
)

_KNOWN_ERRORS: tuple[type[Exception], ...] = (
    AiSettingsError,
    TemplateLoadError,
    DomainError,
)

_STATE_FILE = "offer-state.sqlite"
_APPLICATIONS_DIR = "applications"

_Result = TypeVar("_Result")


def list_saved_offers(
    *,
    environ: Mapping[str, str],
    data_dir: Path,
) -> SavedOffersOverview:
    """Devuelve las ofertas guardadas en sus tres grupos."""

    def run() -> SavedOffersOverview:
        ai = AiSettings.from_env(environ)
        root = _resolve(data_dir)
        states = SqliteOfferStateStore(root / _STATE_FILE)
        try:
            execute = list_saved_offers_case(
                offers=_saved_offer_memory(ai, root),
                states=states,
                drafts=FileApplicationDraftStore(root / _APPLICATIONS_DIR),
                clock=_utc_now,
            )
            return execute(ListSavedOffersCommand())
        finally:
            states.close()

    return _deliver(run, _LIST_MESSAGE)


def mark_offers_seen(
    *,
    linkedin_ids: Sequence[str],
    environ: Mapping[str, str],
    data_dir: Path,
) -> MarkedOffers:
    """Marca como vistas (`revisado`) las ofertas guardadas de `linkedin_ids`."""
    return _mark(linkedin_ids, OfferState.REVISADO, environ=environ, data_dir=data_dir)


def mark_offers_discarded(
    *,
    linkedin_ids: Sequence[str],
    environ: Mapping[str, str],
    data_dir: Path,
) -> MarkedOffers:
    """Marca como descartadas (`rechazado`) las ofertas guardadas de `linkedin_ids`."""
    return _mark(linkedin_ids, OfferState.RECHAZADO, environ=environ, data_dir=data_dir)


def tailor_saved_cvs(
    *,
    linkedin_ids: Sequence[str],
    environ: Mapping[str, str],
    data_dir: Path,
    cv_path: Path,
) -> TailoringReport:
    """Genera solo el CV de cada oferta guardada de `linkedin_ids`.

    La ruta de la carta se fija junto a `cv_path`, pero el caso de uso no la
    lee para el CV, así que no hace falta que exista.
    """

    def run() -> TailoringReport:
        ai = AiSettings.from_env(environ)
        tailor = build_tailor_applications_service(
            cv_path=cv_path,
            cover_letter_path=cv_path.parent / "cover-letter.md",
            data_dir=data_dir,
            ai=ai,
        )
        return tailor(
            TailorApplicationsCommand(
                linkedin_ids=tuple(linkedin_ids),
                document=ApplicationDocument.CV,
            )
        )

    return _deliver(run, _CV_MESSAGE)


def tailor_saved_cover_letters(
    *,
    linkedin_ids: Sequence[str],
    environ: Mapping[str, str],
    data_dir: Path,
    cv_path: Path,
    cover_letter_path: Path,
) -> TailoringReport:
    """Genera solo la carta de cada oferta guardada de `linkedin_ids`."""

    def run() -> TailoringReport:
        ai = AiSettings.from_env(environ)
        tailor = build_tailor_applications_service(
            cv_path=cv_path,
            cover_letter_path=cover_letter_path,
            data_dir=data_dir,
            ai=ai,
        )
        return tailor(
            TailorApplicationsCommand(
                linkedin_ids=tuple(linkedin_ids),
                document=ApplicationDocument.COVER_LETTER,
            )
        )

    return _deliver(run, _COVER_LETTER_MESSAGE)


def _mark(
    linkedin_ids: Sequence[str],
    state: OfferState,
    *,
    environ: Mapping[str, str],
    data_dir: Path,
) -> MarkedOffers:
    def run() -> MarkedOffers:
        ai = AiSettings.from_env(environ)
        root = _resolve(data_dir)
        states = SqliteOfferStateStore(root / _STATE_FILE)
        try:
            execute = mark_saved_offers(
                offers=_saved_offer_memory(ai, root),
                states=states,
                clock=_utc_now,
            )
            return execute(
                MarkSavedOffersCommand(linkedin_ids=tuple(linkedin_ids), state=state)
            )
        finally:
            states.close()

    return _deliver(run, _MARK_MESSAGE)


def _deliver(run: Callable[[], _Result], generic_message: str) -> _Result:
    try:
        return run()
    except _KNOWN_ERRORS as error:
        raise DailyShortlistError(str(error)) from error
    except Exception as error:
        raise DailyShortlistError(generic_message) from error


def _saved_offer_memory(ai: AiSettings, root: Path) -> Mem0SemanticMemory:
    return Mem0SemanticMemory(
        build_mem0_memory(ai, data_dir=root),
        history_db_path=root / MEM0_HISTORY_FILE,
    )


def _resolve(data_dir: Path) -> Path:
    return data_dir.expanduser().resolve()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)
