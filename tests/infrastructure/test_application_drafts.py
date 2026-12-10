"""Pruebas de FileApplicationDraftStore (escenarios 14 y 15).

Todo ocurre en un directorio temporal con datos ficticios.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from job_helper.application.application_draft_store import (
    ApplicationDraftStore,
    ApplicationDraftStoreError,
)
from job_helper.domain.application_document import ApplicationDocument
from job_helper.infrastructure.storage.application_drafts import (
    FileApplicationDraftStore,
)

CV = ApplicationDocument.CV
LETTER = ApplicationDocument.COVER_LETTER

_CV = "# Ada Martín\n\nDesarrolladora con Python en Ejemplo Software. Ñandú.\n"
_LETTER = "Hola, equipo de Acme Cloud S.L.:\n\nOs escribo por el puesto.\n"

_UNSAFE_IDS = ["", "a/b", "..", ".", "../fuera", "a\\b", "a.b", " 123", "123\n", "ñ1"]


def test_cumple_el_puerto(tmp_path: Path) -> None:
    assert isinstance(FileApplicationDraftStore(tmp_path), ApplicationDraftStore)


@pytest.mark.parametrize(
    ("document", "name", "text"),
    [(CV, "cv.md", _CV), (LETTER, "cover-letter.md", _LETTER)],
    ids=["cv", "carta"],
)
def test_guarda_el_documento_en_utf8(
    tmp_path: Path, document: ApplicationDocument, name: str, text: str
) -> None:
    root = tmp_path / "applications"

    path = FileApplicationDraftStore(root).save(
        linkedin_id="4099887766", document=document, text=text
    )

    assert path == root / "4099887766" / name
    assert path.read_bytes() == text.encode("utf-8")
    assert [p.name for p in (root / "4099887766").iterdir()] == [name]


@pytest.mark.parametrize(
    ("document", "changed", "kept"),
    [(CV, "cv.md", "cover-letter.md"), (LETTER, "cover-letter.md", "cv.md")],
    ids=["cv", "carta"],
)
def test_guarda_un_documento_sin_tocar_el_otro(
    tmp_path: Path, document: ApplicationDocument, changed: str, kept: str
) -> None:
    """Escenario 15: cambia solo el fichero del documento y devuelve su ruta."""
    folder = tmp_path / "abc_1-2"
    folder.mkdir()
    (folder / "cv.md").write_text("cv antiguo largo largo", encoding="utf-8")
    (folder / "cover-letter.md").write_text("carta antigua", encoding="utf-8")
    kept_before = (folder / kept).read_bytes()

    path = FileApplicationDraftStore(tmp_path).save(
        linkedin_id="abc_1-2", document=document, text="nuevo"
    )

    assert path == folder / changed
    assert path.read_text(encoding="utf-8") == "nuevo"
    assert (folder / kept).read_bytes() == kept_before


@pytest.mark.parametrize("linkedin_id", _UNSAFE_IDS)
@pytest.mark.parametrize("document", [CV, LETTER], ids=["cv", "carta"])
def test_rechaza_id_inseguro(
    tmp_path: Path, linkedin_id: str, document: ApplicationDocument
) -> None:
    """Escenario 15: un ID inseguro lanza el error del almacén sin escribir."""
    root = tmp_path / "applications"

    with pytest.raises(ApplicationDraftStoreError) as exc_info:
        FileApplicationDraftStore(root).save(
            linkedin_id=linkedin_id, document=document, text=_CV
        )

    assert _CV not in exc_info.value.message
    assert list(tmp_path.rglob("*")) == []


def test_fallo_de_disco_encadena_la_causa(tmp_path: Path) -> None:
    root = tmp_path / "applications"
    root.write_text("no es una carpeta", encoding="utf-8")

    with pytest.raises(ApplicationDraftStoreError) as exc_info:
        FileApplicationDraftStore(root).save(
            linkedin_id="4099887766", document=CV, text=_CV
        )

    error = exc_info.value
    assert isinstance(error.__cause__, OSError)
    assert _CV not in error.message


def test_find_drafts(tmp_path: Path) -> None:
    """Escenario 14: el primero solo con CV, el segundo sin nada."""
    root = tmp_path / "applications"
    (root / "5001").mkdir(parents=True)
    (root / "5001" / "cv.md").write_text(_CV, encoding="utf-8")
    store = FileApplicationDraftStore(root)

    assert store.find_drafts("5001") == frozenset({CV})
    assert store.find_drafts("5002") == frozenset()


def test_find_drafts_con_los_dos_documentos(tmp_path: Path) -> None:
    store = FileApplicationDraftStore(tmp_path)
    store.save(linkedin_id="5003", document=CV, text=_CV)
    store.save(linkedin_id="5003", document=LETTER, text=_LETTER)

    assert store.find_drafts("5003") == frozenset({CV, LETTER})


def test_find_drafts_ignora_una_carpeta_con_el_nombre_del_fichero(
    tmp_path: Path,
) -> None:
    (tmp_path / "5004" / "cv.md").mkdir(parents=True)

    assert FileApplicationDraftStore(tmp_path).find_drafts("5004") == frozenset()


@pytest.mark.parametrize("linkedin_id", _UNSAFE_IDS)
def test_find_drafts_id_inseguro_no_sale_de_la_carpeta(
    tmp_path: Path, linkedin_id: str
) -> None:
    """Escenario 14: un ID con `/`, `..` o vacío no tiene documentos.

    Hay un `cv.md` justo fuera de la carpeta y otro en la propia raíz: ninguno
    cuenta.
    """
    root = tmp_path / "applications"
    root.mkdir()
    (root / "cv.md").write_text(_CV, encoding="utf-8")
    (tmp_path / "cv.md").write_text(_CV, encoding="utf-8")
    (tmp_path / "fuera").mkdir()
    (tmp_path / "fuera" / "cv.md").write_text(_CV, encoding="utf-8")

    assert FileApplicationDraftStore(root).find_drafts(linkedin_id) == frozenset()
