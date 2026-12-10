"""Pruebas del notebook `notebooks/daily_shortlist.ipynb` (issue #28, TASK-05).

El notebook se prueba de dos formas: su JSON y sus imports se leen como texto y
con `ast`, y sus celdas de código se ejecutan con un `job_helper.bootstrap`
falso. Así no se abre Chrome, ni Qdrant, ni LinkedIn, y la salida se compara
con lo que el notebook imprime.
"""

from __future__ import annotations

import ast
import importlib
import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

import job_helper
from job_helper.application.browser_session import BrowserSessionError
from job_helper.application.tailor_applications import (
    TailoredApplication,
    TailoringFailure,
    TailoringReport,
)
from job_helper.domain.fit_score import FitScore
from job_helper.domain.job_offer import AnnualSalary
from job_helper.domain.modality import Modality
from job_helper.domain.shortlist import ScoredOffer, Shortlist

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


class FakeBootstrap:
    """Doble de `job_helper.bootstrap`: registra llamadas y lanza errores."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.result: Shortlist = Shortlist(offers=())
        self.error: BaseException | None = None
        self.first_login_calls: list[object] = []
        self.first_login_error: BaseException | None = None
        self.tailor_calls: list[dict[str, Any]] = []
        self.tailor_result: TailoringReport = TailoringReport(results=())
        self.tailor_error: BaseException | None = None

    def list_daily_shortlist(self, **kwargs: Any) -> Shortlist:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result

    def first_login(self) -> None:
        self.first_login_calls.append(object())
        if self.first_login_error is not None:
            raise self.first_login_error

    def tailor_shortlist_applications(self, **kwargs: Any) -> TailoringReport:
        self.tailor_calls.append(kwargs)
        if self.tailor_error is not None:
            raise self.tailor_error
        return self.tailor_result

    def as_module(self) -> types.ModuleType:
        module = types.ModuleType("job_helper.bootstrap")
        module.tailor_shortlist_applications = self.tailor_shortlist_applications  # type: ignore[attr-defined]
        module.list_daily_shortlist = self.list_daily_shortlist  # type: ignore[attr-defined]
        module.first_login = self.first_login  # type: ignore[attr-defined]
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
    import os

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
    """Escenario 19: preparación, login, ejecución, resultados, paso 5 y problemas."""
    cells = _load_notebook()["cells"]

    assert [cell["cell_type"] for cell in cells] == [
        "markdown",
        "markdown",
        "code",
        "markdown",
        "code",
        "markdown",
        "code",
        "markdown",
        "code",
        "markdown",
        "code",
        "markdown",
    ]
    assert "list_daily_shortlist(" in _source(cells[6])
    assert _source(cells[6]).count("list_daily_shortlist(") == 1
    assert _source(cells[4]).count("bootstrap.first_login()") == 1
    assert "for position, offer in enumerate(shortlist.offers" in _source(cells[8])
    assert _source(cells[9]).startswith("## Paso 5")
    assert _source(cells[10]).count("bootstrap.tailor_shortlist_applications(") == 1
    assert "list_daily_shortlist" not in _source(cells[10])
    assert _source(cells[11]).startswith("## Solución de problemas")
    assert "5." in _source(cells[0])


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


TAILOR_CELL = 4


@pytest.fixture
def tailor_project(project: Path) -> Path:
    """Raíz ficticia con `cv.md` y `cover-letter.md` además de lo anterior."""
    (project / "cv.md").write_text("cv ficticio\n", encoding="utf-8")
    (project / "cover-letter.md").write_text("carta ficticia\n", encoding="utf-8")
    return project


def _run_tailor_cell(
    shortlist: Shortlist | None,
    *,
    capsys: pytest.CaptureFixture[str],
) -> tuple[dict[str, Any], str]:
    """Prepara el entorno, fija `shortlist` y ejecuta solo la celda del paso 5."""
    namespace, _ = _run_cells(0, capsys=capsys)
    namespace["shortlist"] = shortlist
    return _run_cells(TAILOR_CELL, capsys=capsys, namespace=namespace)


def test_celda_de_candidaturas_imprime_rutas_y_fallos(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 16: rutas relativas de la generada y mensaje de la fallida."""
    import os

    shortlist = Shortlist(offers=(_offer(1, 90), _offer(2, 80)))
    folder = tailor_project / "data" / "applications" / "id-1"
    fake_bootstrap.tailor_result = TailoringReport(
        results=(
            TailoredApplication(
                linkedin_id="id-1",
                title="Oferta 1",
                company="Empresa 1",
                cv_path=folder / "cv.md",
                cover_letter_path=folder / "cover-letter.md",
            ),
            TailoringFailure(
                linkedin_id="id-2",
                title="Oferta 2",
                company="Empresa 2",
                message="La carta generada no nombra la empresa o el puesto.",
                unsupported=("Kubernetes", "12"),
            ),
        )
    )

    namespace, out = _run_tailor_cell(shortlist, capsys=capsys)

    assert len(fake_bootstrap.tailor_calls) == 1
    call = fake_bootstrap.tailor_calls[0]
    assert call["shortlist"] is shortlist
    assert call["environ"] is os.environ
    assert call["cv_path"] == tailor_project / "cv.md"
    assert call["cover_letter_path"] == tailor_project / "cover-letter.md"
    assert call["applications_dir"] == tailor_project / "data" / "applications"
    assert fake_bootstrap.calls == []

    assert "Oferta 1 — Empresa 1" in out
    assert os.path.join("data", "applications", "id-1", "cv.md") in out
    assert os.path.join("data", "applications", "id-1", "cover-letter.md") in out
    assert str(tailor_project) not in out
    assert "Oferta 2 — Empresa 2" in out
    assert "La carta generada no nombra la empresa o el puesto." in out
    assert "Kubernetes, 12" in out
    assert out.index("Oferta 1 ") < out.index("Oferta 2 ")
    assert namespace["shortlist"] is shortlist
    assert shortlist == Shortlist(offers=(_offer(1, 90), _offer(2, 80)))
    assert "Traceback" not in out


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("sin_shortlist", "No hay shortlist"),
        ("vacia", "no tiene ofertas"),
        ("sin_cv", "cv.md"),
        ("sin_carta", "cover-letter.md"),
    ],
)
def test_celda_de_candidaturas_sin_shortlist_o_sin_modelos(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
    case: str,
    expected: str,
) -> None:
    """Escenario 17: avisa y no llama a `tailor_shortlist_applications`."""
    shortlist: Shortlist | None = Shortlist(offers=(_offer(1, 90),))
    if case == "sin_shortlist":
        shortlist = None
    elif case == "vacia":
        shortlist = Shortlist(offers=())
    elif case == "sin_cv":
        (tailor_project / "cv.md").unlink()
    else:
        (tailor_project / "cover-letter.md").unlink()

    namespace, out = _run_tailor_cell(shortlist, capsys=capsys)

    assert expected in out
    assert out.strip()
    assert fake_bootstrap.tailor_calls == []
    assert fake_bootstrap.calls == []
    assert namespace["shortlist"] is shortlist
    assert "Traceback" not in out


def test_celda_de_candidaturas_muestra_errores_sin_traza(
    tailor_project: Path,
    fake_bootstrap: FakeBootstrap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Escenario 18: `message` del error conocido o texto genérico, sin traza."""
    shortlist = Shortlist(offers=(_offer(1, 90),))
    message = "Falta la variable OPENCODE_API_KEY."
    fake_bootstrap.tailor_error = real_bootstrap.DailyShortlistError(message)

    _, out = _run_tailor_cell(shortlist, capsys=capsys)

    assert out.strip() == message
    assert "Traceback" not in out

    fake_bootstrap.tailor_error = RuntimeError(f"fallo con {SECRET}")

    _, out = _run_tailor_cell(shortlist, capsys=capsys)

    assert out.strip() == (
        "No se pudo adaptar el CV y la carta por un error técnico. "
        "Revisa la configuración local y vuelve a intentarlo."
    )
    assert SECRET not in out
    assert "Traceback" not in out
    assert "RuntimeError" not in out
