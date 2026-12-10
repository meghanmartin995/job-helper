"""Guarda contra cifras y términos técnicos inventados en un texto generado.

Dominio puro y determinista. Una cifra es una serie de dígitos seguidos; la
numeración de lista al inicio de línea no cuenta. Un término técnico es una
palabra con una mayúscula después del primer carácter, que mezcla letras y
dígitos, que lleva `+`, `#`, `.` o `/`, o que empieza por mayúscula sin estar
al principio de frase. Lo que aparece en alguna fuente no se señala.

Fuentes de cada documento: el CV adaptado solo se respalda en el CV modelo; la
carta adaptada, en el CV modelo, la carta modelo, la empresa y el título del
puesto. La descripción de la oferta no es fuente de ninguno de los dos.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from job_helper.domain.text_match import contains_term, normalize

_LIST_NUMBER_END: Final = re.compile(r"[.)]\s")
_DIGITS: Final = re.compile(r"\d+")
_WORD: Final = re.compile(r"[^\W_]+(?:[+#./-][^\W_]+)*[+#]*")
_LINE_START_MARKERS: Final = re.compile(r"^[\s#>*_+\-]*(?:\d+[.)][\s#>*_+\-]*)?$")
_SENTENCE_END: Final = (".", "!", "?", ":", "¿", "¡")
_OPENING_CHARS: Final = " \t*_\"'«“(["
_SYMBOL_BETWEEN: Final = re.compile(r"[^\W_][./][^\W_]")


def cv_claim_sources(*, cv: str) -> tuple[str, ...]:
    return (cv,)


def cover_letter_claim_sources(
    *,
    cv: str,
    cover_letter: str,
    company: str,
    title: str,
) -> tuple[str, ...]:
    return (cv, cover_letter, company, title)


def find_unsupported_claims(text: str, *, sources: Sequence[str]) -> tuple[str, ...]:
    found: list[tuple[int, str]] = []
    found.extend(_unsupported_figures(text, sources))
    found.extend(_unsupported_terms(text, sources))
    found.sort(key=lambda item: item[0])

    seen: set[str] = set()
    claims: list[str] = []
    for _, claim in found:
        key = normalize(claim)
        if key in seen:
            continue
        seen.add(key)
        claims.append(claim)
    return tuple(claims)


def names_offer(letter: str, *, company: str, title: str) -> bool:
    return contains_term(letter, company) and contains_term(letter, title)


def _unsupported_figures(text: str, sources: Sequence[str]) -> list[tuple[int, str]]:
    figures: list[tuple[int, str]] = []
    for match in _DIGITS.finditer(text):
        if _is_list_number(text, match.start(), match.end()):
            continue
        figure = match.group()
        if not any(_has_figure(source, figure) for source in sources):
            figures.append((match.start(), figure))
    return figures


def _is_list_number(text: str, start: int, end: int) -> bool:
    line_start = text.rfind("\n", 0, start) + 1
    if text[line_start:start].strip(" \t"):
        return False
    return _LIST_NUMBER_END.match(text, end) is not None


def _has_figure(source: str, figure: str) -> bool:
    return re.search(rf"(?<!\d){figure}(?!\d)", source) is not None


def _unsupported_terms(text: str, sources: Sequence[str]) -> list[tuple[int, str]]:
    terms: list[tuple[int, str]] = []
    for match in _WORD.finditer(text):
        word = match.group()
        if not _is_technical_term(word, _starts_sentence(text, match.start())):
            continue
        if not any(contains_term(source, word) for source in sources):
            terms.append((match.start(), word))
    return terms


def _is_technical_term(word: str, at_sentence_start: bool) -> bool:
    if not any(char.isalpha() for char in word):
        return False
    if any(char.isupper() for char in word[1:]):
        return True
    if any(char.isdigit() for char in word):
        return True
    if "+" in word or "#" in word or _SYMBOL_BETWEEN.search(word):
        return True
    return word[0].isupper() and not at_sentence_start


def _starts_sentence(text: str, position: int) -> bool:
    line_start = text.rfind("\n", 0, position) + 1
    prefix = text[line_start:position]
    if _LINE_START_MARKERS.match(prefix):
        return True
    return prefix.rstrip(_OPENING_CHARS).endswith(_SENTENCE_END)
