"""Caso de uso: CV y carta adaptados a cada oferta de la shortlist.

Por cada oferta, en el orden de la shortlist, genera el CV y la carta a partir
de los modelos, quita una valla de código que envuelva el texto, comprueba que
no está vacío, que no trae cifras ni términos fuera de las fuentes de cada
documento (las fijan las reglas del dominio) y que la carta nombra la empresa
y el puesto, y guarda los dos ficheros. Un fallo en una oferta queda en el
informe y el caso sigue con las demás.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from job_helper.application.application_draft_store import (
    ApplicationDraftStore,
    ApplicationDraftStoreError,
)
from job_helper.application.template_source import TemplateSource
from job_helper.application.text_generator import TextGenerationError, TextGenerator
from job_helper.domain.invention_guard import (
    cover_letter_claim_sources,
    cv_claim_sources,
    find_unsupported_claims,
    names_offer,
)
from job_helper.domain.shortlist import ScoredOffer
from job_helper.domain.tailoring_prompt import (
    TailoringPrompt,
    build_cover_letter_prompt,
    build_cv_prompt,
    extract_document,
)
from job_helper.shared.errors import DomainError, domain_error, fail


@dataclass(frozen=True, slots=True)
class TailorApplicationsCommand:
    """Ofertas de la shortlist, en su orden."""

    offers: tuple[ScoredOffer, ...]


@dataclass(frozen=True, slots=True)
class TailoredApplication:
    """Oferta con su CV y su carta escritos."""

    linkedin_id: str
    title: str
    company: str
    cv_path: Path
    cover_letter_path: Path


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
    """Resultado de cada oferta, en el orden de la shortlist."""

    results: tuple[TailoredApplication | TailoringFailure, ...]


class _UnsupportedClaims(Exception):
    def __init__(self, error: DomainError, claims: tuple[str, ...]) -> None:
        super().__init__(error.message)
        self.error = error
        self.claims = claims


def tailor_applications(
    *,
    cv: TemplateSource,
    cover_letter: TemplateSource,
    generator: TextGenerator,
    store: ApplicationDraftStore,
) -> Callable[[TailorApplicationsCommand], TailoringReport]:
    def execute(command: TailorApplicationsCommand) -> TailoringReport:
        if not command.offers:
            return TailoringReport(results=())

        cv_template = cv.load()
        letter_template = cover_letter.load()

        results = tuple(
            _tailor_offer(
                offer,
                cv_template=cv_template,
                letter_template=letter_template,
                generator=generator,
                store=store,
            )
            for offer in command.offers
        )
        return TailoringReport(results=results)

    return execute


def _tailor_offer(
    offer: ScoredOffer,
    *,
    cv_template: str,
    letter_template: str,
    generator: TextGenerator,
    store: ApplicationDraftStore,
) -> TailoredApplication | TailoringFailure:
    try:
        tailored_cv = _generate_checked(
            generator,
            build_cv_prompt(cv=cv_template, offer=offer),
            label="cv.text",
            sources=cv_claim_sources(cv=cv_template),
        )
        tailored_letter = _generate_checked(
            generator,
            build_cover_letter_prompt(
                cover_letter=letter_template, cv=cv_template, offer=offer
            ),
            label="cover_letter.text",
            sources=cover_letter_claim_sources(
                cv=cv_template,
                cover_letter=letter_template,
                company=offer.company,
                title=offer.title,
            ),
        )
        if not names_offer(tailored_letter, company=offer.company, title=offer.title):
            fail("cover_letter.text", "offer_not_named")
        saved = store.save(
            linkedin_id=offer.linkedin_id,
            cv=tailored_cv,
            cover_letter=tailored_letter,
        )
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
        cv_path=saved.cv_path,
        cover_letter_path=saved.cover_letter_path,
    )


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
    offer: ScoredOffer,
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
