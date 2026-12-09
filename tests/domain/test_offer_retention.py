"""Pruebas del plazo de bloqueo de las ofertas guardadas."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import job_helper.application.purge_old_offers as purge_old_offers
from job_helper.domain import offer_retention
from job_helper.domain.offer_retention import OFFER_BLOCK_AFTER, block_from_cutoff

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def test_el_bloqueo_es_a_los_30_dias() -> None:
    assert OFFER_BLOCK_AFTER == timedelta(days=30)


def test_block_from_cutoff_es_30_dias_antes_del_reloj() -> None:
    assert block_from_cutoff(NOW) == datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc)


def test_block_from_cutoff_conserva_la_zona_horaria() -> None:
    assert block_from_cutoff(NOW).tzinfo is timezone.utc


def test_purge_old_offers_reexpone_los_del_dominio() -> None:
    assert purge_old_offers.OFFER_BLOCK_AFTER is offer_retention.OFFER_BLOCK_AFTER
    assert purge_old_offers.block_from_cutoff is offer_retention.block_from_cutoff
