"""Pruebas de los prompts de adaptación y de extract_document (escenarios 7 y 9)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from job_helper.domain.fit_score import FitScore
from job_helper.domain.job_offer import AnnualSalary
from job_helper.domain.modality import Modality
from job_helper.domain.shortlist import ScoredOffer
from job_helper.domain.tailoring_prompt import (
    NO_THIRD_PARTIES_RULE,
    TailoringPrompt,
    build_cover_letter_prompt,
    build_cv_prompt,
    extract_document,
)

_CV = "# Ada Martín\n\n## Experiencia\n\n- APIs HTTP con Python."
_LETTER = "Hola, equipo de [Empresa]:\n\nOs escribo por el puesto de [Puesto]."
_ID = "4099887766"
_URL = f"https://www.linkedin.com/jobs/view/{_ID}"
_LOCATION = "Villaficticia del Río"


def _offer(description: str | None = "Buscamos backend con Python.") -> ScoredOffer:
    return ScoredOffer(
        linkedin_id=_ID,
        title="Desarrolladora backend",
        company="Acme Cloud S.L.",
        modality=Modality.REMOTE,
        url=_URL,
        location=_LOCATION,
        company_trust_signals=("verified_page",),
        company_size=(11, 50),
        fit=FitScore(
            stack_fit=27,
            seniority=13,
            modality_and_location=14,
            salary=11,
            company_trust=12,
            company_size=9,
            total=86,
        ),
        salary=AnnualSalary(minimum=41234, maximum=53456),
        posted_ago="hace 3 días",
        description=description,
    )


def _prompts(offer: ScoredOffer) -> tuple[TailoringPrompt, TailoringPrompt]:
    return (
        build_cv_prompt(cv=_CV, offer=offer),
        build_cover_letter_prompt(cover_letter=_LETTER, cv=_CV, offer=offer),
    )


def test_prompts_solo_llevan_campos_necesarios() -> None:
    offer = _offer()
    cv_prompt, letter_prompt = _prompts(offer)

    for prompt in (cv_prompt, letter_prompt):
        whole = prompt.instructions + prompt.content
        assert offer.title in prompt.content
        assert offer.company in prompt.content
        assert "Buscamos backend con Python." in prompt.content
        assert _CV in prompt.content
        for forbidden in (_ID, _URL, "linkedin", _LOCATION, "41234", "53456", "86"):
            assert forbidden not in whole
        assert "hace 3 días" not in whole
    assert _LETTER in letter_prompt.content
    assert _LETTER not in cv_prompt.content


def test_instrucciones_piden_no_inventar_y_conservar_el_formato() -> None:
    cv_prompt, letter_prompt = _prompts(_offer())

    for prompt in (cv_prompt, letter_prompt):
        instructions = prompt.instructions.lower()
        for word in (
            "reordena",
            "reformula",
            "experiencia",
            "cargos",
            "cifras",
            "fechas",
            "tecnologías",
            "idioma",
            "markdown",
        ):
            assert word in instructions
    letter_instructions = letter_prompt.instructions.lower()
    assert "empresa" in letter_instructions
    assert "título exacto" in letter_instructions


@pytest.mark.parametrize("description", [None, "", "   "])
def test_oferta_sin_descripcion_lo_indica(description: str | None) -> None:
    cv_prompt, letter_prompt = _prompts(_offer(description))

    for prompt in (cv_prompt, letter_prompt):
        assert "no tiene descripción" in prompt.content


def test_prompt_es_inmutable() -> None:
    prompt, _ = _prompts(_offer())

    with pytest.raises(ValidationError):
        prompt.content = "otro"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  # CV\n\nTexto.  \n", "# CV\n\nTexto."),
        ("```markdown\n# CV\n\nTexto.\n```", "# CV\n\nTexto."),
        ("```\n# CV\n```", "# CV"),
        ("\n```md\n# CV\n```\n\n", "# CV"),
        ("# CV\n\n```python\nprint()\n```\n", "# CV\n\n```python\nprint()\n```"),
    ],
)
def test_extract_document_quita_la_valla(raw: str, expected: str) -> None:
    assert extract_document(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", "   \n", "```\n```", "```markdown\n\n```", "``````"]
)
def test_extract_document_vacio_o_valla_vacia(raw: str) -> None:
    assert extract_document(raw) == ""


def test_repr_no_muestra_el_contenido() -> None:
    content = "CONTENIDO-RECONOCIBLE-9c1e con el CV y la carta"
    prompt = TailoringPrompt(instructions="Adapta el CV.", content=content)

    for text in (repr(prompt), str(prompt)):
        assert content not in text
        assert "CONTENIDO-RECONOCIBLE" not in text
        assert "Adapta el CV." in text
    assert prompt.content == content

    for built in _prompts(_offer("DESCRIPCION-RECONOCIBLE-2b8d")):
        assert "DESCRIPCION-RECONOCIBLE" in built.content
        assert "DESCRIPCION-RECONOCIBLE" not in repr(built)
        assert _CV not in repr(built)


def test_instrucciones_incluyen_la_regla_de_terceros() -> None:
    assert NO_THIRD_PARTIES_RULE.strip()

    for description in ("Contacto: Lucía Ficticia, reclutadora.", None):
        cv_prompt, letter_prompt = _prompts(_offer(description))
        for prompt in (cv_prompt, letter_prompt):
            assert NO_THIRD_PARTIES_RULE in prompt.instructions
            assert NO_THIRD_PARTIES_RULE not in prompt.content
