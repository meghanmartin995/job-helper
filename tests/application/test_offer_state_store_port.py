"""Forma del puerto `OfferStateStore`: escrituras de estado y lectura de estados."""

from __future__ import annotations

import inspect
from collections.abc import Mapping
from typing import get_type_hints

from job_helper.application.offer_state_store import OfferStateStore
from job_helper.domain.offer_state import OfferState

_PUBLIC_METHODS = {
    "load_known_ids",
    "load_states",
    "mark_state",
    "mark_rejected",
    "mark_applied",
}


class _CompleteStore:
    def load_known_ids(self) -> frozenset[str]:
        return frozenset()

    def load_states(self) -> Mapping[str, OfferState]:
        return {}

    def mark_state(self, linkedin_id: str, state: OfferState) -> None:
        return None

    def mark_rejected(self, linkedin_id: str) -> None:
        return None

    def mark_applied(self, linkedin_id: str) -> None:
        return None


class _WithoutShortcuts:
    def load_known_ids(self) -> frozenset[str]:
        return frozenset()

    def load_states(self) -> Mapping[str, OfferState]:
        return {}

    def mark_state(self, linkedin_id: str, state: OfferState) -> None:
        return None


def _public_methods() -> set[str]:
    return {
        name
        for name, value in inspect.getmembers(OfferStateStore, inspect.isfunction)
        if not name.startswith("_")
    }


def test_port_declares_three_state_writes_and_two_shortcuts() -> None:
    assert _public_methods() == _PUBLIC_METHODS

    hints = get_type_hints(OfferStateStore.mark_state)
    assert hints["state"] is OfferState
    assert hints["linkedin_id"] is str

    rejected = inspect.signature(OfferStateStore.mark_rejected)
    applied = inspect.signature(OfferStateStore.mark_applied)
    assert list(rejected.parameters) == ["self", "linkedin_id"]
    assert list(applied.parameters) == ["self", "linkedin_id"]


def test_port_reads_all_states_but_not_the_date() -> None:
    """Escenario 16: `load_states` sin argumentos; ninguna lectura de la fecha."""
    assert _public_methods().isdisjoint({"get_state", "state_of", "marked_at"})
    assert _public_methods() - _PUBLIC_METHODS == set()
    assert list(inspect.signature(OfferStateStore.load_states).parameters) == ["self"]


class _WithoutLoadStates:
    def load_known_ids(self) -> frozenset[str]:
        return frozenset()

    def mark_state(self, linkedin_id: str, state: OfferState) -> None:
        return None

    def mark_rejected(self, linkedin_id: str) -> None:
        return None

    def mark_applied(self, linkedin_id: str) -> None:
        return None


def test_double_without_load_states_does_not_satisfy_the_port() -> None:
    assert not isinstance(_WithoutLoadStates(), OfferStateStore)


def test_complete_double_satisfies_the_port() -> None:
    assert isinstance(_CompleteStore(), OfferStateStore)


def test_double_without_shortcuts_does_not_satisfy_the_port() -> None:
    assert not isinstance(_WithoutShortcuts(), OfferStateStore)
