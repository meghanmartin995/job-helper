"""Pruebas de select_shortlist: límite de cinco, umbral, orden estable y sin contacto.

Datos ficticios. Los totales se fijan a mano; la puntuación en sí se prueba en
test_fit_score.py.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from pydantic import ValidationError

from job_helper.domain.criteria import Criteria
from job_helper.domain.fit_score import FitScore
from job_helper.domain.modality import Modality
from job_helper.domain.shortlist import ScoredOffer, Shortlist, select_shortlist

CriteriaFactory = Callable[..., Criteria]


def _fit(total: int) -> FitScore:
    return FitScore(
        stack_fit=total,
        seniority=total,
        modality_and_location=total,
        salary=total,
        company_trust=total,
        company_size=total,
        total=total,
    )


def _scored(linkedin_id: str, total: int) -> ScoredOffer:
    return ScoredOffer(
        linkedin_id=linkedin_id,
        title=f"Oferta {linkedin_id}",
        company="Ejemplo Software S.L.",
        modality=Modality.REMOTE,
        url=f"https://www.linkedin.com/jobs/view/{linkedin_id}",
        location="Madrid",
        company_trust_signals=(),
        company_size=None,
        fit=_fit(total),
    )


def _ids(shortlist_offers: tuple[ScoredOffer, ...]) -> list[str]:
    return [offer.linkedin_id for offer in shortlist_offers]


def test_returns_at_most_five_offers(criteria: CriteriaFactory) -> None:
    scored = [_scored(str(i), 90 - i) for i in range(8)]

    shortlist = select_shortlist(scored, criteria().limits)

    assert len(shortlist.offers) == 5
    assert _ids(shortlist.offers) == ["0", "1", "2", "3", "4"]


def test_returns_all_when_fewer_than_five_pass(criteria: CriteriaFactory) -> None:
    scored = [_scored("a", 95), _scored("b", 80), _scored("c", 10)]

    shortlist = select_shortlist(scored, criteria().limits)

    assert _ids(shortlist.offers) == ["a", "b"]


def test_drops_offers_below_threshold(criteria: CriteriaFactory) -> None:
    limits = criteria().limits  # fit_threshold 70
    scored = [_scored("bajo", 69), _scored("justo", 70), _scored("alto", 71)]

    shortlist = select_shortlist(scored, limits)

    assert _ids(shortlist.offers) == ["alto", "justo"]
    assert all(offer.fit.total >= limits.fit_threshold for offer in shortlist.offers)


def test_empty_when_no_offer_reaches_threshold(criteria: CriteriaFactory) -> None:
    scored = [_scored("a", 69), _scored("b", 0)]

    shortlist = select_shortlist(scored, criteria().limits)

    assert shortlist.offers == ()


def test_orders_from_highest_to_lowest_total(criteria: CriteriaFactory) -> None:
    scored = [_scored("a", 75), _scored("b", 95), _scored("c", 82)]

    shortlist = select_shortlist(scored, criteria().limits)

    assert _ids(shortlist.offers) == ["b", "c", "a"]


def test_ties_keep_document_order(criteria: CriteriaFactory) -> None:
    scored = [
        _scored("primera", 80),
        _scored("segunda", 80),
        _scored("mejor", 90),
        _scored("tercera", 80),
    ]

    shortlist = select_shortlist(scored, criteria().limits)

    assert _ids(shortlist.offers) == ["mejor", "primera", "segunda", "tercera"]


def test_ties_at_the_cut_keep_document_order(criteria: CriteriaFactory) -> None:
    # Seis ofertas con 80: solo caben cinco y se quedan las cinco primeras
    # del documento.
    scored = [_scored(str(i), 80) for i in range(6)]

    shortlist = select_shortlist(scored, criteria().limits)

    assert _ids(shortlist.offers) == ["0", "1", "2", "3", "4"]


def test_scored_offer_has_no_hiring_contact_field() -> None:
    assert "hiring_contact" not in ScoredOffer.model_fields


def test_scored_offer_rejects_hiring_contact(criteria: CriteriaFactory) -> None:
    with pytest.raises(ValidationError):
        ScoredOffer(
            linkedin_id="1",
            title="Desarrollador backend",
            company="Ejemplo Software S.L.",
            modality=Modality.REMOTE,
            url="https://www.linkedin.com/jobs/view/1",
            location="Madrid",
            company_trust_signals=(),
            company_size=None,
            fit=_fit(80),
            hiring_contact="Persona Ficticia",  # type: ignore[call-arg]
        )


def test_each_offer_exposes_six_subscores_total_and_trust_signals(
    criteria: CriteriaFactory,
) -> None:
    # RF-05 y escenario 1: cada oferta de la salida muestra sus seis
    # subpuntuaciones, su total y sus señales de confianza. Valores distintos
    # por campo para que una mezcla de campos no pase desapercibida.
    fit = FitScore(
        stack_fit=91,
        seniority=50,
        modality_and_location=75,
        salary=40,
        company_trust=67,
        company_size=0,
        total=72,
    )
    offer = ScoredOffer(
        linkedin_id="7001",
        title="Oferta ficticia de datos",
        company="Ejemplo Software S.L.",
        modality=Modality.HYBRID,
        url="https://www.linkedin.com/jobs/view/7001",
        location="Madrid",
        company_trust_signals=("verified_page", "employee_count"),
        company_size=(11, 50),
        fit=fit,
    )

    shortlist = select_shortlist([offer], criteria().limits)

    shown = shortlist.offers[0]
    assert shown.fit == fit
    assert shown.fit.model_dump() == {
        "stack_fit": 91,
        "seniority": 50,
        "modality_and_location": 75,
        "salary": 40,
        "company_trust": 67,
        "company_size": 0,
        "total": 72,
    }
    assert shown.company_trust_signals == ("verified_page", "employee_count")


def test_shortlist_output_never_carries_hiring_contact(
    criteria: CriteriaFactory,
) -> None:
    shortlist = select_shortlist([_scored("1", 90)], criteria().limits)

    dumped = shortlist.model_dump()
    assert "hiring_contact" not in dumped
    assert "hiring_contact" not in dumped["offers"][0]


def test_repr_no_muestra_la_descripcion() -> None:
    description = "DESCRIPCION-RECONOCIBLE-7f3a con texto de la oferta"
    offer = _scored("1", 80).model_copy(update={"description": description})
    shortlist = Shortlist(offers=(offer,))

    for text in (repr(offer), str(offer), repr(shortlist), str(shortlist)):
        assert description not in text
        assert "DESCRIPCION-RECONOCIBLE" not in text
    assert "linkedin_id='1'" in repr(offer)
    assert offer.description == description
    assert shortlist.offers[0].description == description
    assert offer == _scored("1", 80).model_copy(update={"description": description})
