"""Pruebas de las entradas del notebook para ofertas guardadas (escenario 17).

Mem0 y el generador de OpenCode se sustituyen por dobles: ninguna prueba llama a
la API, a Qdrant ni a la red. El almacén de estado es el SQLite real en
`tmp_path`. `AiSettings` es el real y el entorno se pasa por parámetro. Datos
ficticios.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from job_helper import bootstrap
from job_helper.application.list_saved_offers import SavedOfferEntry
from job_helper.application.mark_saved_offers import MarkedOffers
from job_helper.application.tailor_applications import TailoredApplication
from job_helper.domain.offer_state import OfferState
from job_helper.domain.tailoring_prompt import TailoringPrompt
from job_helper.infrastructure.ai.offer_state import SqliteOfferStateStore

saved_module = importlib.import_module("job_helper.bootstrap.saved_offers")
tailor_module = importlib.import_module("job_helper.bootstrap.tailor_applications")
DailyShortlistError = bootstrap.DailyShortlistError

FAKE_KEY = "clave-ficticia-no-real-10b"
SECRET = "secreto-ficticio-10-en-error-tecnico"
DESCRIPTION = "DESCRIPCION-FICTICIA-PRIVADA con Python."
CV_TEXT = "# Ada Martín\n\n## Experiencia\n\n- Backend con Python.\n"
LETTER_TEXT = "Hola, equipo de [Empresa]:\n\nOs escribo por [Puesto].\n"
ENTRIES = (
    "list_saved_offers",
    "mark_offers_seen",
    "mark_offers_discarded",
    "tailor_saved_cvs",
    "tailor_saved_cover_letters",
)
_TECHNICAL = "Comprueba el .env y que Qdrant está en marcha"


def _environ() -> dict[str, str]:
    return {
        "OPENCODE_BASE_URL": "https://api.opencode.test/v1",
        "OPENCODE_API_KEY": FAKE_KEY,
    }


def _item(linkedin_id: str, days_ago: int) -> dict[str, Any]:
    saved_at = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return {
        "id": f"mem-{linkedin_id}",
        "memory": f"Título: Puesto {linkedin_id}\nDescripción: {DESCRIPTION}",
        "metadata": {
            "linkedin_id": linkedin_id,
            "company": f"Empresa {linkedin_id}",
            "saved_at": saved_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    }


class FakeMem0:
    """Doble de Mem0: dos ofertas guardadas y una bloqueada."""

    def __init__(self) -> None:
        self.items = [_item("5001", 1), _item("5002", 3), _item("5009", 45)]

    def get_all(self, **_: Any) -> dict[str, Any]:
        return {"results": list(self.items)}


class FakeGenerator:
    instances: list[FakeGenerator] = []

    def __init__(self, settings: Any, **_: Any) -> None:
        self.prompts: list[TailoringPrompt] = []
        FakeGenerator.instances.append(self)

    def generate(self, prompt: TailoringPrompt) -> str:
        self.prompts.append(prompt)
        if "Carta modelo:" in prompt.content:
            return "Hola, equipo de Empresa 5001:\n\nOs escribo por Puesto 5001.\n"
        return CV_TEXT


class RecordingStateStore(SqliteOfferStateStore):
    instances: list[RecordingStateStore] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.closed = False
        RecordingStateStore.instances.append(self)

    def close(self) -> None:
        self.closed = True
        super().close()


@pytest.fixture(autouse=True)
def fakes(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    FakeGenerator.instances = []
    RecordingStateStore.instances = []
    mem0_dirs: list[Path] = []

    def fake_build(ai: Any, *, data_dir: Path) -> FakeMem0:
        mem0_dirs.append(data_dir)
        return FakeMem0()

    for module in (saved_module, tailor_module):
        monkeypatch.setattr(module, "build_mem0_memory", fake_build)
    monkeypatch.setattr(tailor_module, "OpenCodeChatGenerator", FakeGenerator)
    monkeypatch.setattr(saved_module, "SqliteOfferStateStore", RecordingStateStore)
    return mem0_dirs


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "cv.md").write_text(CV_TEXT, encoding="utf-8")
    (tmp_path / "cover-letter.md").write_text(LETTER_TEXT, encoding="utf-8")
    return tmp_path


def _call(name: str, project: Path, environ: dict[str, str]) -> Any:
    kwargs: dict[str, Any] = {"environ": environ, "data_dir": project / "data"}
    if name != "list_saved_offers":
        kwargs["linkedin_ids"] = ["5001"]
    if name.startswith("tailor_"):
        kwargs["cv_path"] = project / "cv.md"
    if name == "tailor_saved_cover_letters":
        kwargs["cover_letter_path"] = project / "cover-letter.md"
    return getattr(bootstrap, name)(**kwargs)


def _states(project: Path) -> dict[str, OfferState]:
    store = SqliteOfferStateStore(project / "data" / "offer-state.sqlite")
    try:
        return dict(store.load_states())
    finally:
        store.close()


def _generated() -> int:
    return sum(len(g.prompts) for g in FakeGenerator.instances)


def test_bootstrap_exporta_las_cinco_entradas() -> None:
    """RF-13: las entradas del notebook están en `job_helper.bootstrap`."""
    for name in ENTRIES:
        assert name in bootstrap.__all__
        assert getattr(bootstrap, name) is getattr(saved_module, name)


def test_lista_en_tres_grupos(project: Path, fakes: list[Path]) -> None:
    store = SqliteOfferStateStore(project / "data" / "offer-state.sqlite")
    store.mark_state("5002", OfferState.REVISADO)
    store.close()
    (project / "data" / "applications" / "5001").mkdir(parents=True)
    (project / "data" / "applications" / "5001" / "cv.md").write_text("x")

    overview = _call("list_saved_offers", project, _environ())

    assert overview.new == (
        SavedOfferEntry(
            linkedin_id="5001",
            title="Puesto 5001",
            company="Empresa 5001",
            has_cv=True,
            has_cover_letter=False,
        ),
    )
    assert [e.linkedin_id for e in overview.seen] == ["5002"]
    assert overview.discarded == ()
    assert DESCRIPTION not in repr(overview)
    assert fakes == [(project / "data").resolve()]
    assert all(s.closed for s in RecordingStateStore.instances)


@pytest.mark.parametrize(
    ("entry", "state"),
    [
        ("mark_offers_seen", OfferState.REVISADO),
        ("mark_offers_discarded", OfferState.RECHAZADO),
    ],
)
def test_marcar_escribe_el_estado_de_las_guardadas(
    project: Path, entry: str, state: OfferState
) -> None:
    result = getattr(bootstrap, entry)(
        linkedin_ids=["5001", "5009", "x"],
        environ=_environ(),
        data_dir=project / "data",
    )

    assert result == MarkedOffers(marked=("5001",), unknown=("5009", "x"))
    assert _states(project) == {"5001": state}
    assert all(s.closed for s in RecordingStateStore.instances)


def test_cv_por_la_entrada(project: Path) -> None:
    """La entrada del CV no necesita `cover-letter.md`."""
    (project / "cover-letter.md").unlink()

    report = _call("tailor_saved_cvs", project, _environ())

    (result,) = report.results
    assert isinstance(result, TailoredApplication)
    assert result.path.name == "cv.md"
    assert not (result.path.parent / "cover-letter.md").exists()


def test_carta_por_la_entrada(project: Path) -> None:
    report = _call("tailor_saved_cover_letters", project, _environ())

    (result,) = report.results
    assert isinstance(result, TailoredApplication)
    assert result.path.name == "cover-letter.md"
    assert not (result.path.parent / "cv.md").exists()


@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("blank", ["ausente", "vacia"])
def test_sin_clave_nombra_la_variable_y_no_lee_nada(
    project: Path, fakes: list[Path], entry: str, blank: str
) -> None:
    """Escenario 17: sin `OPENCODE_API_KEY`, error antes de leer nada."""
    environ = _environ()
    if blank == "ausente":
        del environ["OPENCODE_API_KEY"]
    else:
        environ["OPENCODE_API_KEY"] = "  "

    with pytest.raises(DailyShortlistError) as excinfo:
        _call(entry, project, environ)

    assert "OPENCODE_API_KEY" in excinfo.value.message
    assert fakes == []
    assert RecordingStateStore.instances == []
    assert FakeGenerator.instances == []
    assert not (project / "data").exists()


@pytest.mark.parametrize(
    ("entry", "missing"),
    [
        ("tailor_saved_cvs", "cv.md"),
        ("tailor_saved_cover_letters", "cv.md"),
        ("tailor_saved_cover_letters", "cover-letter.md"),
    ],
)
def test_modelo_ausente_nombra_el_fichero(
    project: Path, entry: str, missing: str
) -> None:
    """Escenario 17 y CB-07: el mensaje nombra el fichero y no se genera nada."""
    (project / missing).unlink()

    with pytest.raises(DailyShortlistError) as excinfo:
        _call(entry, project, _environ())

    assert missing in excinfo.value.message
    assert _generated() == 0
    assert not (project / "data" / "applications").exists()


def _break(monkeypatch: pytest.MonkeyPatch, entry: str, cause: Exception) -> None:
    def broken(*_: Any, **__: Any) -> Callable[[Any], Any]:
        def execute(_command: Any) -> Any:
            raise cause

        return execute

    target = {
        "list_saved_offers": (saved_module, "list_saved_offers_case"),
        "mark_offers_seen": (saved_module, "mark_saved_offers"),
        "mark_offers_discarded": (saved_module, "mark_saved_offers"),
        "tailor_saved_cvs": (tailor_module, "tailor_applications"),
        "tailor_saved_cover_letters": (tailor_module, "tailor_applications"),
    }[entry]
    monkeypatch.setattr(*target, broken)


@pytest.mark.parametrize("entry", ENTRIES)
def test_error_tecnico_mensaje_generico_sin_causa(
    project: Path, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    """Escenario 17: un error no previsto sale con texto genérico."""
    cause = RuntimeError(f"fallo con {SECRET} y {FAKE_KEY} y {DESCRIPTION}")
    _break(monkeypatch, entry, cause)

    with pytest.raises(DailyShortlistError) as excinfo:
        _call(entry, project, _environ())

    message = excinfo.value.message
    assert str(excinfo.value) == message
    assert _TECHNICAL in message
    for private in (SECRET, FAKE_KEY, DESCRIPTION):
        assert private not in message
    assert excinfo.value.__cause__ is cause
    assert _generated() == 0
    assert all(s.closed for s in RecordingStateStore.instances)


@pytest.mark.parametrize("entry", ENTRIES)
def test_fallo_de_qdrant_es_tecnico(
    project: Path, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    """CB-06: Mem0 falla al listar; la entrada da el texto genérico."""

    class DownMem0:
        def get_all(self, **_: Any) -> Any:
            raise ConnectionError(f"qdrant caído {SECRET}")

    for module in (saved_module, tailor_module):
        monkeypatch.setattr(module, "build_mem0_memory", lambda *a, **k: DownMem0())

    with pytest.raises(DailyShortlistError) as excinfo:
        _call(entry, project, _environ())

    assert _TECHNICAL in excinfo.value.message
    assert SECRET not in excinfo.value.message
    assert _generated() == 0
    assert all(s.closed for s in RecordingStateStore.instances)


def test_mensajes_genericos_distintos_por_entrada(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    messages = set()
    for entry in ENTRIES:
        _break(monkeypatch, entry, RuntimeError("x"))
        with pytest.raises(DailyShortlistError) as excinfo:
            _call(entry, project, _environ())
        messages.add(excinfo.value.message)

    assert len(messages) == 4
