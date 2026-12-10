"""Pruebas de la composición `tailor_shortlist_applications` (escenarios 13 a 15).

El generador de OpenCode se sustituye por un doble: ninguna prueba llama a la
API ni a la red. Los modelos y la carpeta de candidaturas viven en `tmp_path`.
`AiSettings` es el real, porque valida sin red, y el entorno se pasa por
parámetro. Datos ficticios.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

from job_helper import bootstrap
from job_helper.application.tailor_applications import (
    TailoredApplication,
    TailoringReport,
)
from job_helper.domain.fit_score import FitScore
from job_helper.domain.modality import Modality
from job_helper.domain.shortlist import ScoredOffer, Shortlist
from job_helper.domain.tailoring_prompt import TailoringPrompt

tailor_module = importlib.import_module("job_helper.bootstrap.tailor_applications")
DailyShortlistError = importlib.import_module(
    "job_helper.bootstrap.list_daily_shortlist"
).DailyShortlistError

FAKE_KEY = "clave-ficticia-no-real-8"
SECRET = "secreto-ficticio-8-en-error-tecnico"
GENERIC_MESSAGE = (
    "No se pudo adaptar el CV y la carta por un error técnico. "
    "Revisa la configuración local y vuelve a intentarlo."
)
CV_TEXT = "# Ada Martín\n\n## Experiencia\n\n- Backend con Python.\n"
LETTER_TEXT = "Hola, equipo de [Empresa]:\n\nOs escribo por [Puesto].\n"


def _environ() -> dict[str, str]:
    return {
        "OPENCODE_BASE_URL": "https://api.opencode.test/v1",
        "OPENCODE_API_KEY": FAKE_KEY,
    }


def _offer() -> ScoredOffer:
    return ScoredOffer(
        linkedin_id="4001",
        title="Backend Developer",
        company="Ejemplo Software",
        modality=Modality.REMOTE,
        url="https://www.linkedin.test/jobs/4001",
        location=None,
        company_trust_signals=(),
        company_size=None,
        fit=FitScore(
            stack_fit=80,
            seniority=70,
            modality_and_location=60,
            salary=50,
            company_trust=40,
            company_size=30,
            total=70,
        ),
        description="Buscamos backend con Python.",
    )


class FakeGenerator:
    """Doble de `OpenCodeChatGenerator`: devuelve un CV y luego una carta."""

    instances: list[FakeGenerator] = []

    def __init__(self, settings: Any, **_: Any) -> None:
        self.settings = settings
        self.prompts: list[TailoringPrompt] = []
        FakeGenerator.instances.append(self)

    def generate(self, prompt: TailoringPrompt) -> str:
        self.prompts.append(prompt)
        if len(self.prompts) % 2:
            return CV_TEXT
        return (
            "Hola, equipo de Ejemplo Software:\n\nOs escribo por Backend Developer.\n"
        )


@pytest.fixture(autouse=True)
def fake_generator(monkeypatch: pytest.MonkeyPatch) -> type[FakeGenerator]:
    FakeGenerator.instances = []
    monkeypatch.setattr(tailor_module, "OpenCodeChatGenerator", FakeGenerator)
    return FakeGenerator


@pytest.fixture
def paths(tmp_path: Path) -> dict[str, Path]:
    cv_path = tmp_path / "cv.md"
    cover_letter_path = tmp_path / "cover-letter.md"
    cv_path.write_text(CV_TEXT, encoding="utf-8")
    cover_letter_path.write_text(LETTER_TEXT, encoding="utf-8")
    return {
        "cv_path": cv_path,
        "cover_letter_path": cover_letter_path,
        "applications_dir": tmp_path / "data" / "applications",
    }


def _run(paths: dict[str, Path], environ: dict[str, str]) -> TailoringReport:
    return bootstrap.tailor_shortlist_applications(
        shortlist=Shortlist(offers=(_offer(),)),
        environ=environ,
        **paths,
    )


def _generated_calls() -> int:
    return sum(len(generator.prompts) for generator in FakeGenerator.instances)


def test_bootstrap_exporta_las_dos_entradas() -> None:
    """RF-11: `job_helper.bootstrap` ofrece las dos funciones."""
    assert "tailor_shortlist_applications" in bootstrap.__all__
    assert "build_tailor_applications_service" in bootstrap.__all__
    assert bootstrap.tailor_shortlist_applications is (
        tailor_module.tailor_shortlist_applications
    )


def test_composicion_escribe_cv_y_carta(paths: dict[str, Path]) -> None:
    """RF-03 por la composición: escribe en `<applications_dir>/<id>/`."""
    report = _run(paths, _environ())

    (result,) = report.results
    assert isinstance(result, TailoredApplication)
    folder = paths["applications_dir"].resolve() / "4001"
    assert result.cv_path == folder / "cv.md"
    assert result.cover_letter_path == folder / "cover-letter.md"
    assert result.cv_path.read_text(encoding="utf-8").strip() == CV_TEXT.strip()
    assert "Ejemplo Software" in result.cover_letter_path.read_text(encoding="utf-8")
    assert FakeGenerator.instances[0].settings.api_key == FAKE_KEY


@pytest.mark.parametrize("state", ["ausente", "vacio"])
def test_modelo_ausente_nombra_el_fichero(paths: dict[str, Path], state: str) -> None:
    """Escenario 13: falta `cv.md` o está vacío; el error lo nombra y no genera."""
    if state == "ausente":
        paths["cv_path"].unlink()
    else:
        paths["cv_path"].write_text("  \n", encoding="utf-8")

    with pytest.raises(DailyShortlistError) as excinfo:
        _run(paths, _environ())

    assert "cv.md" in excinfo.value.message
    assert _generated_calls() == 0
    assert not paths["applications_dir"].exists()


def test_ajustes_ausentes_no_generan(
    paths: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Escenario 14: sin `OPENCODE_API_KEY`, no se leen los modelos ni se genera."""
    loaded: list[Path] = []
    real_source = tailor_module.FileTemplateSource

    class RecordingSource(real_source):  # type: ignore[misc, valid-type]
        def load(self) -> str:
            loaded.append(self._path)
            return super().load()

    monkeypatch.setattr(tailor_module, "FileTemplateSource", RecordingSource)
    environ = _environ()
    del environ["OPENCODE_API_KEY"]

    with pytest.raises(DailyShortlistError) as excinfo:
        _run(paths, environ)

    assert "OPENCODE_API_KEY" in excinfo.value.message
    assert loaded == []
    assert FakeGenerator.instances == []
    assert not paths["applications_dir"].exists()


def test_error_tecnico_mensaje_generico(
    paths: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Escenario 15: un error no previsto sale con texto genérico, sin la causa."""
    cause = RuntimeError(f"fallo con {SECRET} y {FAKE_KEY}")

    def broken_service(**_: Any) -> Any:
        def execute(_command: Any) -> TailoringReport:
            raise cause

        return execute

    monkeypatch.setattr(tailor_module, "tailor_applications", broken_service)

    with pytest.raises(DailyShortlistError) as excinfo:
        _run(paths, _environ())

    assert excinfo.value.message == GENERIC_MESSAGE
    assert str(excinfo.value) == GENERIC_MESSAGE
    assert SECRET not in str(excinfo.value)
    assert FAKE_KEY not in str(excinfo.value)
    assert excinfo.value.__cause__ is cause


def test_informe_no_lleva_clave_ni_textos(paths: dict[str, Path]) -> None:
    """RNF-05: el `repr` del informe no trae la clave ni el texto del CV."""
    report = _run(paths, _environ())

    assert FAKE_KEY not in repr(report)
    assert CV_TEXT not in repr(report)
