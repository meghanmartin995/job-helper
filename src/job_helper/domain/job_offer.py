"""Oferta de empleo publicada en LinkedIn."""

from __future__ import annotations

from typing import Literal

from job_helper.domain.modality import Modality
from job_helper.domain.model import DomainModel

CompanyTrustSignal = Literal[
    "verified_page",
    "employee_count",
    "company_age",
    "recruitment_agency_or_consultancy",
    "repost",
]


class AnnualSalary(DomainModel):
    minimum: int | None
    maximum: int | None

    def label(self) -> str:
        """Texto para mostrar: «40.000–50.000 €/año» o «45.000 €/año»."""
        low, high = self.minimum, self.maximum
        if low is not None and high is not None and low != high:
            return f"{_euros(low)}–{_euros(high)} €/año"
        value = high if high is not None else low
        return f"{_euros(value)} €/año" if value is not None else "no publicado"


def _euros(value: int) -> str:
    return f"{value:,}".replace(",", ".")


class JobOffer(DomainModel):
    linkedin_id: str
    title: str
    company: str
    modality: Modality
    url: str
    location: str | None = None
    description: str | None = None
    hiring_contact: str | None = None
    salary: AnnualSalary | None = None
    seniority: str | None = None
    contract_type: str | None = None
    sector: str | None = None
    company_trust_signals: tuple[CompanyTrustSignal, ...] = ()
    company_size: tuple[int, int] | None = None
    posted_ago: str | None = None
