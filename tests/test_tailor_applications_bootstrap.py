"""Pruebas de la composición `build_tailor_applications_service`.

Mem0 y el generador de OpenCode se sustituyen por dobles: ninguna prueba llama a
la API, a Qdrant ni a la red. Los modelos y la carpeta de datos viven en
`tmp_path`. `AiSettings` es el real, porque valida sin red. Datos ficticios.
"""

from __future__ import annotations

import importlib
import inspect
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from job_helper import bootstrap
from job_helper.application.tailor_applications import (
    TailorApplicationsCommand,
    TailoredApplication,
    TailoringFailure,
)
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.tailoring_prompt import TailoringPrompt
from job_helper.infrastructure.ai.semantic_memory import AiSettings
from job_helper.infrastructure.storage.template import TemplateLoadError
from job_helper.shared.errors import REASONS

tailor_module = importlib.import_module("job_helper.bootstrap.tailor_applications")

FAKE_KEY = "clave-ficticia-no-real-10"
CV_TEXT = "# Ada Martín\n\n## Experiencia\n\n- Backend con Python.\n"
LETTER_TEXT = "Hola, equipo de [Empresa]:\n\nOs escribo por [Puesto].\n"
TITLE = "Backend Developer"
COMPANY = "Ejemplo Software"


def _ai() -> AiSettings:
    return AiSettings(base_url="https://api.opencode.test/v1", api_key=FAKE_KEY)


