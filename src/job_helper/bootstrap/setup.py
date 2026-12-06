"""Configuración desde el formulario de la página web.

`save_setup` convierte unas pocas respuestas (puesto, dónde, modalidad, nivel,
salario y tecnologías) en `profile.md` y `criteria.yaml`, con valores por
defecto para todo lo demás. Guarda las respuestas en `data/setup.json` para
volver a rellenar el formulario. Los errores salen como `DailyShortlistError`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from job_helper.bootstrap.list_daily_shortlist import DailyShortlistError
from job_helper.infrastructure.storage.criteria import CriteriaLoadError, save_criteria

LOCATIONS: Final = (
    "Madrid",
    "Madrid y alrededores",
    "España",
    "Unión Europea",
    "Polonia",
)
MODALITIES: Final = ("remote", "hybrid", "onsite")
SENIORITIES: Final = ("junior", "mid", "senior")
SETUP_FILE: Final = "setup.json"

_TRUST_SIGNALS: Final = [
    "verified_page",
    "employee_count",
    "company_age",
    "recruitment_agency_or_consultancy",
    "repost",
]


def _text(answers: Mapping[str, Any], key: str) -> str:
    value = answers.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def clean_answers(answers: Mapping[str, Any]) -> dict[str, Any]:
    """Valida las respuestas y devuelve una copia limpia."""
    role = _text(answers, "role")
    location = _text(answers, "location")
    modality = _text(answers, "modality")
    seniority = _text(answers, "seniority")
    skills = _text(answers, "skills")
    if not role:
        raise DailyShortlistError("Escribe el puesto que buscas.")
    if location not in LOCATIONS:
        raise DailyShortlistError("Elige dónde buscar.")
    if modality not in MODALITIES:
        raise DailyShortlistError("Elige la modalidad.")
    if seniority not in SENIORITIES:
        raise DailyShortlistError("Elige tu nivel.")
    try:
        salary = int(str(answers.get("salary", "")).replace(".", "").strip())
    except ValueError:
        raise DailyShortlistError("El salario debe ser un número.") from None
    if not 0 <= salary <= 1_000_000:
        raise DailyShortlistError("El salario debe ser un número.")
    if not skills:
        raise DailyShortlistError("Escribe al menos una tecnología que domines.")
    return {
        "role": role,
        "location": location,
        "modality": modality,
        "seniority": seniority,
        "salary": salary,
        "skills": skills,
        "learning": _text(answers, "learning"),
    }


def criteria_document(answers: Mapping[str, Any]) -> dict[str, Any]:
    """El `criteria.yaml` que sale de las respuestas ya limpias."""
    salary = answers["salary"]
    return {
        "searches": [
            {
                "roles": [answers["role"]],
                "locations": [answers["location"]],
                "modality": answers["modality"],
                "posted_within": "r604800",
            }
        ],
        "limits": {
            "max_searches": 3,
            "max_offers_opened": 30,
            "max_profiles_visited": 3,
            "fit_threshold": 60,
        },
        "preferences": {
            "locations": [answers["location"]],
            "salary": {
                "minimum": salary,
                "desired": round(salary * 1.2, -3),
            },
            "modality": answers["modality"],
            "desired_seniority": answers["seniority"],
            "company_size": [
                {"minimum": 1, "maximum": 50},
                {"minimum": 51, "maximum": 1000},
                {"minimum": 1001, "maximum": 1000000},
            ],
            "company_trust_signals": list(_TRUST_SIGNALS),
        },
        "exclusions": {
            "title_words": ["prácticas"],
            "description_words": [],
            "technologies": [],
            "required_languages": [],
            "seniority": [],
            "companies": [],
            "sectors": [],
            "contract_types": [],
        },
        "rubric": {
            "stack_fit": 30,
            "seniority": 15,
            "modality_and_location": 15,
            "salary": 15,
            "company_trust": 15,
            "company_size": 10,
        },
        "rules": {
            "missing_salary_does_not_penalize": True,
            "company_trust_signals": list(_TRUST_SIGNALS),
        },
        "accepted_languages": ["español", "inglés"],
    }


def profile_text(answers: Mapping[str, Any]) -> str:
    """El `profile.md` que sale de las respuestas ya limpias."""
    learning = answers["learning"] or ""
    return (
        "## Qué busco\n\n"
        f"{answers['role']}.\n\n"
        "## Stack\n\n"
        "### Dominado\n\n"
        f"{answers['skills']}\n\n"
        "### En aprendizaje\n\n"
        f"{learning}\n"
    )


def save_setup(*, root: Path, answers: Mapping[str, Any]) -> dict[str, Any]:
    """Valida y escribe `criteria.yaml`, `profile.md` y `data/setup.json`."""
    clean = clean_answers(answers)
    try:
        save_criteria(criteria_document(clean), root / "criteria.yaml")
    except CriteriaLoadError as error:
        raise DailyShortlistError(str(error)) from error
    (root / "profile.md").write_text(profile_text(clean), encoding="utf-8")
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / SETUP_FILE).write_text(
        json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return clean


def load_setup(*, root: Path) -> dict[str, Any] | None:
    """Devuelve las respuestas guardadas, o `None` si no hay."""
    try:
        data = json.loads((root / "data" / SETUP_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
