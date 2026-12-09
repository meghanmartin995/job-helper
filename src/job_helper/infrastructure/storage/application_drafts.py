"""Candidaturas generadas: `cv.md` y `cover-letter.md` por oferta, en `data/`."""

from __future__ import annotations

import re
from pathlib import Path

from job_helper.application.application_draft_store import (
    ApplicationDraftStoreError,
    SavedApplication,
)

CV_FILE = "cv.md"
COVER_LETTER_FILE = "cover-letter.md"

_SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")


class FileApplicationDraftStore:
    """Satisface el puerto `ApplicationDraftStore` en `<root>/<linkedin_id>/`."""

    def __init__(self, root: str | Path = "data/applications") -> None:
        self._root = Path(root)

    def save(self, *, linkedin_id: str, cv: str, cover_letter: str) -> SavedApplication:
        if _SAFE_ID.fullmatch(linkedin_id) is None:
            raise ApplicationDraftStoreError(
                message="El ID de la oferta no es válido para nombrar su carpeta."
            )

        folder = self._root / linkedin_id
        cv_path = folder / CV_FILE
        cover_letter_path = folder / COVER_LETTER_FILE
        try:
            folder.mkdir(parents=True, exist_ok=True)
            cv_path.write_text(cv, encoding="utf-8")
            cover_letter_path.write_text(cover_letter, encoding="utf-8")
        except OSError as cause:
            raise ApplicationDraftStoreError(
                message=f"No se pudo guardar la candidatura en {folder}.",
                cause=cause,
            ) from cause

        return SavedApplication(cv_path=cv_path, cover_letter_path=cover_letter_path)
