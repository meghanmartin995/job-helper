"""Pruebas del caso de uso tailor_applications con dobles en memoria.

Cubre los escenarios 2, 3, 4, 6, 7 y 8 y los casos de borde CB-01 a CB-07, y
las fuentes de cada guarda: el CV solo se respalda en el CV modelo y la carta en
los modelos, la empresa y el puesto; la descripción de la oferta no es fuente.
El generador, las plantillas y el almacén son falsos: ninguna prueba llama a la
API ni escribe en disco. Datos ficticios.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from job_helper.application.application_draft_store import (
    ApplicationDraftStoreError,
    SavedApplication,
)
from job_helper.application.tailor_applications import (
    TailorApplicationsCommand,
    TailoredApplication,
    TailoringFailure,
    TailoringReport,
    tailor_applications,
)
from job_helper.application.text_generator import TextGenerationError
from job_helper.domain.fit_score import FitScore
from job_helper.domain.modality import Modality
from job_helper.domain.shortlist import ScoredOffer
from job_helper.domain.tailoring_prompt import TailoringPrompt
from job_helper.shared.errors import REASONS

_CV = (
    "# Ada Martín\n\n"
    "## Experiencia\n\n"
    "- 5 años con Python y PostgreSQL en Ejemplo Software.\n"
)
_LETTER_MARK = "Atentamente, Ada Martín."
_LETTER = (
    "Hola, equipo de [Empresa]:\n\n"
    f"Os escribo por el puesto de [Puesto].\n\n{_LETTER_MARK}\n"
)

_UNSUPPORTED = REASONS["unsupported_claims"].message
_NOT_NAMED = REASONS["offer_not_named"].message
_EMPTY = REASONS["empty_text"].message


def _offer(
    linkedin_id: str,
    *,
    title: str,
    company: str,
    description: str | None = "Buscamos backend con Python.",
) -> ScoredOffer:
    return ScoredOffer(
        linkedin_id=linkedin_id,
        title=title,
        company=company,
        modality=Modality.REMOTE,
        url=f"https://www.linkedin.com/jobs/view/{linkedin_id}",
        location="Villaficticia del Río",
        company_trust_signals=(),
        company_size=(11, 50),
        fit=FitScore(
            stack_fit=27,
            seniority=13,
            modality_and_location=14,
            salary=11,
            company_trust=12,
            company_size=9,
            total=86,
        ),
        description=description,
    )


_ACME = _offer("1001", title="Desarrolladora backend", company="Acme Cloud S.L.")
_BETA = _offer("1002", title="Ingeniera de datos", company="Beta Datos S.A.")
_GAMMA = _offer("1003", title="Desarrolladora Python", company="Gamma Ficticia")


def _good_cv(offer: ScoredOffer) -> str:
    return _CV


def _good_letter(offer: ScoredOffer) -> str:
    return (
        f"Hola, equipo de {offer.company}:\n\n"
        f"Os escribo por el puesto de {offer.title}.\n\n{_LETTER_MARK}\n"
    )


@dataclass
class FakeTemplate:
    text: str
    loads: int = 0
    error: Exception | None = None

    def load(self) -> str:
        self.loads += 1
        if self.error is not None:
            raise self.error
        return self.text


@dataclass
class FakeGenerator:
    """Responde según la oferta (por su título) y según sea CV o carta."""

    cv: Callable[[ScoredOffer], str] = _good_cv
    letter: Callable[[ScoredOffer], str] = _good_letter
    offers: tuple[ScoredOffer, ...] = ()
    prompts: list[TailoringPrompt] = field(default_factory=list)

    def generate(self, prompt: TailoringPrompt) -> str:
        self.prompts.append(prompt)
        offer = next(o for o in self.offers if o.title in prompt.content)
        if _LETTER_MARK in prompt.content:
            return self.letter(offer)
        return self.cv(offer)


@dataclass
class FakeStore:
    saved: dict[str, tuple[str, str]] = field(default_factory=dict)
    fail_for: dict[str, ApplicationDraftStoreError] = field(default_factory=dict)

    def save(self, *, linkedin_id: str, cv: str, cover_letter: str) -> SavedApplication:
        if linkedin_id in self.fail_for:
            raise self.fail_for[linkedin_id]
        self.saved[linkedin_id] = (cv, cover_letter)
        folder = Path("/almacen") / linkedin_id
        return SavedApplication(
            cv_path=folder / "cv.md", cover_letter_path=folder / "cover-letter.md"
        )


def _run(
    offers: tuple[ScoredOffer, ...],
    generator: FakeGenerator,
    store: FakeStore | None = None,
    cv: FakeTemplate | None = None,
    letter: FakeTemplate | None = None,
) -> TailoringReport:
    generator.offers = offers
    execute = tailor_applications(
        cv=cv or FakeTemplate(_CV),
        cover_letter=letter or FakeTemplate(_LETTER),
        generator=generator,
        store=store if store is not None else FakeStore(),
    )
    return execute(TailorApplicationsCommand(offers=offers))


def _failure(report: TailoringReport, index: int) -> TailoringFailure:
    result = report.results[index]
    assert isinstance(result, TailoringFailure)
    return result


def _assert_no_private_text(message: str) -> None:
    assert _CV.strip() not in message
    assert _LETTER_MARK not in message
    assert "Buscamos backend" not in message


def test_genera_cv_y_carta_por_oferta_en_orden() -> None:
    store = FakeStore()
    report = _run((_ACME, _BETA), FakeGenerator(), store)

    assert report.results == (
        TailoredApplication(
            linkedin_id="1001",
            title=_ACME.title,
            company=_ACME.company,
            cv_path=Path("/almacen/1001/cv.md"),
            cover_letter_path=Path("/almacen/1001/cover-letter.md"),
        ),
        TailoredApplication(
            linkedin_id="1002",
            title=_BETA.title,
            company=_BETA.company,
            cv_path=Path("/almacen/1002/cv.md"),
            cover_letter_path=Path("/almacen/1002/cover-letter.md"),
        ),
    )
    assert store.saved == {
        "1001": (_CV.strip(), _good_letter(_ACME).strip()),
        "1002": (_CV.strip(), _good_letter(_BETA).strip()),
    }


def test_cada_modelo_se_carga_una_vez() -> None:
    cv, letter = FakeTemplate(_CV), FakeTemplate(_LETTER)

    _run((_ACME, _BETA), FakeGenerator(), cv=cv, letter=letter)

    assert (cv.loads, letter.loads) == (1, 1)


def test_cifra_inventada_falla_la_oferta_y_sigue() -> None:
    def cv(offer: ScoredOffer) -> str:
        if offer is _ACME:
            return _CV + "- Lideré un equipo de 12 personas.\n"
        return _CV

    store = FakeStore()
    report = _run((_ACME, _BETA), FakeGenerator(cv=cv), store)

    failure = _failure(report, 0)
    assert failure.linkedin_id == "1001"
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("12",)
    assert isinstance(report.results[1], TailoredApplication)
    assert list(store.saved) == ["1002"]


def test_termino_inventado_en_la_carta_falla_la_oferta() -> None:
    def letter(offer: ScoredOffer) -> str:
        return _good_letter(offer) + "\nDomino Kubernetes desde hace tiempo.\n"

    store = FakeStore()
    report = _run((_ACME,), FakeGenerator(letter=letter), store)

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("Kubernetes",)
    assert store.saved == {}


@pytest.mark.parametrize(
    "letter",
    [
        pytest.param(
            lambda o: f"Hola, equipo:\n\nOs escribo por el puesto de {o.title}.\n",
            id="sin-empresa",
        ),
        pytest.param(
            lambda o: f"Hola, equipo de {o.company}:\n\nOs escribo por el puesto.\n",
            id="sin-puesto",
        ),
    ],
)
def test_carta_sin_empresa_o_puesto_falla(
    letter: Callable[[ScoredOffer], str],
) -> None:
    store = FakeStore()
    report = _run((_ACME, _BETA), FakeGenerator(letter=letter), store)

    for index in (0, 1):
        failure = _failure(report, index)
        assert failure.message == _NOT_NAMED
        assert failure.unsupported == ()
    assert store.saved == {}


@pytest.mark.parametrize(
    "text",
    ["", "   \n", "```\n```", "```markdown\n\n```"],
    ids=["vacio", "espacios", "valla", "valla-con-lenguaje"],
)
@pytest.mark.parametrize("which", ["cv", "letter"])
def test_texto_vacio_falla(text: str, which: str) -> None:
    generator = (
        FakeGenerator(cv=lambda o: text)
        if which == "cv"
        else FakeGenerator(letter=lambda o: text)
    )
    store = FakeStore()
    report = _run((_ACME,), generator, store)

    failure = _failure(report, 0)
    assert failure.message == _EMPTY
    assert store.saved == {}


def test_error_del_generador_no_para_las_demas() -> None:
    secret = "sk-ficticia-no-real"
    calls = {"n": 0}

    def cv(offer: ScoredOffer) -> str:
        calls["n"] += 1
        if offer is _ACME:
            raise TextGenerationError(
                message="La API de OpenCode respondió con el estado HTTP 401.",
                cause=RuntimeError(f"Bearer {secret}"),
            )
        return _CV

    store = FakeStore()
    report = _run((_ACME, _BETA, _GAMMA), FakeGenerator(cv=cv), store)

    failure = _failure(report, 0)
    assert failure.message == "La API de OpenCode respondió con el estado HTTP 401."
    assert secret not in failure.message
    _assert_no_private_text(failure.message)
    assert [type(r) for r in report.results[1:]] == [TailoredApplication] * 2
    assert list(store.saved) == ["1002", "1003"]


def test_error_no_previsto_sale_del_caso_de_uso() -> None:
    def cv(offer: ScoredOffer) -> str:
        raise RuntimeError("fallo no previsto")

    with pytest.raises(RuntimeError, match="fallo no previsto"):
        _run((_ACME,), FakeGenerator(cv=cv))


def test_oferta_sin_descripcion_usa_modelos_titulo_y_empresa() -> None:
    no_description = _offer(
        "1004",
        title="Desarrolladora backend",
        company="Acme Cloud S.L.",
        description=None,
    )
    generator = FakeGenerator()

    report = _run((no_description,), generator)

    assert isinstance(report.results[0], TailoredApplication)
    assert generator.prompts
    for prompt in generator.prompts:
        assert "no tiene descripción" in prompt.content


def test_sin_descripcion_un_termino_de_otra_oferta_no_vale() -> None:
    # Las fuentes del CV son solo el CV modelo, haya o no descripción.
    no_description = _offer(
        "1004",
        title="Desarrolladora backend",
        company="Acme Cloud S.L.",
        description=None,
    )
    report = _run(
        (no_description,),
        FakeGenerator(cv=lambda o: _CV + "- Proyectos con Django.\n"),
    )

    assert _failure(report, 0).unsupported == ("Django",)


def test_termino_solo_de_la_descripcion_se_senala() -> None:
    offer = _offer(
        "1005",
        title="Desarrolladora backend",
        company="Acme Cloud S.L.",
        description="Usamos Django y 3 réplicas.",
    )
    store = FakeStore()
    report = _run(
        (offer,),
        FakeGenerator(cv=lambda o: _CV + "- Proyectos con Django en 3 réplicas.\n"),
        store,
    )

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("Django", "3")
    assert store.saved == {}


def test_termino_de_la_descripcion_y_del_cv_modelo_no_se_senala() -> None:
    offer = _offer(
        "1006",
        title="Desarrolladora backend",
        company="Acme Cloud S.L.",
        description="Usamos PostgreSQL desde hace 5 años.",
    )
    report = _run(
        (offer,),
        FakeGenerator(
            cv=lambda o: _CV + "- Proyectos con PostgreSQL durante 5 años.\n"
        ),
    )

    assert isinstance(report.results[0], TailoredApplication)


@pytest.mark.parametrize(
    ("title", "company", "added", "expected"),
    [
        pytest.param(
            "Ingeniera Kotlin",
            "Acme Cloud S.L.",
            "- Proyectos con Kotlin.\n",
            ("Kotlin",),
            id="titulo",
        ),
        pytest.param(
            "Desarrolladora backend",
            "Zeta Cloud",
            "- Proyectos para Zeta Cloud.\n",
            ("Zeta", "Cloud"),
            id="empresa",
        ),
    ],
)
def test_termino_del_titulo_o_la_empresa_en_el_cv_se_senala(
    title: str, company: str, added: str, expected: tuple[str, ...]
) -> None:
    offer = _offer("1007", title=title, company=company, description=None)
    generator = FakeGenerator(cv=lambda o: _CV + added)
    store = FakeStore()

    report = _run((offer,), generator, store)

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == expected
    assert len(generator.prompts) == 1
    assert store.saved == {}


_SCENARIO_CV = "# Ada Martín\n\n## Experiencia\n\n- Python y Django durante 3 años.\n"
_REQUIREMENTS = "Pedimos Kubernetes, AWS y 5 años de experiencia."
_ADDED_REQUIREMENTS = "Despliegues con Kubernetes y AWS durante 5 años."


def _requirements_offer(linkedin_id: str, title: str) -> ScoredOffer:
    return _offer(
        linkedin_id,
        title=title,
        company="Acme Cloud S.L.",
        description=_REQUIREMENTS,
    )


def test_requisito_de_la_oferta_ausente_del_cv_falla_el_cv() -> None:
    first = _requirements_offer("2001", "Desarrolladora backend")
    second = _requirements_offer("2002", "Ingeniera de datos")

    def cv(offer: ScoredOffer) -> str:
        if offer is first:
            return _SCENARIO_CV + f"- {_ADDED_REQUIREMENTS}\n"
        return _SCENARIO_CV

    generator = FakeGenerator(cv=cv)
    store = FakeStore()
    report = _run((first, second), generator, store, cv=FakeTemplate(_SCENARIO_CV))

    failure = _failure(report, 0)
    assert failure.linkedin_id == "2001"
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("Kubernetes", "AWS", "5")
    first_prompts = [p for p in generator.prompts if first.title in p.content]
    assert len(first_prompts) == 1
    assert _LETTER_MARK not in first_prompts[0].content
    assert isinstance(report.results[1], TailoredApplication)
    assert list(store.saved) == ["2002"]


def test_requisito_de_la_oferta_ausente_de_los_modelos_falla_la_carta() -> None:
    offer = _requirements_offer("2003", "Desarrolladora backend")

    def letter(o: ScoredOffer) -> str:
        return _good_letter(o) + f"\n{_ADDED_REQUIREMENTS}\n"

    generator = FakeGenerator(cv=lambda o: _SCENARIO_CV, letter=letter)
    store = FakeStore()
    report = _run((offer,), generator, store, cv=FakeTemplate(_SCENARIO_CV))

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("Kubernetes", "AWS", "5")
    assert len(generator.prompts) == 2
    assert _LETTER_MARK in generator.prompts[1].content
    assert store.saved == {}


def test_la_carta_puede_nombrar_empresa_y_puesto() -> None:
    offer = _offer(
        "2004",
        title="Ingeniera Kubernetes",
        company="Zeta GmbH",
        description="Pedimos Kubernetes en Zeta GmbH.",
    )
    store = FakeStore()

    report = _run((offer,), FakeGenerator(), store)

    assert isinstance(report.results[0], TailoredApplication)
    assert store.saved == {"2004": (_CV.strip(), _good_letter(offer).strip())}


def test_shortlist_vacia_no_llama_al_generador() -> None:
    generator = FakeGenerator()
    cv, letter = FakeTemplate(_CV), FakeTemplate(_LETTER)

    report = _run((), generator, cv=cv, letter=letter)

    assert report == TailoringReport(results=())
    assert generator.prompts == []
    assert (cv.loads, letter.loads) == (0, 0)


def test_error_al_cargar_un_modelo_falla_antes_de_generar() -> None:
    class LoadError(Exception):
        pass

    generator = FakeGenerator()
    with pytest.raises(LoadError):
        _run(
            (_ACME,),
            generator,
            letter=FakeTemplate(_LETTER, error=LoadError("cover-letter.md")),
        )
    assert generator.prompts == []


def test_quita_la_valla_antes_de_la_guarda_y_de_guardar() -> None:
    store = FakeStore()
    report = _run(
        (_ACME,),
        FakeGenerator(
            cv=lambda o: f"```markdown\n{_CV}```\n",
            letter=lambda o: f"```\n{_good_letter(o)}```",
        ),
        store,
    )

    assert isinstance(report.results[0], TailoredApplication)
    cv, letter = store.saved["1001"]
    assert "```" not in cv and "```" not in letter
    assert cv == _CV.strip()
    assert letter == _good_letter(_ACME).strip()


def test_numeracion_de_lista_no_cuenta_como_cifra() -> None:
    cv = "# Ada Martín\n\n1. Python en Ejemplo Software.\n2) PostgreSQL.\n"
    report = _run((_ACME,), FakeGenerator(cv=lambda o: cv))

    assert isinstance(report.results[0], TailoredApplication)


@pytest.mark.parametrize(
    "error",
    [
        ApplicationDraftStoreError(
            message="El ID de la oferta no es válido para nombrar su carpeta."
        ),
        ApplicationDraftStoreError(
            message="No se pudo guardar la candidatura en /almacen/1001.",
            cause=OSError("disco lleno"),
        ),
    ],
    ids=["id-inseguro", "fallo-de-disco"],
)
def test_error_del_almacen_falla_la_oferta_y_sigue(
    error: ApplicationDraftStoreError,
) -> None:
    store = FakeStore(fail_for={"1001": error})
    report = _run((_ACME, _BETA), FakeGenerator(), store)

    failure = _failure(report, 0)
    assert failure.message == error.message
    _assert_no_private_text(failure.message)
    assert isinstance(report.results[1], TailoredApplication)
    assert list(store.saved) == ["1002"]
