"""Instrucciones y contenido para adaptar el CV y la carta a una oferta.

Dominio sin entrada ni salida. Los prompts solo leen el título, la empresa y la
descripción de la oferta: el ID, la URL, la ubicación, el salario, la
puntuación y el contacto no se envían al modelo.
"""

from __future__ import annotations

import re
from typing import Final

from pydantic import Field

from job_helper.domain.model import DomainModel

NO_THIRD_PARTIES_RULE: Final[str] = (
    "No reproduzcas los nombres de personas de contacto ni de otros terceros "
    "que aparezcan en la descripción de la oferta."
)

_COMMON_RULES: Final = (
    "Reordena, destaca y reformula solo lo que ya está en el modelo. "
    "No añadas experiencia, cargos, cifras, fechas ni tecnologías que no estén "
    "en los modelos ni en la oferta. "
    "Conserva el idioma y la estructura Markdown del modelo. "
    "Devuelve solo el documento en Markdown, sin comentarios ni vallas de código. "
    + NO_THIRD_PARTIES_RULE
)

_CV_INSTRUCTIONS: Final = (
    "Adapta el CV modelo a la oferta para destacar lo que más encaja con ella. "
    + _COMMON_RULES
)

_COVER_LETTER_INSTRUCTIONS: Final = (
    "Adapta la carta modelo a la oferta. Usa el CV modelo solo como fuente de "
    "datos. La carta nombra la empresa y el título exacto del puesto, tal como "
    "aparecen en la oferta. " + _COMMON_RULES
)

_NO_DESCRIPTION: Final = "La oferta no tiene descripción."

_WRAPPING_FENCE: Final = re.compile(
    r"\A```[^\n`]*(?:\n(?P<body>.*?))?\n?```\Z",
    re.DOTALL,
)


class TailoringPrompt(DomainModel):
    instructions: str
    content: str = Field(repr=False)


def build_cv_prompt(
    *,
    cv: str,
    title: str,
    company: str,
    description: str | None,
) -> TailoringPrompt:
    content = "\n\n".join(
        (
            _offer_section(title=title, company=company, description=description),
            _labelled("CV modelo", cv),
        )
    )
    return TailoringPrompt(instructions=_CV_INSTRUCTIONS, content=content)


def build_cover_letter_prompt(
    *,
    cover_letter: str,
    cv: str,
    title: str,
    company: str,
    description: str | None,
) -> TailoringPrompt:
    content = "\n\n".join(
        (
            _offer_section(title=title, company=company, description=description),
            _labelled("Carta modelo", cover_letter),
            _labelled("CV modelo", cv),
        )
    )
    return TailoringPrompt(instructions=_COVER_LETTER_INSTRUCTIONS, content=content)


def extract_document(text: str) -> str:
    stripped = text.strip()
    match = _WRAPPING_FENCE.match(stripped)
    if match is None:
        return stripped
    return (match.group("body") or "").strip()


def _offer_section(*, title: str, company: str, description: str | None) -> str:
    text = (description or "").strip() or _NO_DESCRIPTION
    return "\n\n".join(
        (
            f"Puesto: {title}",
            f"Empresa: {company}",
            _labelled("Descripción de la oferta", text),
        )
    )


def _labelled(label: str, text: str) -> str:
    return f"{label}:\n{text.strip()}"
