"""Pruebas del notebook `notebooks/daily_shortlist.ipynb`.

El notebook se prueba de dos formas: su JSON y sus imports se leen como texto y
con `ast`, y sus celdas de código se ejecutan con un `job_helper.bootstrap`
falso. Así no se abre Chrome, ni Qdrant, ni LinkedIn, y la salida se compara
con lo que el notebook imprime.
"""

from __future__ import annotations

import ast
import importlib
import json
import os
import sys
import types
from pathlib import Path
from typing import Any

import pytest

import job_helper
from job_helper.application.browser_session import BrowserSessionError
from job_helper.application.list_saved_offers import (
    SavedOfferEntry,
    SavedOffersOverview,
)
from job_helper.application.mark_saved_offers import MarkedOffers
from job_helper.application.tailor_applications import (
    TailoredApplication,
    TailoringFailure,
    TailoringReport,
)
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.fit_score import FitScore
from job_helper.domain.job_offer import AnnualSalary
from job_helper.domain.modality import Modality
from job_helper.domain.shortlist import ScoredOffer, Shortlist
from job_helper.shared.errors import REASONS

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = REPO_ROOT / "notebooks" / "daily_shortlist.ipynb"
GENERIC_MESSAGE = (
    "No se pudo listar las ofertas por un error técnico. "
    "Revisa la configuración local y vuelve a intentarlo."
)
SECRET = "secreto-ficticio-28-en-error-tecnico"
SUBSCORE_LABELS = (
    "Encaje del stack",
    "Nivel de seniority",
    "Modalidad y ubicación",
    "Salario",
    "Confianza de la empresa",
    "Tamaño de empresa",
)

real_bootstrap = importlib.import_module("job_helper.bootstrap.list_daily_shortlist")


def _load_notebook() -> dict[str, Any]:
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))


def _code_cells() -> list[dict[str, Any]]:
    return [cell for cell in _load_notebook()["cells"] if cell["cell_type"] == "code"]


def _source(cell: dict[str, Any]) -> str:
    return "".join(cell["source"])


def _offer(position: int, total: int) -> ScoredOffer:
    fit = FitScore(
        stack_fit=80,
        seniority=70,
        modality_and_location=60,
        salary=50,
        company_trust=40,
        company_size=30,
        total=total,
    )
    return ScoredOffer(
        linkedin_id=f"id-{position}",
        title=f"Oferta {position}",
        company=f"Empresa {position}",
        modality=Modality.REMOTE,
        url=f"https://www.linkedin.test/jobs/{position}",
        location="Madrid" if position % 2 else None,
        company_trust_signals=("verified_page", "company_age"),
        company_size=(10, 50),
        fit=fit,
    )


SAVED_OFFER_ENTRIES = (
    "list_saved_offers",
    "mark_offers_seen",
    "mark_offers_discarded",
    "tailor_saved_cvs",
    "tailor_saved_cover_letters",
)


