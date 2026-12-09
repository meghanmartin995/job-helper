"""Pruebas de FileApplicationDraftStore (escenario 12, CB-06 y CB-07).

Todo ocurre en un directorio temporal con datos ficticios.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from job_helper.application.application_draft_store import (
    ApplicationDraftStore,
    ApplicationDraftStoreError,
    SavedApplication,
)
from job_helper.infrastructure.storage.application_drafts import (
    FileApplicationDraftStore,
)

_CV = "# Ada Martín\n\nDesarrolladora con Python en Ejemplo Software. Ñandú.\n"
_LETTER = "Hola, equipo de Acme Cloud S.L.:\n\nOs escribo por el puesto.\n"


def test_cumple_el_puerto(tmp_path: Path) -> None:
    assert isinstance(FileApplicationDraftStore(tmp_path), ApplicationDraftStore)


def test_guarda_cv_y_carta(tmp_path: Path) -> None:
    root = tmp_path / "applications"

    saved = FileApplicationDraftStore(root).save(
        linkedin_id="4099887766", cv=_CV, cover_letter=_LETTER
    )

    assert saved == SavedApplication(
        cv_path=root / "4099887766" / "cv.md",
        cover_letter_path=root / "4099887766" / "cover-letter.md",
    )
    assert saved.cv_path.read_bytes() == _CV.encode("utf-8")
    assert saved.cover_letter_path.read_bytes() == _LETTER.encode("utf-8")


def test_sustituye_los_ficheros_que_habia(tmp_path: Path) -> None:
    store = FileApplicationDraftStore(tmp_path)
    store.save(linkedin_id="abc_1-2", cv="antiguo largo largo", cover_letter="antigua")

    saved = store.save(linkedin_id="abc_1-2", cv=_CV, cover_letter=_LETTER)

    assert saved.cv_path.read_text(encoding="utf-8") == _CV
    assert saved.cover_letter_path.read_text(encoding="utf-8") == _LETTER


@pytest.mark.parametrize(
    "linkedin_id",
    ["", "a/b", "..", ".", "../fuera", "a\\b", "a.b", " 123", "123\n", "ñ1"],
)
def test_rechaza_id_inseguro(tmp_path: Path, linkedin_id: str) -> None:
    root = tmp_path / "applications"

    with pytest.raises(ApplicationDraftStoreError) as exc_info:
        FileApplicationDraftStore(root).save(
            linkedin_id=linkedin_id, cv=_CV, cover_letter=_LETTER
        )

    assert _CV not in exc_info.value.message
    assert list(tmp_path.rglob("*")) == []


def test_fallo_de_disco_encadena_la_causa(tmp_path: Path) -> None:
    root = tmp_path / "applications"
    root.write_text("no es una carpeta", encoding="utf-8")

    with pytest.raises(ApplicationDraftStoreError) as exc_info:
        FileApplicationDraftStore(root).save(
            linkedin_id="4099887766", cv=_CV, cover_letter=_LETTER
        )

    error = exc_info.value
    assert isinstance(error.__cause__, OSError)
    assert _CV not in error.message
    assert _LETTER not in error.message
