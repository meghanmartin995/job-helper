"""Caso de uso: CV o carta adaptados a cada oferta guardada que pide la persona.

Recibe una lista de IDs y un documento, CV o carta, y genera solo ese documento
para cada ID que es una oferta guardada, en el orden de la lista y sin repetir
IDs. Los IDs que no son ofertas guardadas van aparte en el informe. Por cada
oferta quita una valla de código que envuelva el texto, comprueba que no está
vacío, que no trae cifras ni términos fuera de las fuentes de ese documento
(las fijan las reglas del dominio) y, en la carta, que nombra la empresa y el
puesto, y guarda solo el fichero de ese documento. Un fallo en una oferta queda
en el informe y el caso sigue con las demás.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from job_helper.application.application_draft_store import (
    ApplicationDraftStore,
    ApplicationDraftStoreError,
)
from job_helper.application.saved_offer_source import SavedOffer, SavedOfferSource
from job_helper.application.template_source import TemplateSource
from job_helper.application.text_generator import TextGenerationError, TextGenerator
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.invention_guard import (
    cover_letter_claim_sources,
    cv_claim_sources,
    find_unsupported_claims,
    names_offer,
)
from job_helper.domain.offer_retention import block_from_cutoff
from job_helper.domain.tailoring_prompt import (
    TailoringPrompt,
    build_cover_letter_prompt,
    build_cv_prompt,
    extract_document,
)
from job_helper.shared.errors import DomainError, domain_error, fail


@dataclass(frozen=True, slots=True)
class TailorApplicationsCommand:
    """IDs de las ofertas, en el orden pedido, y el documento que se genera."""

    linkedin_ids: tuple[str, ...]
    document: ApplicationDocument


@dataclass(frozen=True, slots=True)
class TailoredApplication:
    """Oferta con el documento pedido escrito en `path`."""

    linkedin_id: str
    title: str
    company: str
    document: ApplicationDocument
    path: Path


@dataclass(frozen=True, slots=True)
class TailoringFailure:
    """Oferta que falló. `message` es seguro para mostrar.

    `unsupported` trae las cifras y los términos que señaló la guarda.
    """

    linkedin_id: str
    title: str
    company: str
    message: str
    unsupported: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TailoringReport:
    """Resultado de cada oferta guardada, en el orden pedido, y los IDs no guardados."""

    results: tuple[TailoredApplication | TailoringFailure, ...]
    unknown_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Templates:
    cv: str
    cover_letter: str | None


class _UnsupportedClaims(Exception):
    def __init__(self, error: DomainError, claims: tuple[str, ...]) -> None:
        super().__init__(error.message)
        self.error = error
        self.claims = claims


def tailor_applications(
    *,
    offers: SavedOfferSource,
    cv: TemplateSource,
    cover_letter: TemplateSource,
    generator: TextGenerator,
    store: ApplicationDraftStore,
    clock: Callable[[], datetime],
) -> Callable[[TailorApplicationsCommand], TailoringReport]:
    def execute(command: TailorApplicationsCommand) -> TailoringReport:
        requested = tuple(dict.fromkeys(command.linkedin_ids))
        if not requested:
            return TailoringReport(results=())

        saved = {
            offer.linkedin_id: offer
            for offer in offers.load_saved_offers(
                saved_since=block_from_cutoff(clock())
            )
        }
        selected = tuple(saved[i] for i in requested if i in saved)
        unknown_ids = tuple(i for i in requested if i not in saved)
        if not selected:
            return TailoringReport(results=(), unknown_ids=unknown_ids)

        templates = _load_templates(command.document, cv=cv, cover_letter=cover_letter)
        results = tuple(
            _tailor_offer(
                offer,
                document=command.document,
                templates=templates,
                generator=generator,
                store=store,
            )
            for offer in selected
        )
        return TailoringReport(results=results, unknown_ids=unknown_ids)

    return execute


def _load_templates(
    document: ApplicationDocument,
    *,
    cv: TemplateSource,
    cover_letter: TemplateSource,
) -> _Templates:
    if document is ApplicationDocument.CV:
        return _Templates(cv=cv.load(), cover_letter=None)
    letter_template = cover_letter.load()
    return _Templates(cv=cv.load(), cover_letter=letter_template)


def _tailor_offer(
    offer: SavedOffer,
    *,
    document: ApplicationDocument,
    templates: _Templates,
    generator: TextGenerator,
    store: ApplicationDraftStore,
) -> TailoredApplication | TailoringFailure:
    try:
        text = _generate_document(offer, document, templates, generator)
        path = store.save(linkedin_id=offer.linkedin_id, document=document, text=text)
    except _UnsupportedClaims as error:
        return _failure(offer, error.error.message, error.claims)
    except DomainError as error:
        return _failure(offer, error.message)
    except (TextGenerationError, ApplicationDraftStoreError) as error:
        return _failure(offer, error.message)

    return TailoredApplication(
        linkedin_id=offer.linkedin_id,
        title=offer.title,
        company=offer.company,
        document=document,
        path=path,
    )


def _generate_document(
    offer: SavedOffer,
    document: ApplicationDocument,
    templates: _Templates,
    generator: TextGenerator,
) -> str:
    if document is ApplicationDocument.CV or templates.cover_letter is None:
        return _generate_checked(
            generator,
            build_cv_prompt(
                cv=templates.cv,
                title=offer.title,
                company=offer.company,
                description=offer.description,
            ),
            label="cv.text",
            sources=cv_claim_sources(cv=templates.cv),
        )

    letter = _generate_checked(
        generator,
        build_cover_letter_prompt(
            cover_letter=templates.cover_letter,
            cv=templates.cv,
            title=offer.title,
            company=offer.company,
            description=offer.description,
        ),
        label="cover_letter.text",
        sources=cover_letter_claim_sources(
            cv=templates.cv,
            cover_letter=templates.cover_letter,
            company=offer.company,
            title=offer.title,
        ),
    )
    if not names_offer(letter, company=offer.company, title=offer.title):
        fail("cover_letter.text", "offer_not_named")
    return letter


def _generate_checked(
    generator: TextGenerator,
    prompt: TailoringPrompt,
    *,
    label: str,
    sources: tuple[str, ...],
) -> str:
    text = extract_document(generator.generate(prompt))
    if not text:
        fail(label, "empty_text")
    claims = find_unsupported_claims(text, sources=sources)
    if claims:
        raise _UnsupportedClaims(domain_error(label, "unsupported_claims"), claims)
    return text


def _failure(
    offer: SavedOffer,
    message: str,
    unsupported: tuple[str, ...] = (),
) -> TailoringFailure:
    return TailoringFailure(
        linkedin_id=offer.linkedin_id,
        title=offer.title,
        company=offer.company,
        message=message,
        unsupported=unsupported,
    )
