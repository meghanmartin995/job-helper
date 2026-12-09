"""Estado de una oferta frente a la persona, identificada por su ID de LinkedIn.

`visto` lo escribe la recolección al guardar la oferta; `revisado` y
`rechazado` los escribe la persona. El grupo de una oferta guardada sale solo de
su estado (`group_offer`).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from job_helper.shared.errors import fail


class OfferState(StrEnum):
    VISTO = "visto"
    RECHAZADO = "rechazado"
    APLICADO = "aplicado"
    REVISADO = "revisado"


class OfferGroup(StrEnum):
    NUEVA = "nueva"
    VISTA = "vista"
    DESCARTADA = "descartada"


_GROUP_BY_STATE: Final = {
    OfferState.VISTO: OfferGroup.NUEVA,
    OfferState.REVISADO: OfferGroup.VISTA,
    OfferState.APLICADO: OfferGroup.VISTA,
    OfferState.RECHAZADO: OfferGroup.DESCARTADA,
}

MARKABLE_STATES: Final = frozenset({OfferState.REVISADO, OfferState.RECHAZADO})


def group_offer(state: OfferState | None) -> OfferGroup:
    """Grupo de una oferta guardada: sin estado, nueva."""
    if state is None:
        return OfferGroup.NUEVA
    return _GROUP_BY_STATE[state]


def ensure_markable(state: OfferState) -> None:
    """La persona solo marca una oferta como revisada o descartada."""
    if state not in MARKABLE_STATES:
        fail("offer.state", "not_markable")
