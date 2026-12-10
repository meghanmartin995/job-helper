"""Pruebas del caso de uso list_saved_offers con dobles en memoria.

Cubre los escenarios 3 y 23 y los casos de borde CB-04 y CB-05 en la lista. La
memoria, el almacén de estado y el de candidaturas son falsos. Datos ficticios.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from job_helper.application.application_draft_store import ApplicationDraftStore
from job_helper.application.list_saved_offers import (
    ListSavedOffersCommand,
    SavedOfferEntry,
    SavedOffersOverview,
    list_saved_offers,
)
from job_helper.application.offer_state_store import OfferStateStore
from job_helper.application.saved_offer_source import SavedOffer, SavedOfferSource
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.offer_retention import block_from_cutoff
from job_helper.domain.offer_state import OfferState

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
DESCRIPTION = "DESCRIPCION-RECONOCIBLE-FICTICIA con Python y SQL"


def _offer(linkedin_id: str, days_ago: int, *, title: str = "") -> SavedOffer:
    return SavedOffer(
        linkedin_id=linkedin_id,
        title=title or f"Puesto {linkedin_id}",
        company=f"Empresa {linkedin_id}",
        description=DESCRIPTION,
        saved_at=NOW - timedelta(days=days_ago),
    )


@dataclass
class FakeOffers:
    offers: tuple[SavedOffer, ...] = ()
    calls: list[datetime] = field(default_factory=list)

    def load_saved_offers(self, *, saved_since: datetime) -> tuple[SavedOffer, ...]:
        self.calls.append(saved_since)
        kept = (o for o in self.offers if o.saved_at >= saved_since)
        return tuple(sorted(kept, key=lambda o: o.saved_at, reverse=True))


@dataclass
class FakeStates:
    states: dict[str, OfferState] = field(default_factory=dict)
    loads: int = 0

    def load_known_ids(self) -> frozenset[str]:
        return frozenset(self.states)

    def load_states(self) -> Mapping[str, OfferState]:
        self.loads += 1
        return dict(self.states)

    def mark_state(self, linkedin_id: str, state: OfferState) -> None:
        self.states[linkedin_id] = state

    def mark_rejected(self, linkedin_id: str) -> None:
        self.mark_state(linkedin_id, OfferState.RECHAZADO)

    def mark_applied(self, linkedin_id: str) -> None:
        self.mark_state(linkedin_id, OfferState.APLICADO)


@dataclass
class FakeDrafts:
    found: dict[str, frozenset[ApplicationDocument]] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)

    def save(
        self, *, linkedin_id: str, document: ApplicationDocument, text: str
    ) -> Path:
        raise AssertionError("listar no escribe")

    def find_drafts(self, linkedin_id: str) -> frozenset[ApplicationDocument]:
        self.asked.append(linkedin_id)
        return self.found.get(linkedin_id, frozenset())


def _entry(
    linkedin_id: str, *, has_cv: bool = False, has_cover_letter: bool = False
) -> SavedOfferEntry:
    return SavedOfferEntry(
        linkedin_id=linkedin_id,
        title=f"Puesto {linkedin_id}",
        company=f"Empresa {linkedin_id}",
        has_cv=has_cv,
        has_cover_letter=has_cover_letter,
    )


def _list(
    offers: FakeOffers, states: FakeStates, drafts: FakeDrafts
) -> SavedOffersOverview:
    execute = list_saved_offers(
        offers=offers, states=states, drafts=drafts, clock=lambda: NOW
    )
    return execute(ListSavedOffersCommand())


def test_los_dobles_cumplen_los_puertos() -> None:
    assert isinstance(FakeOffers(), SavedOfferSource)
    assert isinstance(FakeStates(), OfferStateStore)
    assert isinstance(FakeDrafts(), ApplicationDraftStore)


def test_agrupa_por_estado_con_presencia_de_documentos() -> None:
    """Escenario 3: cada oferta en su grupo, con CV y carta, más reciente primero."""
    offers = FakeOffers(
        (
            _offer("a-visto", 5),
            _offer("b-revisado", 4),
            _offer("c-rechazado", 3),
            _offer("d-sin-estado", 1),
            _offer("e-aplicado", 2),
            _offer("f-revisado", 6),
        )
    )
    states = FakeStates(
        {
            "a-visto": OfferState.VISTO,
            "b-revisado": OfferState.REVISADO,
            "c-rechazado": OfferState.RECHAZADO,
            "e-aplicado": OfferState.APLICADO,
            "f-revisado": OfferState.REVISADO,
        }
    )
    drafts = FakeDrafts(
        {
            "a-visto": frozenset({ApplicationDocument.CV}),
            "b-revisado": frozenset(
                {ApplicationDocument.CV, ApplicationDocument.COVER_LETTER}
            ),
            "c-rechazado": frozenset({ApplicationDocument.COVER_LETTER}),
        }
    )

    overview = _list(offers, states, drafts)

    assert overview == SavedOffersOverview(
        new=(_entry("d-sin-estado"), _entry("a-visto", has_cv=True)),
        seen=(
            _entry("e-aplicado"),
            _entry("b-revisado", has_cv=True, has_cover_letter=True),
            _entry("f-revisado"),
        ),
        discarded=(_entry("c-rechazado", has_cover_letter=True),),
    )
    assert states.loads == 1


def test_no_lista_las_ofertas_bloqueadas() -> None:
    """RF-01: pide las ofertas desde el inicio del bloqueo; la antigua no sale."""
    offers = FakeOffers((_offer("reciente", 2), _offer("antigua", 40)))
    drafts = FakeDrafts()

    overview = _list(offers, FakeStates(), drafts)

    assert offers.calls == [block_from_cutoff(NOW)]
    assert overview.new == (_entry("reciente"),)
    assert overview.seen == overview.discarded == ()
    assert drafts.asked == ["reciente"]


def test_estado_desconocido_cae_entre_las_nuevas() -> None:
    """CB-04 en el caso de uso: sin estado legible, la oferta es nueva."""
    overview = _list(
        FakeOffers((_offer("x", 1),)),
        FakeStates({"otra": OfferState.RECHAZADO}),
        FakeDrafts(),
    )

    assert overview.new == (_entry("x"),)


def test_sin_ofertas_guardadas_tres_grupos_vacios() -> None:
    assert _list(FakeOffers(), FakeStates(), FakeDrafts()) == SavedOffersOverview(
        new=(), seen=(), discarded=()
    )


def test_las_entradas_no_llevan_descripcion_ni_fecha() -> None:
    """RNF-09: la entrada solo trae ID, título, empresa y presencia de documentos."""
    overview = _list(FakeOffers((_offer("x", 1),)), FakeStates(), FakeDrafts())

    (entry,) = overview.new
    assert set(SavedOfferEntry.__slots__) == {
        "linkedin_id",
        "title",
        "company",
        "has_cv",
        "has_cover_letter",
    }
    assert DESCRIPTION not in repr(overview)
    assert entry.linkedin_id == "x"


def test_repr_de_saved_offer_no_muestra_la_descripcion() -> None:
    """Escenario 23: la descripción no sale en el `repr` y sigue accesible."""
    offer = _offer("x", 1)

    assert DESCRIPTION not in repr(offer)
    assert "description" not in repr(offer)
    assert offer.description == DESCRIPTION
