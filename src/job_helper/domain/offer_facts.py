"""Salario y antigüedad de una oferta, leídos del texto visible de LinkedIn.

Dominio sin entrada ni salida; solo biblioteca estándar y `job_helper.domain`.

Salario: cantidades en euros, con el símbolo antes o después («40.000 €»,
«€40,000», «45K €»), solas o en rango («40.000 € - 50.000 €»). Solo cuenta un
salario anual: con «/mes», «/hora» o sus equivalentes en inglés no se devuelve
nada, igual que una cifra suelta por debajo de 10.000 sin periodo.

Antigüedad: «hace 3 días», «hace una semana» o «3 days ago». Se devuelve en
español, como «hace 3 días».
"""

from __future__ import annotations

import re
from typing import Final

from job_helper.domain.job_offer import AnnualSalary

_AMOUNT: Final = r"(\d{1,3}(?:[.,]\d{3})+|\d+)\s?([kK])?"
_MONEY_RE: Final = re.compile(
    rf"(?:€\s?{_AMOUNT}|{_AMOUNT}\s?€|{_AMOUNT}\s?(?:EUR|euros?)(?!\w))",
    re.IGNORECASE,
)
_RANGE_GAP_RE: Final = re.compile(
    r"^\s*(?:/\s*(?:año|ano|yr|year)\s*)?(?:-|–|—|a|to|y)\s*$", re.IGNORECASE
)
_YEARLY_RE: Final = re.compile(
    r"^\s*(?:brutos?\s*)?(?:/\s*(?:año|ano|yr|year)|al año|anuales?|per year|"
    r"a year|/a)\b",
    re.IGNORECASE,
)
_OTHER_PERIOD_RE: Final = re.compile(
    r"^\s*(?:brutos?\s*)?(?:/\s*(?:mes|month|mo|hora|hour|hr|h|día|day)|al mes|"
    r"a la hora|por hora|mensuales?|per (?:month|hour|day)|an hour|a month)\b",
    re.IGNORECASE,
)
_MIN_YEARLY_WITHOUT_PERIOD: Final = 10_000

_AGE_RE: Final = re.compile(
    r"\bhace\s+(un|una|\d+)\s+(minutos?|horas?|días?|dias?|semanas?|mes(?:es)?)\b"
    r"|\b(an?|\d+)\s+(minutes?|hours?|days?|weeks?|months?)\s+ago\b",
    re.IGNORECASE,
)
_UNITS_ES: Final = {
    "minut": ("minuto", "minutos"),
    "hora": ("hora", "horas"),
    "hour": ("hora", "horas"),
    "día": ("día", "días"),
    "dia": ("día", "días"),
    "day": ("día", "días"),
    "seman": ("semana", "semanas"),
    "week": ("semana", "semanas"),
    "mes": ("mes", "meses"),
    "month": ("mes", "meses"),
}
_FEMININE: Final = frozenset({"hora", "semana"})


def _amount(match: re.Match[str]) -> int:
    groups = [g for g in match.groups()]
    for index in range(0, len(groups), 2):
        digits = groups[index]
        if digits is not None:
            value = int(re.sub(r"[.,]", "", digits))
            return value * 1000 if groups[index + 1] else value
    raise ValueError("sin cantidad")


def extract_salary(text: str | None) -> AnnualSalary | None:
    """Devuelve el primer salario anual del texto, o `None`."""
    if not text:
        return None
    matches = list(_MONEY_RE.finditer(text))
    index = 0
    while index < len(matches):
        first = matches[index]
        low = high = _amount(first)
        end = first.end()
        if index + 1 < len(matches):
            second = matches[index + 1]
            if _RANGE_GAP_RE.match(text[first.end() : second.start()]):
                high = _amount(second)
                end = second.end()
                index += 1
        index += 1
        after = text[end : end + 20]
        if _OTHER_PERIOD_RE.match(after):
            continue
        if not _YEARLY_RE.match(after) and high < _MIN_YEARLY_WITHOUT_PERIOD:
            continue
        low, high = min(low, high), max(low, high)
        return AnnualSalary(minimum=low, maximum=high)
    return None


def extract_posted_ago(text: str | None) -> str | None:
    """Devuelve la antigüedad de la oferta en español, como «hace 3 días»."""
    if not text:
        return None
    match = _AGE_RE.search(text)
    if match is None:
        return None
    count_text = (match.group(1) or match.group(3)).lower()
    unit_text = (match.group(2) or match.group(4)).lower()
    count = 1 if count_text in ("un", "una", "a", "an") else int(count_text)
    singular, plural = next(
        forms for prefix, forms in _UNITS_ES.items() if unit_text.startswith(prefix)
    )
    if count == 1:
        article = "una" if singular in _FEMININE else "un"
        return f"hace {article} {singular}"
    return f"hace {count} {plural}"