class FakeMem0:
    """Doble de Mem0 con una oferta guardada hace un día."""

    def __init__(self) -> None:
        saved_at = datetime.now(timezone.utc) - timedelta(days=1)
        self.items = [
            {
                "id": "mem-1",
                "memory": f"Título: {TITLE}\nDescripción: Buscamos backend con Python.",
                "metadata": {
                    "linkedin_id": "4001",
                    "company": COMPANY,
                    "saved_at": saved_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
            }
        ]

    def get_all(self, **_: Any) -> dict[str, Any]:
        return {"results": list(self.items)}


class FakeGenerator:
    """Doble de `OpenCodeChatGenerator`."""

    instances: list[FakeGenerator] = []

    def __init__(self, settings: Any, **_: Any) -> None:
        self.settings = settings
        self.prompts: list[TailoringPrompt] = []
        FakeGenerator.instances.append(self)

    def generate(self, prompt: TailoringPrompt) -> str:
        self.prompts.append(prompt)
        if "Carta modelo:" in prompt.content:
            return f"Hola, equipo de {COMPANY}:\n\nOs escribo por {TITLE}.\n"
        return CV_TEXT


@pytest.fixture(autouse=True)
def fakes(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    FakeGenerator.instances = []
    calls: list[dict[str, Any]] = []

    def fake_build(ai: AiSettings, *, data_dir: Path) -> FakeMem0:
        calls.append({"ai": ai, "data_dir": data_dir})
        return FakeMem0()

    monkeypatch.setattr(tailor_module, "OpenCodeChatGenerator", FakeGenerator)
    monkeypatch.setattr(tailor_module, "build_mem0_memory", fake_build)
    return calls


@pytest.fixture
def paths(tmp_path: Path) -> dict[str, Path]:
    cv_path = tmp_path / "cv.md"
    cover_letter_path = tmp_path / "cover-letter.md"
    cv_path.write_text(CV_TEXT, encoding="utf-8")
    cover_letter_path.write_text(LETTER_TEXT, encoding="utf-8")
    return {
        "cv_path": cv_path,
        "cover_letter_path": cover_letter_path,
        "data_dir": tmp_path / "data",
    }


def _service(paths: dict[str, Path]) -> Any:
    return bootstrap.build_tailor_applications_service(ai=_ai(), **paths)


def test_firma_nueva_y_exportaciones() -> None:
    """RF-13: firma con `data_dir`; `tailor_shortlist_applications` desaparece."""
    params = inspect.signature(bootstrap.build_tailor_applications_service).parameters
    assert list(params) == ["cv_path", "cover_letter_path", "data_dir", "ai"]
    assert "build_tailor_applications_service" in bootstrap.__all__
    assert "tailor_shortlist_applications" not in bootstrap.__all__
    assert not hasattr(bootstrap, "tailor_shortlist_applications")
    assert not hasattr(tailor_module, "tailor_shortlist_applications")


def test_construir_no_lee_modelos_ni_genera(
    paths: dict[str, Path], fakes: list[dict[str, Any]]
) -> None:
    paths["cv_path"].unlink()

    _service(paths)

    assert FakeGenerator.instances[0].prompts == []
    assert fakes[0]["data_dir"] == paths["data_dir"].resolve()
    assert not (paths["data_dir"] / "applications").exists()


def test_composicion_escribe_solo_el_cv(paths: dict[str, Path]) -> None:
    """RF-06 por la composición: `data_dir/applications/<id>/cv.md`."""
    report = _service(paths)(
        TailorApplicationsCommand(
            linkedin_ids=("4001", "desconocido"), document=ApplicationDocument.CV
        )
    )

    (result,) = report.results
    assert isinstance(result, TailoredApplication)
    folder = paths["data_dir"].resolve() / "applications" / "4001"
    assert result.path == folder / "cv.md"
    assert result.path.read_text(encoding="utf-8").strip() == CV_TEXT.strip()
    assert [p.name for p in folder.iterdir()] == ["cv.md"]
    assert report.unknown_ids == ("desconocido",)
    assert FakeGenerator.instances[0].settings.api_key == FAKE_KEY


def test_composicion_cv_sin_carta_modelo(paths: dict[str, Path]) -> None:
    """RF-09: el CV no necesita `cover-letter.md`."""
    paths["cover_letter_path"].unlink()

    report = _service(paths)(
        TailorApplicationsCommand(
            linkedin_ids=("4001",), document=ApplicationDocument.CV
        )
    )

    assert isinstance(report.results[0], TailoredApplication)


def test_composicion_escribe_solo_la_carta(paths: dict[str, Path]) -> None:
    report = _service(paths)(
        TailorApplicationsCommand(
            linkedin_ids=("4001",), document=ApplicationDocument.COVER_LETTER
        )
    )

    (result,) = report.results
    assert isinstance(result, TailoredApplication)
    folder = paths["data_dir"].resolve() / "applications" / "4001"
    assert result.path == folder / "cover-letter.md"
    assert COMPANY in result.path.read_text(encoding="utf-8")
    assert [p.name for p in folder.iterdir()] == ["cover-letter.md"]


@pytest.mark.parametrize(
    ("missing", "document"),
    [
        ("cv_path", ApplicationDocument.CV),
        ("cv_path", ApplicationDocument.COVER_LETTER),
        ("cover_letter_path", ApplicationDocument.COVER_LETTER),
    ],
    ids=["cv-sin-cv", "carta-sin-cv", "carta-sin-carta"],
)
def test_modelo_ausente_nombra_la_ruta(
    paths: dict[str, Path], missing: str, document: ApplicationDocument
) -> None:
    """CB-07: el error del adaptador nombra la ruta y no genera nada."""
    paths[missing].unlink()

    with pytest.raises(TemplateLoadError) as excinfo:
        _service(paths)(
            TailorApplicationsCommand(linkedin_ids=("4001",), document=document)
        )

    assert excinfo.value.path == paths[missing]
    assert str(paths[missing]) in str(excinfo.value)
    assert FakeGenerator.instances[0].prompts == []
    assert not (paths["data_dir"] / "applications").exists()


class RequirementGenerator(FakeGenerator):
    """Añade al texto un requisito de la oferta que no está en los modelos."""

    def generate(self, prompt: TailoringPrompt) -> str:
        return super().generate(prompt) + "\nDespliegues con Kubernetes.\n"


@pytest.mark.parametrize(
    "document",
    [ApplicationDocument.CV, ApplicationDocument.COVER_LETTER],
    ids=["cv", "carta"],
)
def test_composicion_senala_requisito_de_la_oferta_ausente_de_los_modelos(
    paths: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    document: ApplicationDocument,
) -> None:
    """La descripción pide Kubernetes; no respalda ni el CV ni la carta."""
    monkeypatch.setattr(tailor_module, "OpenCodeChatGenerator", RequirementGenerator)
    original = FakeMem0.__init__

    def with_requirement(self: FakeMem0) -> None:
        original(self)
        self.items[0]["memory"] = f"Título: {TITLE}\nDescripción: Pedimos Kubernetes."

    monkeypatch.setattr(FakeMem0, "__init__", with_requirement)

    report = _service(paths)(
        TailorApplicationsCommand(linkedin_ids=("4001",), document=document)
    )

    (result,) = report.results
    assert isinstance(result, TailoringFailure)
    assert result.message == REASONS["unsupported_claims"].message
    assert result.unsupported == ("Kubernetes",)
    (prompt,) = FakeGenerator.instances[0].prompts
    assert "Pedimos Kubernetes." in prompt.content
    assert not (paths["data_dir"] / "applications").exists()
