"""Pruebas de OfferState, de la regla de grupos y de los estados marcables.

Escenarios 2 y 6 (parte de dominio).
"""

from __future__ import annotations

import pytest

from job_helper.domain.offer_state import (
    MARKABLE_STATES,
    OfferGroup,
    OfferState,
    ensure_markable,
    group_offer,
)
from job_helper.shared.errors import REASONS, DomainError, Kind


def test_has_exactly_four_states() -> None:
    assert [state.value for state in OfferState] == [
        "visto",
        "rechazado",
        "aplicado",
        "revisado",
    ]


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("visto", OfferState.VISTO),
        ("rechazado", OfferState.RECHAZADO),
        ("aplicado", OfferState.APLICADO),
        ("revisado", OfferState.REVISADO),
    ],
)
def test_each_state_is_built_from_its_text_value(text: str, state: OfferState) -> None:
    assert OfferState(text) is state


def test_members_compare_equal_to_their_text_value() -> None:
    assert OfferState.VISTO == "visto"
    assert str(OfferState.APLICADO) == "aplicado"
    assert str(OfferState.REVISADO) == "revisado"


@pytest.mark.parametrize(
    "text", ["Visto", "APLICADO", "Revisado", "descartado", "", "pendiente"]
)
def test_rejects_values_outside_the_four_states(text: str) -> None:
    with pytest.raises(ValueError):
        OfferState(text)


def test_groups_are_nueva_vista_descartada() -> None:
    assert [group.value for group in OfferGroup] == ["nueva", "vista", "descartada"]


@pytest.mark.parametrize(
    ("state", "group"),
    [
        (None, OfferGroup.NUEVA),
        (OfferState.VISTO, OfferGroup.NUEVA),
        (OfferState.REVISADO, OfferGroup.VISTA),
        (OfferState.APLICADO, OfferGroup.VISTA),
        (OfferState.RECHAZADO, OfferGroup.DESCARTADA),
    ],
)
def test_group_offer(state: OfferState | None, group: OfferGroup) -> None:
    assert group_offer(state) is group


def test_group_offer_cubre_todos_los_estados() -> None:
    for state in OfferState:
        assert isinstance(group_offer(state), OfferGroup)


def test_markable_states_son_revisado_y_rechazado() -> None:
    assert MARKABLE_STATES == frozenset({OfferState.REVISADO, OfferState.RECHAZADO})


@pytest.mark.parametrize("state", [OfferState.REVISADO, OfferState.RECHAZADO])
def test_ensure_markable_acepta_revisado_y_rechazado(state: OfferState) -> None:
    assert ensure_markable(state) is None


@pytest.mark.parametrize("state", [OfferState.VISTO, OfferState.APLICADO])
def test_ensure_markable(state: OfferState) -> None:
    with pytest.raises(DomainError) as exc_info:
        ensure_markable(state)

    error = exc_info.value
    assert error.code == "offer.state.not_markable"
    assert error.kind == Kind.VALIDATION
    assert error.message == REASONS["not_markable"].message
