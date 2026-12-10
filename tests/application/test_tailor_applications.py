"""Pruebas del caso de uso tailor_applications con dobles en memoria.

Cubre los escenarios 7 a 12 y los casos de borde CB-05, CB-07 y CB-08, y las
fuentes de cada guarda: el CV solo se respalda en el CV modelo y la carta en
los modelos, la empresa y el puesto; la descripción de la oferta no es fuente.
La memoria, el generador, las plantillas y el almacén son falsos: ninguna
prueba llama a la API ni escribe en disco. Datos ficticios.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from job_helper.application.application_draft_store import ApplicationDraftStoreError
from job_helper.application.saved_offer_source import SavedOffer
from job_helper.application.tailor_applications import (
    TailorApplicationsCommand,
    TailoredApplication,
    TailoringFailure,
    TailoringReport,
    tailor_applications,
)
from job_helper.application.text_generator import TextGenerationError
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.offer_retention import block_from_cutoff
from job_helper.domain.tailoring_prompt import TailoringPrompt
from job_helper.shared.errors import REASONS

CV = ApplicationDocument.CV
LETTER = ApplicationDocument.COVER_LETTER

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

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
    days_ago: int = 1,
    description: str | None = "Buscamos backend con Python.",
) -> SavedOffer:
    return SavedOffer(
        linkedin_id=linkedin_id,
        title=title,
        company=company,
        description=description,
        saved_at=NOW - timedelta(days=days_ago),
    )


_ACME = _offer("1001", title="Desarrolladora backend", company="Acme Cloud S.L.")
_BETA = _offer(
    "1002", title="Ingeniera de datos", company="Beta Datos S.A.", days_ago=2
)
_GAMMA = _offer(
    "1003", title="Desarrolladora Python", company="Gamma Ficticia", days_ago=3
)
_BLOCKED = _offer(
    "1009", title="Analista bloqueada", company="Delta Antigua", days_ago=40
)


def _good_cv(offer: SavedOffer) -> str:
    return _CV


def _good_letter(offer: SavedOffer) -> str:
    return (
        f"Hola, equipo de {offer.company}:\n\n"
        f"Os escribo por el puesto de {offer.title}.\n\n{_LETTER_MARK}\n"
    )


@dataclass
class FakeOffers:
    """Doble de `SavedOfferSource`: filtra por `saved_since` como el adaptador."""

    offers: tuple[SavedOffer, ...] = ()
    calls: list[datetime] = field(default_factory=list)

    def load_saved_offers(self, *, saved_since: datetime) -> tuple[SavedOffer, ...]:
        self.calls.append(saved_since)
        kept = (o for o in self.offers if o.saved_at >= saved_since)
        return tuple(sorted(kept, key=lambda o: o.saved_at, reverse=True))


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

    cv: Callable[[SavedOffer], str] = _good_cv
    letter: Callable[[SavedOffer], str] = _good_letter
    offers: tuple[SavedOffer, ...] = ()
    prompts: list[TailoringPrompt] = field(default_factory=list)

    def generate(self, prompt: TailoringPrompt) -> str:
        self.prompts.append(prompt)
        offer = next(o for o in self.offers if f"Puesto: {o.title}" in prompt.content)
        if "Carta modelo:" in prompt.content:
            return self.letter(offer)
        return self.cv(offer)


@dataclass
class FakeStore:
    """Doble de `ApplicationDraftStore` con documentos por (ID, documento)."""

    saved: dict[tuple[str, ApplicationDocument], str] = field(default_factory=dict)
    fail_for: dict[str, ApplicationDraftStoreError] = field(default_factory=dict)
    writes: list[tuple[str, ApplicationDocument]] = field(default_factory=list)

    def save(
        self, *, linkedin_id: str, document: ApplicationDocument, text: str
    ) -> Path:
        if linkedin_id in self.fail_for:
            raise self.fail_for[linkedin_id]
        self.writes.append((linkedin_id, document))
        self.saved[(linkedin_id, document)] = text
        return _path(linkedin_id, document)

    def find_drafts(self, linkedin_id: str) -> frozenset[ApplicationDocument]:
        return frozenset(d for (i, d) in self.saved if i == linkedin_id)


def _path(linkedin_id: str, document: ApplicationDocument) -> Path:
    name = "cv.md" if document is CV else "cover-letter.md"
    return Path("/almacen") / linkedin_id / name


def _run(
    ids: tuple[str, ...],
    generator: FakeGenerator,
    store: FakeStore | None = None,
    *,
    document: ApplicationDocument = CV,
    offers: tuple[SavedOffer, ...] = (_ACME, _BETA, _GAMMA, _BLOCKED),
    source: FakeOffers | None = None,
    cv: FakeTemplate | None = None,
    letter: FakeTemplate | None = None,
) -> TailoringReport:
    generator.offers = offers
    execute = tailor_applications(
        offers=source if source is not None else FakeOffers(offers),
        cv=cv or FakeTemplate(_CV),
        cover_letter=letter or FakeTemplate(_LETTER),
        generator=generator,
        store=store if store is not None else FakeStore(),
        clock=lambda: NOW,
    )
    return execute(TailorApplicationsCommand(linkedin_ids=ids, document=document))


def _failure(report: TailoringReport, index: int) -> TailoringFailure:
    result = report.results[index]
    assert isinstance(result, TailoringFailure)
    return result


def _assert_no_private_text(message: str) -> None:
    assert _CV.strip() not in message
    assert _LETTER_MARK not in message
    assert "Buscamos backend" not in message


def test_solo_cv_no_toca_la_carta() -> None:
    """Escenario 7: solo `cv.md`, sin cargar la carta ni pedir prompts de carta."""
    store = FakeStore(saved={("1002", LETTER): "carta previa de Beta"})
    cv, letter = FakeTemplate(_CV), FakeTemplate(_LETTER)
    generator = FakeGenerator()

    report = _run(("1001", "1002"), generator, store, cv=cv, letter=letter)

    assert report == TailoringReport(
        results=(
            TailoredApplication(
                linkedin_id="1001",
                title=_ACME.title,
                company=_ACME.company,
                document=CV,
                path=_path("1001", CV),
            ),
            TailoredApplication(
                linkedin_id="1002",
                title=_BETA.title,
                company=_BETA.company,
                document=CV,
                path=_path("1002", CV),
            ),
        ),
        unknown_ids=(),
    )
    assert store.writes == [("1001", CV), ("1002", CV)]
    assert store.saved[("1002", LETTER)] == "carta previa de Beta"
    assert (cv.loads, letter.loads) == (1, 0)
    assert len(generator.prompts) == 2
    for prompt in generator.prompts:
        assert "Carta modelo:" not in prompt.content
        assert _LETTER_MARK not in prompt.content


def test_cv_no_necesita_la_carta_modelo() -> None:
    """RF-09: el CV se genera aunque la carta modelo no se pueda leer."""

    class LoadError(Exception):
        pass

    report = _run(
        ("1001",),
        FakeGenerator(),
        letter=FakeTemplate(_LETTER, error=LoadError("cover-letter.md")),
    )

    assert isinstance(report.results[0], TailoredApplication)


def test_solo_carta_no_toca_el_cv() -> None:
    """Escenario 8: solo `cover-letter.md`, que nombra empresa y puesto."""
    store = FakeStore(saved={("1001", CV): "cv previo de Acme"})
    cv, letter = FakeTemplate(_CV), FakeTemplate(_LETTER)
    generator = FakeGenerator()

    report = _run(("1001",), generator, store, document=LETTER, cv=cv, letter=letter)

    assert report.results == (
        TailoredApplication(
            linkedin_id="1001",
            title=_ACME.title,
            company=_ACME.company,
            document=LETTER,
            path=_path("1001", LETTER),
        ),
    )
    assert store.writes == [("1001", LETTER)]
    written = store.saved[("1001", LETTER)]
    assert _ACME.company in written and _ACME.title in written
    assert store.saved[("1001", CV)] == "cv previo de Acme"
    assert (cv.loads, letter.loads) == (1, 1)
    assert len(generator.prompts) == 1
    assert "Carta modelo:" in generator.prompts[0].content


@pytest.mark.parametrize("missing", ["cv", "letter"])
def test_carta_necesita_cv_y_carta_modelo(missing: str) -> None:
    """RF-09 y CB-07: sin uno de los dos modelos, la carta no se genera."""

    class LoadError(Exception):
        pass

    templates = {
        "cv": FakeTemplate(_CV),
        "letter": FakeTemplate(_LETTER),
    }
    templates[missing] = FakeTemplate("", error=LoadError(missing))
    generator = FakeGenerator()
    store = FakeStore()

    with pytest.raises(LoadError):
        _run(
            ("1001",),
            generator,
            store,
            document=LETTER,
            cv=templates["cv"],
            letter=templates["letter"],
        )
    assert generator.prompts == []
    assert store.writes == []


def test_ids_no_guardados_bloqueados_y_repetidos() -> None:
    """Escenario 9 y CB-05: un resultado, dos no guardados, una llamada."""
    generator = FakeGenerator()
    store = FakeStore()

    report = _run(("1001", "desconocido", "1009", "1001"), generator, store)

    assert [r.linkedin_id for r in report.results] == ["1001"]
    assert isinstance(report.results[0], TailoredApplication)
    assert report.unknown_ids == ("desconocido", "1009")
    assert len(generator.prompts) == 1
    assert store.writes == [("1001", CV)]


def test_pide_las_ofertas_desde_el_inicio_del_bloqueo() -> None:
    """RF-01: el corte es el inicio del bloqueo según el reloj."""
    source = FakeOffers((_ACME,))

    _run(("1001",), FakeGenerator(), source=source, offers=(_ACME,))

    assert source.calls == [block_from_cutoff(NOW)]


def test_respeta_el_orden_de_la_lista() -> None:
    """RF-06: el orden es el de la lista, no el de `saved_at`."""
    report = _run(("1003", "1001", "1002"), FakeGenerator())

    assert [r.linkedin_id for r in report.results] == ["1003", "1001", "1002"]


def test_sin_ids_guardados_no_carga_ni_genera() -> None:
    """Escenario 10: solo no guardados, sin cargar modelos ni generar."""
    generator = FakeGenerator()
    cv, letter = FakeTemplate(_CV), FakeTemplate(_LETTER)
    store = FakeStore()

    report = _run(
        ("desconocido", "1009"), generator, store, document=LETTER, cv=cv, letter=letter
    )

    assert report == TailoringReport(results=(), unknown_ids=("desconocido", "1009"))
    assert generator.prompts == []
    assert (cv.loads, letter.loads) == (0, 0)
    assert store.writes == []


def test_lista_vacia_no_carga_nada() -> None:
    """Sin IDs, informe vacío sin leer la memoria ni los modelos."""
    source = FakeOffers((_ACME,))
    generator = FakeGenerator()
    cv, letter = FakeTemplate(_CV), FakeTemplate(_LETTER)

    report = _run((), generator, source=source, cv=cv, letter=letter)

    assert report == TailoringReport(results=())
    assert source.calls == []
    assert generator.prompts == []
    assert (cv.loads, letter.loads) == (0, 0)


def test_oferta_descartada_se_puede_generar() -> None:
    """CB-08: el caso de uso no mira el estado; una descartada sigue guardada."""
    report = _run(("1002",), FakeGenerator(), document=LETTER)

    assert isinstance(report.results[0], TailoredApplication)


def test_cada_modelo_se_carga_una_vez() -> None:
    cv, letter = FakeTemplate(_CV), FakeTemplate(_LETTER)

    _run(("1001", "1002"), FakeGenerator(), document=LETTER, cv=cv, letter=letter)

    assert (cv.loads, letter.loads) == (1, 1)


def test_comprobaciones_por_oferta_en_una_ejecucion() -> None:
    """Escenario 11: cifra inventada, texto vacío y válida en el mismo lote."""

    def cv(offer: SavedOffer) -> str:
        if offer is _ACME:
            return _CV + "- Lideré un equipo de 12 personas.\n"
        if offer is _BETA:
            return "   \n"
        return _CV

    store = FakeStore()
    report = _run(("1001", "1002", "1003"), FakeGenerator(cv=cv), store)

    first, second = _failure(report, 0), _failure(report, 1)
    assert (first.message, first.unsupported) == (_UNSUPPORTED, ("12",))
    assert (second.message, second.unsupported) == (_EMPTY, ())
    assert isinstance(report.results[2], TailoredApplication)
    assert store.writes == [("1003", CV)]


def test_cifra_inventada_en_el_cv_codigo() -> None:
    """Código `cv.text.unsupported_claims` sale como fallo de la oferta."""
    store = FakeStore()
    report = _run(
        ("1001",), FakeGenerator(cv=lambda o: _CV + "- 12 proyectos.\n"), store
    )

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("12",)
    assert store.writes == []


def test_termino_inventado_en_la_carta_falla_la_oferta() -> None:
    """Código `cover_letter.text.unsupported_claims`."""

    def letter(offer: SavedOffer) -> str:
        return _good_letter(offer) + "\nDomino Kubernetes desde hace tiempo.\n"

    store = FakeStore()
    report = _run(("1001",), FakeGenerator(letter=letter), store, document=LETTER)

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("Kubernetes",)
    assert store.writes == []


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
    letter: Callable[[SavedOffer], str],
) -> None:
    """Código `cover_letter.text.offer_not_named`."""
    store = FakeStore()
    report = _run(
        ("1001", "1002"), FakeGenerator(letter=letter), store, document=LETTER
    )

    for index in (0, 1):
        failure = _failure(report, index)
        assert failure.message == _NOT_NAMED
        assert failure.unsupported == ()
    assert store.writes == []


@pytest.mark.parametrize(
    "text",
    ["", "   \n", "```\n```", "```markdown\n\n```"],
    ids=["vacio", "espacios", "valla", "valla-con-lenguaje"],
)
@pytest.mark.parametrize("document", [CV, LETTER], ids=["cv", "carta"])
def test_texto_vacio_falla(text: str, document: ApplicationDocument) -> None:
    """Códigos `cv.text.empty_text` y `cover_letter.text.empty_text`."""
    generator = FakeGenerator(cv=lambda o: text, letter=lambda o: text)
    store = FakeStore()
    report = _run(("1001",), generator, store, document=document)

    failure = _failure(report, 0)
    assert failure.message == _EMPTY
    assert store.writes == []


def test_fuentes_de_la_guarda_por_documento() -> None:
    """Escenario 12: un término solo de la carta modelo vale en la carta, no en CV."""
    letter_template = FakeTemplate(_LETTER + "Trabajé con Kubernetes.\n")

    cv_report = _run(
        ("1001",),
        FakeGenerator(
            cv=lambda o: _CV + "- Despliegues con Kubernetes en producción.\n"
        ),
        letter=letter_template,
    )
    letter_report = _run(
        ("1001",),
        FakeGenerator(letter=lambda o: _good_letter(o) + "\nTrabajé con Kubernetes.\n"),
        document=LETTER,
        letter=FakeTemplate(_LETTER + "Trabajé con Kubernetes.\n"),
    )

    assert _failure(cv_report, 0).unsupported == ("Kubernetes",)
    assert isinstance(letter_report.results[0], TailoredApplication)


def test_cv_de_la_carta_es_fuente_valida_de_la_carta() -> None:
    """RF-08: las fuentes de la carta incluyen `cv.md`."""
    report = _run(
        ("1001",),
        FakeGenerator(letter=lambda o: _good_letter(o) + "\nUso PostgreSQL.\n"),
        document=LETTER,
    )

    assert isinstance(report.results[0], TailoredApplication)


def test_error_del_generador_no_para_las_demas() -> None:
    secret = "sk-ficticia-no-real"

    def cv(offer: SavedOffer) -> str:
        if offer is _ACME:
            raise TextGenerationError(
                message="La API de OpenCode respondió con el estado HTTP 401.",
                cause=RuntimeError(f"Bearer {secret}"),
            )
        return _CV

    store = FakeStore()
    report = _run(("1001", "1002", "1003"), FakeGenerator(cv=cv), store)

    failure = _failure(report, 0)
    assert failure.message == "La API de OpenCode respondió con el estado HTTP 401."
    assert secret not in failure.message
    _assert_no_private_text(failure.message)
    assert [type(r) for r in report.results[1:]] == [TailoredApplication] * 2
    assert store.writes == [("1002", CV), ("1003", CV)]


def test_error_no_previsto_sale_del_caso_de_uso() -> None:
    def cv(offer: SavedOffer) -> str:
        raise RuntimeError("fallo no previsto")

    with pytest.raises(RuntimeError, match="fallo no previsto"):
        _run(("1001",), FakeGenerator(cv=cv))


def test_oferta_sin_descripcion_usa_modelos_titulo_y_empresa() -> None:
    no_description = _offer(
        "1004",
        title="Desarrolladora backend",
        company="Acme Cloud S.L.",
        description=None,
    )
    generator = FakeGenerator()

    report = _run(("1004",), generator, offers=(no_description,), document=LETTER)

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
        ("1004",),
        FakeGenerator(cv=lambda o: _CV + "- Proyectos con Django.\n"),
        offers=(no_description,),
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
        ("1005",),
        FakeGenerator(cv=lambda o: _CV + "- Proyectos con Django en 3 réplicas.\n"),
        store,
        offers=(offer,),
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
        ("1006",),
        FakeGenerator(
            cv=lambda o: _CV + "- Proyectos con PostgreSQL durante 5 años.\n"
        ),
        offers=(offer,),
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

    report = _run(("1007",), generator, store, offers=(offer,))

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == expected
    assert len(generator.prompts) == 1
    assert store.saved == {}


_SCENARIO_CV = "# Ada Martín\n\n## Experiencia\n\n- Python y Django durante 3 años.\n"
_REQUIREMENTS = "Pedimos Kubernetes, AWS y 5 años de experiencia."
_ADDED_REQUIREMENTS = "Despliegues con Kubernetes y AWS durante 5 años."


def _requirements_offer(linkedin_id: str, title: str) -> SavedOffer:
    return _offer(
        linkedin_id,
        title=title,
        company="Acme Cloud S.L.",
        description=_REQUIREMENTS,
    )


def test_requisito_de_la_oferta_ausente_del_cv_falla_el_cv() -> None:
    first = _requirements_offer("2001", "Desarrolladora backend")
    second = _requirements_offer("2002", "Ingeniera de datos")

    def cv(offer: SavedOffer) -> str:
        if offer is first:
            return _SCENARIO_CV + f"- {_ADDED_REQUIREMENTS}\n"
        return _SCENARIO_CV

    generator = FakeGenerator(cv=cv)
    store = FakeStore()
    report = _run(
        ("2001", "2002"),
        generator,
        store,
        offers=(first, second),
        cv=FakeTemplate(_SCENARIO_CV),
    )

    failure = _failure(report, 0)
    assert failure.linkedin_id == "2001"
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("Kubernetes", "AWS", "5")
    first_prompts = [p for p in generator.prompts if first.title in p.content]
    assert len(first_prompts) == 1
    assert _LETTER_MARK not in first_prompts[0].content
    assert isinstance(report.results[1], TailoredApplication)
    assert store.writes == [("2002", CV)]


def test_requisito_de_la_oferta_ausente_de_los_modelos_falla_la_carta() -> None:
    offer = _requirements_offer("2003", "Desarrolladora backend")

    def letter(o: SavedOffer) -> str:
        return _good_letter(o) + f"\n{_ADDED_REQUIREMENTS}\n"

    generator = FakeGenerator(letter=letter)
    store = FakeStore()
    report = _run(
        ("2003",),
        generator,
        store,
        document=LETTER,
        offers=(offer,),
        cv=FakeTemplate(_SCENARIO_CV),
    )

    failure = _failure(report, 0)
    assert failure.message == _UNSUPPORTED
    assert failure.unsupported == ("Kubernetes", "AWS", "5")
    assert len(generator.prompts) == 1
    assert _LETTER_MARK in generator.prompts[0].content
    assert store.saved == {}


@pytest.mark.parametrize(
    ("title", "company"),
    [
        pytest.param("Ingeniera Kubernetes", "Zeta GmbH", id="termino"),
        pytest.param("Desarrolladora backend 2027", "Omega 360 S.L.", id="cifra"),
    ],
)
def test_la_carta_puede_nombrar_empresa_y_puesto(title: str, company: str) -> None:
    offer = _offer(
        "2004",
        title=title,
        company=company,
        description=f"Pedimos Kubernetes en {company}.",
    )
    store = FakeStore()

    report = _run(("2004",), FakeGenerator(), store, document=LETTER, offers=(offer,))

    assert isinstance(report.results[0], TailoredApplication)
    assert store.saved == {("2004", LETTER): _good_letter(offer).strip()}


def test_termino_de_la_descripcion_y_del_cv_modelo_no_se_senala_en_la_carta() -> None:
    """CB-01 en la carta: la descripción no es fuente, pero `cv.md` sí."""
    offer = _offer(
        "2005",
        title="Desarrolladora backend",
        company="Acme Cloud S.L.",
        description="Usamos PostgreSQL desde hace 5 años.",
    )

    def letter(o: SavedOffer) -> str:
        return _good_letter(o) + "\nLlevo 5 años con PostgreSQL.\n"

    report = _run(
        ("2005",), FakeGenerator(letter=letter), document=LETTER, offers=(offer,)
    )

    assert isinstance(report.results[0], TailoredApplication)


def test_fallo_de_la_carta_por_requisito_no_para_las_demas() -> None:
    """CB-03 en la carta: la oferta señalada falla y la siguiente se guarda."""
    first = _requirements_offer("2006", "Desarrolladora backend")
    second = _requirements_offer("2007", "Ingeniera de datos")

    def letter(o: SavedOffer) -> str:
        extra = f"\n{_ADDED_REQUIREMENTS}\n" if o is first else ""
        return _good_letter(o) + extra

    store = FakeStore()
    report = _run(
        ("2006", "2007"),
        FakeGenerator(letter=letter),
        store,
        document=LETTER,
        offers=(first, second),
        cv=FakeTemplate(_SCENARIO_CV),
    )

    failure = _failure(report, 0)
    assert failure.linkedin_id == "2006"
    assert failure.unsupported == ("Kubernetes", "AWS", "5")
    assert isinstance(report.results[1], TailoredApplication)
    assert store.writes == [("2007", LETTER)]


def test_quita_la_valla_antes_de_la_guarda_y_de_guardar() -> None:
    store = FakeStore()
    _run(("1001",), FakeGenerator(cv=lambda o: f"```markdown\n{_CV}```\n"), store)
    _run(
        ("1001",),
        FakeGenerator(letter=lambda o: f"```\n{_good_letter(o)}```"),
        store,
        document=LETTER,
    )

    assert store.saved[("1001", CV)] == _CV.strip()
    assert store.saved[("1001", LETTER)] == _good_letter(_ACME).strip()


def test_numeracion_de_lista_no_cuenta_como_cifra() -> None:
    cv = "# Ada Martín\n\n1. Python en Ejemplo Software.\n2) PostgreSQL.\n"
    report = _run(("1001",), FakeGenerator(cv=lambda o: cv))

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
    report = _run(("1001", "1002"), FakeGenerator(), store)

    failure = _failure(report, 0)
    assert failure.message == error.message
    _assert_no_private_text(failure.message)
    assert isinstance(report.results[1], TailoredApplication)
    assert store.writes == [("1002", CV)]
