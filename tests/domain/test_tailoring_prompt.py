"""Pruebas de los prompts de adaptación y de extract_document (escenario 13)."""

from __future__ import annotations

import inspect

import pytest
from pydantic import ValidationError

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
_SAVED_AT = "2026-12-07T09:15:00+00:00"
_TITLE = "Desarrolladora backend"
_COMPANY = "Acme Cloud S.L."


def _prompts(
    description: str | None = "Buscamos backend con Python.",
) -> tuple[TailoringPrompt, TailoringPrompt]:
    offer = {"title": _TITLE, "company": _COMPANY, "description": description}
    return (
        build_cv_prompt(cv=_CV, **offer),
        build_cover_letter_prompt(cover_letter=_LETTER, cv=_CV, **offer),
    )


def test_prompts_solo_llevan_campos_necesarios() -> None:
    cv_prompt, letter_prompt = _prompts()

    for prompt in (cv_prompt, letter_prompt):
        whole = prompt.instructions + prompt.content
        assert _TITLE in prompt.content
        assert _COMPANY in prompt.content
        assert "Buscamos backend con Python." in prompt.content
        assert _CV in prompt.content
        for forbidden in (_ID, _SAVED_AT, "2026-12-07", "linkedin"):
            assert forbidden not in whole
    assert _LETTER in letter_prompt.content
    assert _LETTER not in cv_prompt.content


@pytest.mark.parametrize(
    ("builder", "expected"),
    [
        (build_cv_prompt, {"cv", "title", "company", "description"}),
        (
            build_cover_letter_prompt,
            {"cover_letter", "cv", "title", "company", "description"},
        ),
    ],
)
def test_prompts_reciben_solo_los_campos_de_la_oferta(
    builder: object, expected: set[str]
) -> None:
    parameters = inspect.signature(builder).parameters  # type: ignore[arg-type]

    assert set(parameters) == expected
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in parameters.values())


@pytest.mark.parametrize("builder", [build_cv_prompt, build_cover_letter_prompt])
def test_prompts_no_admiten_id_ni_saved_at(builder: object) -> None:
    kwargs = {
        "cv": _CV,
        "cover_letter": _LETTER,
        "title": _TITLE,
        "company": _COMPANY,
        "description": None,
    }
    if builder is build_cv_prompt:
        del kwargs["cover_letter"]
    for extra in ({"linkedin_id": _ID}, {"saved_at": _SAVED_AT}):
        with pytest.raises(TypeError):
            builder(**kwargs, **extra)  # type: ignore[operator]


def test_instrucciones_piden_no_inventar_y_conservar_el_formato() -> None:
    cv_prompt, letter_prompt = _prompts()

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
    cv_prompt, letter_prompt = _prompts(description)

    for prompt in (cv_prompt, letter_prompt):
        assert "no tiene descripción" in prompt.content


def test_prompt_es_inmutable() -> None:
    prompt, _ = _prompts()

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

    for built in _prompts("DESCRIPCION-RECONOCIBLE-2b8d"):
        assert "DESCRIPCION-RECONOCIBLE" in built.content
        assert "DESCRIPCION-RECONOCIBLE" not in repr(built)
        assert _CV not in repr(built)


def test_instrucciones_incluyen_la_regla_de_terceros() -> None:
    assert NO_THIRD_PARTIES_RULE.strip()

    for description in ("Contacto: Lucía Ficticia, reclutadora.", None):
        cv_prompt, letter_prompt = _prompts(description)
        for prompt in (cv_prompt, letter_prompt):
            assert NO_THIRD_PARTIES_RULE in prompt.instructions
            assert NO_THIRD_PARTIES_RULE not in prompt.content
