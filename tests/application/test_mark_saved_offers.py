"""Pruebas del caso de uso mark_saved_offers con dobles en memoria.

Cubre los escenarios 4, 5 y 6 y los casos de borde CB-05 y CB-08. La memoria y
el almacén de estado son falsos. Datos ficticios.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from job_helper.application.list_saved_offers import (
    ListSavedOffersCommand,
    SavedOffersOverview,
    list_saved_offers,
)
from job_helper.application.mark_saved_offers import (
    MarkedOffers,
    MarkSavedOffersCommand,
    mark_saved_offers,
)
from job_helper.application.saved_offer_source import SavedOffer
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.offer_retention import block_from_cutoff
from job_helper.domain.offer_state import OfferState
from job_helper.shared.errors import DomainError, Kind

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _offer(linkedin_id: str, days_ago: int) -> SavedOffer:
    return SavedOffer(
        linkedin_id=linkedin_id,
        title=f"Puesto {linkedin_id}",
        company=f"Empresa {linkedin_id}",
        description=f"Descripción {linkedin_id}",
        saved_at=NOW - timedelta(days=days_ago),
    )


_FIRST = _offer("2001", 1)
_SECOND = _offer("2002", 2)
_BLOCKED = _offer("2009", 40)


@dataclass
class FakeOffers:
    offers: tuple[SavedOffer, ...] = (_FIRST, _SECOND, _BLOCKED)
    calls: list[datetime] = field(default_factory=list)

    def load_saved_offers(self, *, saved_since: datetime) -> tuple[SavedOffer, ...]:
        self.calls.append(saved_since)
        kept = (o for o in self.offers if o.saved_at >= saved_since)
        return tuple(sorted(kept, key=lambda o: o.saved_at, reverse=True))


@dataclass
class FakeStates:
    states: dict[str, OfferState] = field(default_factory=dict)
    writes: list[tuple[str, OfferState]] = field(default_factory=list)

    def load_known_ids(self) -> frozenset[str]:
        return frozenset(self.states)

    def load_states(self) -> Mapping[str, OfferState]:
        return dict(self.states)

    def mark_state(self, linkedin_id: str, state: OfferState) -> None:
        self.writes.append((linkedin_id, state))
        self.states[linkedin_id] = state

    def mark_rejected(self, linkedin_id: str) -> None:
        self.mark_state(linkedin_id, OfferState.RECHAZADO)

    def mark_applied(self, linkedin_id: str) -> None:
        self.mark_state(linkedin_id, OfferState.APLICADO)


class NoDrafts:
    def save(
        self, *, linkedin_id: str, document: ApplicationDocument, text: str
    ) -> Path:
        raise AssertionError("no se escribe")

    def find_drafts(self, linkedin_id: str) -> frozenset[ApplicationDocument]:
        return frozenset()


def _mark(
    offers: FakeOffers, states: FakeStates, ids: tuple[str, ...], state: OfferState
) -> MarkedOffers:
    execute = mark_saved_offers(offers=offers, states=states, clock=lambda: NOW)
    return execute(MarkSavedOffersCommand(linkedin_ids=ids, state=state))


def _overview(offers: FakeOffers, states: FakeStates) -> SavedOffersOverview:
    execute = list_saved_offers(
        offers=offers, states=states, drafts=NoDrafts(), clock=lambda: NOW
    )
    return execute(ListSavedOffersCommand())


def test_marca_revisado_y_rechazado_sin_tocar_las_ofertas() -> None:
    """Escenario 4: una vista, otra descartada; la memoria no cambia."""
    offers = FakeOffers()
    states = FakeStates({"2001": OfferState.VISTO, "2002": OfferState.VISTO})
    before = offers.load_saved_offers(saved_since=block_from_cutoff(NOW))

    seen = _mark(offers, states, ("2001",), OfferState.REVISADO)
    discarded = _mark(offers, states, ("2002",), OfferState.RECHAZADO)

    assert seen == MarkedOffers(marked=("2001",), unknown=())
    assert discarded == MarkedOffers(marked=("2002",), unknown=())
    overview = _overview(offers, states)
    assert [e.linkedin_id for e in overview.seen] == ["2001"]
    assert [e.linkedin_id for e in overview.discarded] == ["2002"]
    assert overview.new == ()
    assert offers.load_saved_offers(saved_since=block_from_cutoff(NOW)) == before
    assert offers.offers == (_FIRST, _SECOND, _BLOCKED)


def test_pide_las_ofertas_desde_el_inicio_del_bloqueo() -> None:
    offers = FakeOffers()

    _mark(offers, FakeStates(), ("2001",), OfferState.REVISADO)

    assert offers.calls == [block_from_cutoff(NOW)]


@pytest.mark.parametrize("linkedin_id", ["desconocido", "2009"])
def test_id_no_guardado_o_bloqueado_no_se_escribe(linkedin_id: str) -> None:
    """Escenario 5: el ID se devuelve como no guardado y no se escribe."""
    states = FakeStates()

    result = _mark(FakeOffers(), states, (linkedin_id,), OfferState.REVISADO)

    assert result == MarkedOffers(marked=(), unknown=(linkedin_id,))
    assert states.writes == []


def test_mezcla_de_guardados_y_no_guardados_en_orden() -> None:
    """CB-05: quita repetidos y conserva el orden pedido."""
    states = FakeStates()

    result = _mark(
        FakeOffers(),
        states,
        ("2002", "x", "2001", "2002", "x"),
        OfferState.RECHAZADO,
    )

    assert result == MarkedOffers(marked=("2002", "2001"), unknown=("x",))
    assert states.writes == [
        ("2002", OfferState.RECHAZADO),
        ("2001", OfferState.RECHAZADO),
    ]


@pytest.mark.parametrize("state", [OfferState.VISTO, OfferState.APLICADO])
def test_estado_no_marcable_no_escribe(state: OfferState) -> None:
    """Escenario 6: error `offer.state.not_markable` sin cargar ni escribir."""
    offers = FakeOffers()
    states = FakeStates()

    with pytest.raises(DomainError) as excinfo:
        _mark(offers, states, ("2001",), state)

    assert excinfo.value.code == "offer.state.not_markable"
    assert excinfo.value.kind is Kind.VALIDATION
    assert offers.calls == []
    assert states.writes == []


def test_lista_vacia_no_carga_ni_escribe() -> None:
    offers = FakeOffers()
    states = FakeStates()

    result = _mark(offers, states, (), OfferState.REVISADO)

    assert result == MarkedOffers(marked=(), unknown=())
    assert offers.calls == []
    assert states.writes == []


def test_descartada_se_puede_volver_a_marcar_como_vista() -> None:
    """CB-08: una descartada sigue guardada y vuelve a vistas."""
    offers = FakeOffers()
    states = FakeStates({"2001": OfferState.RECHAZADO})

    result = _mark(offers, states, ("2001",), OfferState.REVISADO)

    assert result.marked == ("2001",)
    assert [e.linkedin_id for e in _overview(offers, states).seen] == ["2001"]
