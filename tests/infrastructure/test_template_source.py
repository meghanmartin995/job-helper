"""Pruebas de FileTemplateSource y TemplateLoadError (CB-03).

Todo ocurre en un directorio temporal con datos ficticios.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from job_helper.application.template_source import TemplateSource
from job_helper.infrastructure.storage.template import (
    FileTemplateSource,
    TemplateLoadError,
)

_CV = "# Ada Martín\n\n## Experiencia\n\n- Python en Ejemplo Software.\n"


def test_cumple_el_puerto(tmp_path: Path) -> None:
    assert isinstance(FileTemplateSource(tmp_path / "cv.md"), TemplateSource)


def test_devuelve_el_texto_en_utf8(tmp_path: Path) -> None:
    path = tmp_path / "cv.md"
    path.write_text(_CV, encoding="utf-8")

    assert FileTemplateSource(path).load() == _CV


def test_modelo_ausente_nombra_la_ruta(tmp_path: Path) -> None:
    path = tmp_path / "cv.md"

    with pytest.raises(TemplateLoadError) as exc_info:
        FileTemplateSource(path).load()

    assert exc_info.value.path == path
    assert str(path) in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, OSError)


def test_modelo_ilegible_nombra_la_ruta(tmp_path: Path) -> None:
    path = tmp_path / "cover-letter.md"
    path.write_bytes(b"\xff\xfe\xfa no es utf-8")

    with pytest.raises(TemplateLoadError) as exc_info:
        FileTemplateSource(path).load()

    assert str(path) in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)


@pytest.mark.parametrize("text", ["", "  \n\t\n"], ids=["vacio", "espacios"])
def test_modelo_vacio_nombra_la_ruta(tmp_path: Path, text: str) -> None:
    path = tmp_path / "cv.md"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(TemplateLoadError) as exc_info:
        FileTemplateSource(path).load()

    assert exc_info.value.path == path
    assert str(path) in str(exc_info.value)
