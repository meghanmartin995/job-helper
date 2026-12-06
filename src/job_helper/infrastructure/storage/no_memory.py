"""Memoria semántica vacía: no guarda nada y no necesita red ni Qdrant.

La usa la página web cuando no hay clave de la API de OpenCode. La puntuación
no lee la memoria, así que la shortlist sale igual.
"""

from __future__ import annotations

from datetime import datetime

from job_helper.application.semantic_memory import OfferMemory


class NoSemanticMemory:
    """Satisface el puerto `SemanticMemory` sin guardar nada."""

    def remember_profile(self, text: str) -> None:
        return None

    def remember_offer(self, record: OfferMemory) -> None:
        return None

    def forget_offers_saved_before(self, cutoff: datetime) -> int:
        return 0
