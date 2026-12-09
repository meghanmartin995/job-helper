"""Candidaturas generadas: `cv.md` y `cover-letter.md` por oferta, en `data/`."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from job_helper.application.application_draft_store import ApplicationDraftStoreError
from job_helper.domain.application_document import ApplicationDocument

CV_FILE = "cv.md"
COVER_LETTER_FILE = "cover-letter.md"

_FILE_BY_DOCUMENT: Final = {
    ApplicationDocument.CV: CV_FILE,
    ApplicationDocument.COVER_LETTER: COVER_LETTER_FILE,
}

_SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")


class FileApplicationDraftStore:
    """Satisface el puerto `ApplicationDraftStore` en `<root>/<linkedin_id>/`."""

    def __init__(self, root: str | Path = "data/applications") -> None:
        self._root = Path(root)

    def save(
        self, *, linkedin_id: str, document: ApplicationDocument, text: str
    ) -> Path:
        """Escribe solo el fichero de `document` y devuelve su ruta."""
        if not _is_safe_id(linkedin_id):
            raise ApplicationDraftStoreError(
                message="El ID de la oferta no es válido para nombrar su carpeta."
            )

        folder = self._root / linkedin_id
        path = folder / _FILE_BY_DOCUMENT[ApplicationDocument(document)]
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        except OSError as cause:
            raise ApplicationDraftStoreError(
                message=f"No se pudo guardar la candidatura en {folder}.",
                cause=cause,
            ) from cause

        return path

    def find_drafts(self, linkedin_id: str) -> frozenset[ApplicationDocument]:
        """Documentos cuyo fichero existe. Un ID inseguro no toca el disco."""
        if not _is_safe_id(linkedin_id):
            return frozenset()
        folder = self._root / linkedin_id
        return frozenset(
            document
            for document, name in _FILE_BY_DOCUMENT.items()
            if (folder / name).is_file()
        )


def _is_safe_id(linkedin_id: str) -> bool:
    return _SAFE_ID.fullmatch(linkedin_id) is not None