class FakeBootstrap:
    """Doble de `job_helper.bootstrap`: registra llamadas y lanza errores."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.result: Shortlist = Shortlist(offers=())
        self.error: BaseException | None = None
        self.first_login_calls: list[object] = []
        self.first_login_error: BaseException | None = None
        self.entry_calls: dict[str, list[dict[str, Any]]] = {
            name: [] for name in SAVED_OFFER_ENTRIES
        }
        self.entry_results: dict[str, Any] = {
            "list_saved_offers": SavedOffersOverview(new=(), seen=(), discarded=()),
            "mark_offers_seen": MarkedOffers(marked=(), unknown=()),
            "mark_offers_discarded": MarkedOffers(marked=(), unknown=()),
            "tailor_saved_cvs": TailoringReport(results=()),
            "tailor_saved_cover_letters": TailoringReport(results=()),
        }
        self.entry_errors: dict[str, BaseException] = {}
        self._call_order: list[str] = []

    def list_daily_shortlist(self, **kwargs: Any) -> Shortlist:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result

    def first_login(self) -> None:
        self.first_login_calls.append(object())
        if self.first_login_error is not None:
            raise self.first_login_error

    def _entry(self, name: str) -> Any:
        def call(**kwargs: Any) -> Any:
            self.entry_calls[name].append(kwargs)
            if name not in self._call_order:
                self._call_order.append(name)
            if name in self.entry_errors:
                raise self.entry_errors[name]
            return self.entry_results[name]

        return call

    def called_entries(self) -> list[str]:
        """Entradas de ofertas guardadas llamadas, en el orden de la primera llamada."""
        return list(self._call_order)

    def as_module(self) -> types.ModuleType:
        module = types.ModuleType("job_helper.bootstrap")
        module.list_daily_shortlist = self.list_daily_shortlist  # type: ignore[attr-defined]
        module.first_login = self.first_login  # type: ignore[attr-defined]
        for name in SAVED_OFFER_ENTRIES:
            setattr(module, name, self._entry(name))
        module.DailyShortlistError = real_bootstrap.DailyShortlistError  # type: ignore[attr-defined]
        return module


@pytest.fixture
def fake_bootstrap(monkeypatch: pytest.MonkeyPatch) -> FakeBootstrap:
    fake = FakeBootstrap()
    module = fake.as_module()
    monkeypatch.setitem(sys.modules, "job_helper.bootstrap", module)
    monkeypatch.setattr(job_helper, "bootstrap", module, raising=False)
    return fake


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Raíz ficticia con `pyproject.toml`, `profile.md` y `criteria.yaml`."""
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (tmp_path / "profile.md").write_text("perfil ficticio\n", encoding="utf-8")
    (tmp_path / "criteria.yaml").write_text("criterios: ficticios\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _run_cells(
    *indexes: int,
    capsys: pytest.CaptureFixture[str],
    namespace: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Ejecuta las celdas de código indicadas, en orden, en un solo espacio."""
    cells = _code_cells()
    if namespace is None:
        namespace = {"__name__": "__notebook_daily_shortlist__"}
    capsys.readouterr()
    for index in indexes:
        exec(compile(_source(cells[index]), f"celda-{index}", "exec"), namespace)
    return namespace, capsys.readouterr().out


def _validate_and_run(
    *,
    capsys: pytest.CaptureFixture[str],
) -> tuple[dict[str, Any], str]:
    """Ejecuta preparación, shortlist y resultados; quita la línea de validación."""
    namespace, out = _run_cells(0, 2, 3, capsys=capsys)
    return namespace, out.replace("Ficheros locales listos.\n", "")


def test_muestra_hasta_cinco_ofertas_con_subpuntuaciones(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 1: hasta cinco ofertas, con subpuntuaciones, total y señales."""
    fake_bootstrap.result = Shortlist(
        offers=tuple(_offer(position, 90 - position) for position in range(1, 6)),
    )

    _, out = _validate_and_run(capsys=capsys)

    assert len(fake_bootstrap.calls) == 1
    for position in range(1, 6):
        assert f"{position}. Oferta {position} — Empresa {position}" in out
    assert out.count("Total:") == 5
    for label in SUBSCORE_LABELS:
        assert out.count(f"{label}:") == 5
    assert "Señales de confianza: verified_page, company_age" in out
    assert "URL: https://www.linkedin.test/jobs/1" in out
    assert out.index("Oferta 1 ") < out.index("Oferta 5 ")
    assert "Traceback" not in out


def test_sesion_cerrada_muestra_mensaje_sin_traza(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 2 y CB-03: el mensaje de `BrowserSessionError` llega sin traza."""
    message = str(
        BrowserSessionError(
            message="No hay sesión de LinkedIn iniciada.",
            hint="Inicia sesión en la ventana de Chrome y vuelve a ejecutar.",
        )
    )
    fake_bootstrap.error = real_bootstrap.DailyShortlistError(message)

    _, out = _validate_and_run(capsys=capsys)

    assert out.strip() == message
    assert "Traceback" not in out
    assert "BrowserSessionError" not in out


def test_validacion_nombra_fichero_ausente(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 4: si falta `profile.md`, lo nombra y no ejecuta la shortlist."""
    (project / "profile.md").unlink()

    namespace, out = _validate_and_run(capsys=capsys)

    assert "profile.md" in out
    assert "criteria.yaml" not in out
    assert namespace["READY"] is False
    assert fake_bootstrap.calls == []


def test_validacion_sin_pyproject_no_ejecuta_la_shortlist(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CB-01: sin `pyproject.toml`, se avisa y no se ejecuta la shortlist."""
    (project / "pyproject.toml").unlink()

    namespace, out = _validate_and_run(capsys=capsys)

    assert "pyproject.toml" in out
    assert namespace["READY"] is False
    assert fake_bootstrap.calls == []


def test_error_tecnico_no_muestra_detalles(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 5 y CB-05: un error técnico con secreto sale con texto genérico."""
    fake_bootstrap.error = RuntimeError(f"fallo con {SECRET} en la clave")

    _, out = _validate_and_run(capsys=capsys)

    assert out.strip() == GENERIC_MESSAGE
    assert SECRET not in out
    assert "Traceback" not in out
    assert "RuntimeError" not in out


def test_shortlist_vacia_avisa_sin_error(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 6 y CB-06: sin ofertas sobre el umbral se avisa, sin error."""
    fake_bootstrap.result = Shortlist(offers=())

    _, out = _validate_and_run(capsys=capsys)

    assert out.strip() == "No hay ofertas que superen el umbral de encaje."
    assert "Traceback" not in out
    assert "error" not in out.lower()


def test_llamada_unica_con_environ_y_rutas_del_proyecto(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RF-04: una sola llamada, con `os.environ` y las rutas de la raíz del proyecto."""
    _validate_and_run(capsys=capsys)

    assert len(fake_bootstrap.calls) == 1
    call = fake_bootstrap.calls[0]
    assert call["environ"] is os.environ
    assert call["profile_path"] == project / "profile.md"
    assert call["criteria_path"] == project / "criteria.yaml"
    assert call["data_dir"] == project / "data"


def test_importar_y_validar_no_llama_a_linkedin(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RF-08: importar y validar no llaman a LinkedIn."""
    _run_cells(0, capsys=capsys)

    assert fake_bootstrap.calls == []


def test_notebook_solo_importa_bootstrap_y_no_tiene_salidas() -> None:
    """Escenario 7 y RF-02: imports acotados y sin salidas en el notebook."""
    notebook = _load_notebook()
    imported_from_job_helper: set[str] = set()

    for cell in _code_cells():
        for node in ast.walk(ast.parse(_source(cell))):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name == "os", alias.name
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = {alias.name for alias in node.names}
                if module == "job_helper":
                    assert names == {"bootstrap"}, names
                    imported_from_job_helper |= names
                else:
                    assert (module, names) == ("pathlib", {"Path"}), (module, names)

    assert imported_from_job_helper == {"bootstrap"}

    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [], "la celda tiene salidas guardadas"
            assert cell["execution_count"] is None, "la celda tiene número de ejecución"


def test_notebook_no_importa_capas_internas() -> None:
    """RF-02: ninguna celda de código importa dominio, aplicación ni infraestructura.

    Solo se miran las celdas de código: una celda de texto puede nombrar un
    módulo, por ejemplo el script de `open_chrome` que hay que ejecutar a mano.
    """
    notebook = _load_notebook()
    code = "\n".join(
        "".join(cell["source"])
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    )

    for forbidden in (
        "job_helper.domain",
        "job_helper.application",
        "job_helper.infrastructure",
    ):
        assert forbidden not in code


def test_notebook_tiene_las_celdas_previstas() -> None:
    """Escenario 22: pasos 5 a 8 tras los resultados y antes de los problemas."""
    cells = _load_notebook()["cells"]
    notebook_text = NOTEBOOK.read_text(encoding="utf-8")

    assert [cell["cell_type"] for cell in cells] == [
        "markdown",
        *(["markdown", "code"] * 8),
        "markdown",
    ]
    assert _source(cells[6]).count("list_daily_shortlist(") == 1
    assert _source(cells[4]).count("bootstrap.first_login()") == 1
    assert "for position, offer in enumerate(shortlist.offers" in _source(cells[8])

    assert "tailor_shortlist_applications" not in notebook_text
    assert "CV y carta adaptados" not in notebook_text

    steps = {
        9: ("## Paso 5 · Ofertas guardadas", 10, "bootstrap.list_saved_offers("),
        11: ("## Paso 6 · Marcar vistas o descartadas", 12, "bootstrap.mark_offers_"),
        13: ("## Paso 7 · CV adaptado", 14, "bootstrap.tailor_saved_cvs("),
        15: ("## Paso 8 · Carta adaptada", 16, "bootstrap.tailor_saved_cover_letters("),
    }
    for markdown_index, (title, code_index, call) in steps.items():
        assert _source(cells[markdown_index]).startswith(title)
        code = _source(cells[code_index])
        assert call in code
        assert "shortlist" not in code
        assert "if not READY:" in code
    assert _source(cells[12]).count("bootstrap.mark_offers_seen(") == 1
    assert _source(cells[12]).count("bootstrap.mark_offers_discarded(") == 1
    assert "SEEN_IDS: list[str] = []" in _source(cells[12])
    assert "DISCARDED_IDS: list[str] = []" in _source(cells[12])
    assert "CV_IDS: list[str] = []" in _source(cells[14])
    assert "COVER_LETTER_IDS: list[str] = []" in _source(cells[16])
    assert _source(cells[17]).startswith("## Solución de problemas")
    for step in ("5.", "6.", "7.", "8."):
        assert step in _source(cells[0])


def test_notebook_documenta_los_pasos_del_login_y_los_errores() -> None:
    """El texto del notebook explica el login a mano y el campo obligatorio."""
    markdown = "".join(
        _source(cell)
        for cell in _load_notebook()["cells"]
        if cell["cell_type"] == "markdown"
    ).lower()

    for expected in (
        "no termina hasta que cierres chrome",
        "mission control",
        "linkedin.com",
        "cierra chrome por completo",
        "desired_seniority",
        "data/run-block",
    ):
        assert expected in markdown


def test_celda_de_primer_login_se_ejecuta_a_parte(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """El primer login lo inicia la persona al ejecutar su celda, con un clic."""
    namespace, _ = _run_cells(0, 2, 3, capsys=capsys)
    assert fake_bootstrap.first_login_calls == []

    _, out = _run_cells(1, capsys=capsys, namespace=namespace)

    assert len(fake_bootstrap.first_login_calls) == 1
    assert "Inicia sesión en LinkedIn y cierra Chrome para continuar." in out


def test_celda_de_primer_login_muestra_mensajes_sin_traza(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Errores conocidos y técnicos del primer login se muestran sin traza."""
    namespace, _ = _run_cells(0, capsys=capsys)
    message = "No se pudo arrancar el navegador."
    fake_bootstrap.first_login_error = real_bootstrap.DailyShortlistError(message)
    _, out = _run_cells(1, capsys=capsys, namespace=namespace)
    assert message in out

    fake_bootstrap.first_login_error = RuntimeError(f"fallo con {SECRET}")
    _, out = _run_cells(1, capsys=capsys, namespace=namespace)
    assert SECRET not in out
    assert "Traceback" not in out
    assert "No se pudo abrir el navegador para iniciar sesión." in out


def test_muestra_salario_ofrecido_y_antiguedad(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Cada oferta muestra su salario o «no publicado», y cuándo se publicó."""
    with_data = _offer(1, 90).model_copy(
        update={
            "salary": AnnualSalary(minimum=40000, maximum=50000),
            "posted_ago": "hace 3 días",
        }
    )
    fake_bootstrap.result = Shortlist(offers=(with_data, _offer(2, 80)))

    _, out = _validate_and_run(capsys=capsys)

    assert "Salario ofrecido: 40.000–50.000 €/año" in out
    assert "Salario ofrecido: no publicado" in out
    assert out.count("Publicada: hace 3 días") == 1
    assert out.count("Publicada:") == 1


SAVED_OFFERS_CELL = 4
MARK_CELL = 5
CV_CELL = 6
COVER_LETTER_CELL = 7
NOT_READY = (
    "Ejecuta antes la celda del paso 1 hasta que diga «Ficheros locales listos»."
)


@pytest.fixture
def tailor_project(project: Path) -> Path:
    """Raíz ficticia con `cv.md` y `cover-letter.md` además de lo anterior."""
    (project / "cv.md").write_text("cv ficticio\n", encoding="utf-8")
    (project / "cover-letter.md").write_text("carta ficticia\n", encoding="utf-8")
    return project


def _run_step(
    index: int,
    *,
    capsys: pytest.CaptureFixture[str],
    lists: dict[str, list[str]] | None = None,
) -> tuple[dict[str, Any], str]:
    """Ejecuta la celda del paso 1 y luego la indicada, sin la shortlist.

    `lists` sustituye el valor inicial de las listas de IDs de la celda, como
    haría la persona al escribirlos. El espacio de nombres no tiene `shortlist`:
    si la celda la usara, fallaría con `NameError`.
    """
    namespace, _ = _run_cells(0, capsys=capsys)
    assert "shortlist" not in namespace
    source = _source(_code_cells()[index])
    for name, values in (lists or {}).items():
        empty = f"{name}: list[str] = []"
        assert source.count(empty) == 1, empty
        source = source.replace(empty, f"{name}: list[str] = {values!r}")
    capsys.readouterr()
    exec(compile(source, f"celda-{index}", "exec"), namespace)
    return namespace, capsys.readouterr().out


def _entry(
    linkedin_id: str, *, has_cv: bool, has_cover_letter: bool
) -> SavedOfferEntry:
    number = linkedin_id.removeprefix("id-")
    return SavedOfferEntry(
        linkedin_id=linkedin_id,
        title=f"Oferta {number}",
        company=f"Empresa {number}",
        has_cv=has_cv,
        has_cover_letter=has_cover_letter,
    )


def _report(project: Path, document: ApplicationDocument) -> TailoringReport:
    """Informe con una oferta generada, otra fallida y un ID no guardado."""
    name = "cv.md" if document is ApplicationDocument.CV else "cover-letter.md"
    return TailoringReport(
        results=(
            TailoredApplication(
                linkedin_id="id-1",
                title="Oferta 1",
                company="Empresa 1",
                document=document,
                path=project / "data" / "applications" / "id-1" / name,
            ),
            TailoringFailure(
                linkedin_id="id-2",
                title="Oferta 2",
                company="Empresa 2",
                message=REASONS["unsupported_claims"].message,
                unsupported=("Kubernetes", "12"),
            ),
        ),
        unknown_ids=("id-9",),
    )


def test_celda_de_ofertas_guardadas(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 18: tres grupos con ID, título, empresa, CV y carta; aviso si vacío."""
    fake_bootstrap.entry_results["list_saved_offers"] = SavedOffersOverview(
        new=(
            _entry("id-1", has_cv=True, has_cover_letter=False),
            _entry("id-2", has_cv=False, has_cover_letter=False),
        ),
        seen=(_entry("id-3", has_cv=True, has_cover_letter=True),),
        discarded=(),
    )

    _, out = _run_step(SAVED_OFFERS_CELL, capsys=capsys)

    assert fake_bootstrap.called_entries() == ["list_saved_offers"]
    assert fake_bootstrap.entry_calls["list_saved_offers"] == [
        {"environ": os.environ, "data_dir": project / "data"}
    ]
    assert fake_bootstrap.entry_calls["list_saved_offers"][0]["environ"] is os.environ
    assert fake_bootstrap.calls == []

    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert lines == [
        "Nuevas:",
        "id-1 · Oferta 1 — Empresa 1 · CV: sí · Carta: no",
        "id-2 · Oferta 2 — Empresa 2 · CV: no · Carta: no",
        "Vistas:",
        "id-3 · Oferta 3 — Empresa 3 · CV: sí · Carta: sí",
        "Descartadas:",
        "No hay ofertas en este grupo.",
    ]
    assert "Traceback" not in out


def test_celda_de_ofertas_guardadas_sin_preparar_no_llama(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RF-12: sin `READY`, las cuatro celdas nuevas lo dicen y no llaman a nada."""
    (project / "profile.md").unlink()

    for index in (SAVED_OFFERS_CELL, MARK_CELL, CV_CELL, COVER_LETTER_CELL):
        _, out = _run_step(index, capsys=capsys)
        assert out.strip() == NOT_READY

    assert fake_bootstrap.called_entries() == []


def test_celda_de_marcar(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 19 y CB-05: llama con los IDs limpios e informa del no guardado."""
    fake_bootstrap.entry_results["mark_offers_seen"] = MarkedOffers(
        marked=("id-1",), unknown=("id-9",)
    )
    fake_bootstrap.entry_results["mark_offers_discarded"] = MarkedOffers(
        marked=("id-2",), unknown=()
    )

    _, out = _run_step(
        MARK_CELL,
        capsys=capsys,
        lists={
            "SEEN_IDS": [" id-1 ", "", "   ", "id-9"],
            "DISCARDED_IDS": ["id-2\n"],
        },
    )

    assert fake_bootstrap.called_entries() == [
        "mark_offers_seen",
        "mark_offers_discarded",
    ]
    assert fake_bootstrap.entry_calls["mark_offers_seen"] == [
        {
            "linkedin_ids": ["id-1", "id-9"],
            "environ": os.environ,
            "data_dir": project / "data",
        }
    ]
    assert fake_bootstrap.entry_calls["mark_offers_discarded"] == [
        {
            "linkedin_ids": ["id-2"],
            "environ": os.environ,
            "data_dir": project / "data",
        }
    ]
    assert "Marcadas como vistas: id-1" in out
    assert "No son ofertas guardadas: id-9" in out
    assert "Marcadas como descartadas: id-2" in out
    assert out.count("No son ofertas guardadas") == 1
    assert "Traceback" not in out


def test_celda_de_marcar_con_una_sola_lista(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Con solo descartadas, no llama a `mark_offers_seen`."""
    fake_bootstrap.entry_results["mark_offers_discarded"] = MarkedOffers(
        marked=("id-2",), unknown=()
    )

    _, out = _run_step(MARK_CELL, capsys=capsys, lists={"DISCARDED_IDS": ["id-2"]})

    assert fake_bootstrap.called_entries() == ["mark_offers_discarded"]
    assert out.strip() == "Marcadas como descartadas: id-2"


@pytest.mark.parametrize(
    "lists",
    [
        {},
        {"SEEN_IDS": ["", "  "], "DISCARDED_IDS": ["\t"]},
    ],
    ids=["vacias", "solo_espacios"],
)
def test_celda_de_marcar_sin_ids_no_llama(
    project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
    lists: dict[str, list[str]],
) -> None:
    """Escenario 19 y CB-05: sin IDs útiles lo dice y no llama a nada."""
    _, out = _run_step(MARK_CELL, capsys=capsys, lists=lists)

    assert out.strip() == (
        "No hay IDs que marcar: escribe alguno en SEEN_IDS o en DISCARDED_IDS."
    )
    assert fake_bootstrap.called_entries() == []


def test_celda_del_cv(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 20 y CB-05: solo su entrada, ruta relativa, fallo y no guardado."""
    fake_bootstrap.entry_results["tailor_saved_cvs"] = _report(
        tailor_project, ApplicationDocument.CV
    )

    _, out = _run_step(
        CV_CELL, capsys=capsys, lists={"CV_IDS": [" id-1", "", "id-2 ", "id-9"]}
    )

    assert fake_bootstrap.called_entries() == ["tailor_saved_cvs"]
    assert fake_bootstrap.entry_calls["tailor_saved_cvs"] == [
        {
            "linkedin_ids": ["id-1", "id-2", "id-9"],
            "environ": os.environ,
            "data_dir": tailor_project / "data",
            "cv_path": tailor_project / "cv.md",
        }
    ]
    assert fake_bootstrap.calls == []
    assert "1. Oferta 1 — Empresa 1" in out
    assert f"CV: {os.path.join('data', 'applications', 'id-1', 'cv.md')}" in out
    assert str(tailor_project) not in out
    assert "2. Oferta 2 — Empresa 2" in out
    assert f"No generado: {REASONS['unsupported_claims'].message}" in out
    assert "Señalado: Kubernetes, 12" in out
    assert "No son ofertas guardadas: id-9" in out
    assert out.index("Oferta 1 ") < out.index("Oferta 2 ") < out.index("id-9")
    assert "cover-letter.md" not in out
    assert "Traceback" not in out


def test_celda_de_la_carta(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 20 y CB-05: tras el CV, la carta llama solo a su entrada."""
    fake_bootstrap.entry_results["tailor_saved_cover_letters"] = _report(
        tailor_project, ApplicationDocument.COVER_LETTER
    )

    _run_step(CV_CELL, capsys=capsys, lists={"CV_IDS": ["id-1"]})
    assert fake_bootstrap.called_entries() == ["tailor_saved_cvs"]
    _, out = _run_step(
        COVER_LETTER_CELL,
        capsys=capsys,
        lists={"COVER_LETTER_IDS": ["id-1 ", " ", "id-2", "id-9"]},
    )

    assert fake_bootstrap.called_entries() == [
        "tailor_saved_cvs",
        "tailor_saved_cover_letters",
    ]
    assert len(fake_bootstrap.entry_calls["tailor_saved_cvs"]) == 1
    assert fake_bootstrap.entry_calls["tailor_saved_cover_letters"] == [
        {
            "linkedin_ids": ["id-1", "id-2", "id-9"],
            "environ": os.environ,
            "data_dir": tailor_project / "data",
            "cv_path": tailor_project / "cv.md",
            "cover_letter_path": tailor_project / "cover-letter.md",
        }
    ]
    expected_path = os.path.join("data", "applications", "id-1", "cover-letter.md")
    assert f"Carta: {expected_path}" in out
    assert str(tailor_project) not in out
    assert f"No generado: {REASONS['unsupported_claims'].message}" in out
    assert "Señalado: Kubernetes, 12" in out
    assert "No son ofertas guardadas: id-9" in out
    assert "Traceback" not in out


@pytest.mark.parametrize(
    ("index", "name", "expected"),
    [
        (CV_CELL, "CV_IDS", "No hay IDs: escribe alguno en CV_IDS."),
        (
            COVER_LETTER_CELL,
            "COVER_LETTER_IDS",
            "No hay IDs: escribe alguno en COVER_LETTER_IDS.",
        ),
    ],
)
@pytest.mark.parametrize("values", [[], ["", "   "]], ids=["vacia", "solo_espacios"])
def test_celdas_de_generar_sin_ids_no_llaman(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
    index: int,
    name: str,
    expected: str,
    values: list[str],
) -> None:
    """Escenario 20 y CB-05: con la lista vacía o en blanco lo dicen y no llaman."""
    _, out = _run_step(index, capsys=capsys, lists={name: values})

    assert out.strip() == expected
    assert fake_bootstrap.called_entries() == []


@pytest.mark.parametrize(
    ("index", "name", "missing", "expected"),
    [
        (CV_CELL, "CV_IDS", "cv.md", "cv.md"),
        (COVER_LETTER_CELL, "COVER_LETTER_IDS", "cv.md", "cv.md"),
        (COVER_LETTER_CELL, "COVER_LETTER_IDS", "cover-letter.md", "cover-letter.md"),
    ],
)
def test_celdas_de_generar_sin_modelos_no_llaman(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
    index: int,
    name: str,
    missing: str,
    expected: str,
) -> None:
    """CB-07: si falta un modelo, la celda lo nombra y no genera nada."""
    (tailor_project / missing).unlink()

    _, out = _run_step(index, capsys=capsys, lists={name: ["id-1"]})

    assert out.strip().startswith("Falta en la raíz del proyecto:")
    assert expected in out
    assert fake_bootstrap.called_entries() == []


NEW_CELLS = (
    (
        SAVED_OFFERS_CELL,
        "list_saved_offers",
        {},
        "No se pudieron listar las ofertas guardadas por un error técnico. "
        "Revisa la configuración local y vuelve a intentarlo.",
    ),
    (
        MARK_CELL,
        "mark_offers_seen",
        {"SEEN_IDS": ["id-1"]},
        "No se pudieron marcar las ofertas por un error técnico. "
        "Revisa la configuración local y vuelve a intentarlo.",
    ),
    (
        MARK_CELL,
        "mark_offers_discarded",
        {"DISCARDED_IDS": ["id-1"]},
        "No se pudieron marcar las ofertas por un error técnico. "
        "Revisa la configuración local y vuelve a intentarlo.",
    ),
    (
        CV_CELL,
        "tailor_saved_cvs",
        {"CV_IDS": ["id-1"]},
        "No se pudo adaptar el CV por un error técnico. "
        "Revisa la configuración local y vuelve a intentarlo.",
    ),
    (
        COVER_LETTER_CELL,
        "tailor_saved_cover_letters",
        {"COVER_LETTER_IDS": ["id-1"]},
        "No se pudo adaptar la carta por un error técnico. "
        "Revisa la configuración local y vuelve a intentarlo.",
    ),
)


@pytest.mark.parametrize(
    ("index", "entry", "lists", "generic"),
    NEW_CELLS,
    ids=[cell[1] for cell in NEW_CELLS],
)
def test_celdas_nuevas_muestran_errores_sin_traza(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
    index: int,
    entry: str,
    lists: dict[str, list[str]],
    generic: str,
) -> None:
    """Escenario 21: `message` del error conocido o texto genérico, sin traza."""
    message = "Falta la variable OPENCODE_API_KEY."
    fake_bootstrap.entry_errors[entry] = real_bootstrap.DailyShortlistError(message)

    _, out = _run_step(index, capsys=capsys, lists=lists)

    assert out.strip() == message
    assert "Traceback" not in out

    fake_bootstrap.entry_errors[entry] = RuntimeError(f"fallo con {SECRET}")

    _, out = _run_step(index, capsys=capsys, lists=lists)

    assert out.strip() == generic
    assert SECRET not in out
    assert "Traceback" not in out
    assert "RuntimeError" not in out
