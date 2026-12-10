"""Pruebas del estado de ofertas con un `SqliteStore` real en un directorio temporal."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from langgraph.store.sqlite import SqliteStore

from job_helper.domain.offer_state import OfferState
from job_helper.infrastructure.ai.offer_state import SqliteOfferStateStore

_NAMESPACE = ("offer_state",)
_FIXED_AT = datetime(2026, 12, 3, 10, 15, 30, tzinfo=timezone.utc)
_LATER_AT = datetime(2026, 12, 4, 8, 0, 5, tzinfo=timezone.utc)


class FixedClock:
    """Reloj inyectable que devuelve siempre el mismo instante."""

    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


def _open(path: Path) -> SqliteOfferStateStore:
    return SqliteOfferStateStore(path=path)


def _open_with_clock(path: Path, clock: FixedClock) -> SqliteOfferStateStore:
    return SqliteOfferStateStore(path=path, clock=clock)


def _raw_values(db: Path) -> dict[str, dict[str, Any]]:
    """Lee las entradas guardadas con una conexión independiente."""
    conn = sqlite3.connect(db)
    try:
        raw = SqliteStore(conn)
        items = raw.search(_NAMESPACE, limit=1000)
        return {item.key: dict(item.value) for item in items}
    finally:
        conn.close()


def test_visto_persists_between_opens(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    first = _open(db)
    first.mark_state("1001", OfferState.VISTO)
    first.close()

    second = _open(db)
    try:
        assert "1001" in second.load_known_ids()
    finally:
        second.close()


def test_stored_value_is_visto(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    store = _open_with_clock(db, FixedClock(_FIXED_AT))
    store.mark_state("1002", OfferState.VISTO)
    store.close()

    assert _raw_values(db)["1002"] == {
        "state": "visto",
        "marked_at": "2026-12-03T10:15:30Z",
    }


def test_known_ids_cover_every_page(tmp_path: Path) -> None:
    store = _open(tmp_path / "offer-state.sqlite")
    try:
        ids = [str(2000 + i) for i in range(250)]
        for linkedin_id in ids:
            store.mark_state(linkedin_id, OfferState.VISTO)

        known = store.load_known_ids()
    finally:
        store.close()

    assert known == frozenset(ids)


def test_known_ids_when_page_is_exactly_full(tmp_path: Path) -> None:
    store = _open(tmp_path / "offer-state.sqlite")
    try:
        ids = [str(3000 + i) for i in range(100)]
        for linkedin_id in ids:
            store.mark_state(linkedin_id, OfferState.VISTO)

        known = store.load_known_ids()
    finally:
        store.close()

    assert known == frozenset(ids)


def test_empty_store_returns_empty_set(tmp_path: Path) -> None:
    store = _open(tmp_path / "offer-state.sqlite")
    try:
        assert store.load_known_ids() == frozenset()
    finally:
        store.close()


def test_mark_rejected_and_applied_store_state_and_utc_date(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    store = _open_with_clock(db, FixedClock(_FIXED_AT))
    store.mark_rejected("5001")
    store.mark_applied("5002")
    store.close()

    assert _raw_values(db) == {
        "5001": {"state": "rechazado", "marked_at": "2026-12-03T10:15:30Z"},
        "5002": {"state": "aplicado", "marked_at": "2026-12-03T10:15:30Z"},
    }


def test_rejected_and_applied_survive_reopen_and_are_known(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    first = _open_with_clock(db, FixedClock(_FIXED_AT))
    first.mark_rejected("5101")
    first.mark_applied("5102")
    first.close()

    second = _open(db)
    try:
        known = second.load_known_ids()
    finally:
        second.close()

    assert {"5101", "5102"} <= known
    assert _raw_values(db)["5101"]["state"] == "rechazado"
    assert _raw_values(db)["5102"]["state"] == "aplicado"
    assert _raw_values(db)["5102"]["marked_at"] == "2026-12-03T10:15:30Z"


def test_load_known_ids_includes_all_three_states(tmp_path: Path) -> None:
    store = _open_with_clock(tmp_path / "offer-state.sqlite", FixedClock(_FIXED_AT))
    try:
        store.mark_state("5201", OfferState.VISTO)
        store.mark_rejected("5202")
        store.mark_applied("5203")

        known = store.load_known_ids()
    finally:
        store.close()

    assert known == frozenset({"5201", "5202", "5203"})


def test_overwrite_changes_state_and_date(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    clock = FixedClock(_FIXED_AT)
    store = _open_with_clock(db, clock)
    try:
        store.mark_state("5301", OfferState.VISTO)
        clock.moment = _LATER_AT
        store.mark_applied("5301")
    finally:
        store.close()

    assert _raw_values(db)["5301"] == {
        "state": "aplicado",
        "marked_at": "2026-12-04T08:00:05Z",
    }


def test_repeated_write_keeps_state_and_refreshes_date(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    clock = FixedClock(_FIXED_AT)
    store = _open_with_clock(db, clock)
    try:
        store.mark_rejected("5401")
        clock.moment = _LATER_AT
        store.mark_rejected("5401")
        known = store.load_known_ids()
    finally:
        store.close()

    assert known == frozenset({"5401"})
    assert _raw_values(db)["5401"] == {
        "state": "rechazado",
        "marked_at": "2026-12-04T08:00:05Z",
    }


def test_shortcuts_write_the_same_as_mark_state(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    store = _open_with_clock(db, FixedClock(_FIXED_AT))
    try:
        store.mark_state("5501", OfferState.RECHAZADO)
        store.mark_rejected("5502")
        store.mark_state("5503", OfferState.APLICADO)
        store.mark_applied("5504")
    finally:
        store.close()

    values = _raw_values(db)
    fixed = "2026-12-03T10:15:30Z"
    assert values == {
        "5501": {"state": "rechazado", "marked_at": fixed},
        "5502": {"state": "rechazado", "marked_at": fixed},
        "5503": {"state": "aplicado", "marked_at": fixed},
        "5504": {"state": "aplicado", "marked_at": fixed},
    }


def test_stored_date_is_iso_utc_from_injected_clock(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    local = timezone(timedelta(hours=2))
    clock = FixedClock(datetime(2026, 12, 3, 12, 15, 30, tzinfo=local))
    store = _open_with_clock(db, clock)
    try:
        store.mark_state("5601", OfferState.APLICADO)
    finally:
        store.close()

    assert _raw_values(db)["5601"]["marked_at"] == "2026-12-03T10:15:30Z"


def test_invalid_state_raises_value_error_and_writes_nothing(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    store = _open_with_clock(db, FixedClock(_FIXED_AT))
    try:
        store.mark_state("5701", OfferState.VISTO)
        with pytest.raises(ValueError):
            store.mark_state("5701", "archivado")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            store.mark_state("5702", "archivado")  # type: ignore[arg-type]
        known = store.load_known_ids()
    finally:
        store.close()

    assert known == frozenset({"5701"})
    assert _raw_values(db) == {
        "5701": {"state": "visto", "marked_at": "2026-12-03T10:15:30Z"},
    }


def test_invalid_state_error_has_no_offer_id(tmp_path: Path) -> None:
    store = _open_with_clock(tmp_path / "offer-state.sqlite", FixedClock(_FIXED_AT))
    try:
        with pytest.raises(ValueError) as excinfo:
            store.mark_state("5801", "archivado")  # type: ignore[arg-type]
    finally:
        store.close()

    assert "5801" not in str(excinfo.value)


def test_entry_without_date_is_still_known(tmp_path: Path) -> None:
    db = tmp_path / "offer-state.sqlite"
    store = _open(db)
    store.close()

    conn = sqlite3.connect(db, isolation_level=None)
    try:
        SqliteStore(conn).put(_NAMESPACE, "5901", {"state": "visto"})
    finally:
        conn.close()

    store = _open(db)
    try:
        known = store.load_known_ids()
    finally:
        store.close()

    assert "5901" in known


def test_close_is_idempotent(tmp_path: Path) -> None:
    store = _open(tmp_path / "offer-state.sqlite")
    store.close()
    store.close()


def test_load_states(tmp_path: Path) -> None:
    """Escenario 16: cada ID con su estado; `load_known_ids` sigue con los tres."""
    store = _open_with_clock(tmp_path / "offer-state.sqlite", FixedClock(_FIXED_AT))
    try:
        store.mark_state("6001", OfferState.VISTO)
        store.mark_state("6002", OfferState.REVISADO)
        store.mark_rejected("6003")

        states = store.load_states()
        known = store.load_known_ids()
    finally:
        store.close()

    assert dict(states) == {
        "6001": OfferState.VISTO,
        "6002": OfferState.REVISADO,
        "6003": OfferState.RECHAZADO,
    }
    assert known == frozenset({"6001", "6002", "6003"})


def test_revisado_guarda_estado_y_fecha(tmp_path: Path) -> None:
    """RNF-08: marcar guarda solo el estado y la fecha de marcado."""
    db = tmp_path / "offer-state.sqlite"
    store = _open_with_clock(db, FixedClock(_FIXED_AT))
    store.mark_state("6101", OfferState.REVISADO)
    store.close()

    assert _raw_values(db)["6101"] == {
        "state": "revisado",
        "marked_at": "2026-12-03T10:15:30Z",
    }


def test_load_states_cubre_todas_las_paginas(tmp_path: Path) -> None:
    store = _open(tmp_path / "offer-state.sqlite")
    try:
        ids = [str(7000 + i) for i in range(205)]
        for linkedin_id in ids:
            store.mark_state(linkedin_id, OfferState.REVISADO)

        states = store.load_states()
    finally:
        store.close()

    assert set(states) == set(ids)


@pytest.mark.parametrize(
    "value",
    [{"state": "archivado"}, {"state": None}, {"marked_at": "2026-12-03T10:15:30Z"}],
    ids=["desconocido", "nulo", "sin-estado"],
)
def test_load_states_ignora_estados_que_no_son_de_offer_state(
    tmp_path: Path, value: dict[str, Any]
) -> None:
    """CB-04: el valor raro no sale en `load_states`, pero el ID sigue conocido."""
    db = tmp_path / "offer-state.sqlite"
    _open(db).close()
    conn = sqlite3.connect(db, isolation_level=None)
    try:
        raw = SqliteStore(conn)
        raw.put(_NAMESPACE, "6201", value)
        raw.put(_NAMESPACE, "6202", {"state": "revisado"})
    finally:
        conn.close()

    store = _open(db)
    try:
        states = store.load_states()
        known = store.load_known_ids()
    finally:
        store.close()

    assert dict(states) == {"6202": OfferState.REVISADO}
    assert {"6201", "6202"} <= known
