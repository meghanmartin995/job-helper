"""Composición del CV o la carta adaptados a cada oferta guardada que se pide.

`build_tailor_applications_service` crea los adaptadores concretos y devuelve
el caso de uso `tailor_applications`, para scripts y para las entradas del
notebook de `job_helper.bootstrap.saved_offers`. No lee `.env` ni el entorno:
los ajustes de OpenCode llegan ya construidos en `ai`.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from job_helper.application.tailor_applications import (
    TailorApplicationsCommand,
    TailoringReport,
    tailor_applications,
)
from job_helper.infrastructure.ai.chat_generator import OpenCodeChatGenerator
from job_helper.infrastructure.ai.semantic_memory import (
    MEM0_HISTORY_FILE,
    AiSettings,
    Mem0SemanticMemory,
    build_mem0_memory,
)
from job_helper.infrastructure.storage.application_drafts import (
    FileApplicationDraftStore,
)
from job_helper.infrastructure.storage.template import FileTemplateSource


def build_tailor_applications_service(
    *,
    cv_path: Path,
    cover_letter_path: Path,
    data_dir: Path,
    ai: AiSettings,
) -> Callable[[TailorApplicationsCommand], TailoringReport]:
    """Devuelve el caso de uso `tailor_applications` listo para ejecutarse.

    `data_dir` se resuelve a ruta absoluta: la memoria y su historial salen de
    ahí, y los documentos se escriben en `data_dir/applications/<linkedin_id>/`.
    Los modelos solo se leen al ejecutar el caso, y la carta solo si se pide.
    """
    root = data_dir.expanduser().resolve()
    return tailor_applications(
        offers=Mem0SemanticMemory(
            build_mem0_memory(ai, data_dir=root),
            history_db_path=root / MEM0_HISTORY_FILE,
        ),
        cv=FileTemplateSource(cv_path),
        cover_letter=FileTemplateSource(cover_letter_path),
        generator=OpenCodeChatGenerator(ai),
        store=FileApplicationDraftStore(root / "applications"),
        clock=_utc_now,
    )


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)
