"""Pruebas de la guarda contra cifras y términos inventados y de sus fuentes.

`_SOURCES` es un conjunto arbitrario para probar `find_unsupported_claims`; las
fuentes de cada documento las fijan `cv_claim_sources` y
`cover_letter_claim_sources`. Datos ficticios: Ada Martín y las plantillas de
ejemplo de la raíz.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from job_helper.domain.invention_guard import (
    cover_letter_claim_sources,
    cv_claim_sources,
    find_unsupported_claims,
    names_offer,
)

_ROOT = Path(__file__).resolve().parents[2]
_CV = (_ROOT / "cv.example.md").read_text(encoding="utf-8")
_LETTER = (_ROOT / "cover-letter.example.md").read_text(encoding="utf-8")
_TITLE = "Desarrolladora backend"
_COMPANY = "Acme Cloud S.L."
_DESCRIPTION = "Buscamos backend con Python, AWS y Kubernetes para un equipo remoto."
_SOURCES = (_CV, _LETTER, _TITLE, _COMPANY, _DESCRIPTION)


def test_senala_cifra_ausente() -> None:
    text = "Mantengo 4 APIs HTTP que usan unos 5000 clientes al día."

    assert find_unsupported_claims(text, sources=_SOURCES) == ("5000",)


def test_cifra_de_las_fuentes_solo_vale_como_serie_completa() -> None:
    # «20» aparece dentro de «2000» y «2022», pero nunca como serie completa.
    text = "Reduje un 20 % el tiempo de respuesta."

    assert find_unsupported_claims(text, sources=_SOURCES) == ("20",)


def test_senala_termino_tecnico_ausente() -> None:
    text = "Trabajo con Python, Kotlin y GraphQL en Acme Cloud S.L."

    assert find_unsupported_claims(text, sources=_SOURCES) == ("Kotlin", "GraphQL")


def test_senala_cada_forma_de_termino_tecnico() -> None:
    text = "Uso iOS, K8s, C++, C#, Node.js y CI/CD a diario con Terraform."

    assert find_unsupported_claims(text, sources=_SOURCES) == (
        "iOS",
        "K8s",
        "8",
        "C++",
        "C#",
        "Node.js",
        "CI/CD",
        "Terraform",
    )


def test_devuelve_en_orden_de_aparicion_y_sin_repetir() -> None:
    text = "Uso Rust y 7 equipos. Uso rust, RUST con 7 servicios y Rust."

    assert find_unsupported_claims(text, sources=_SOURCES) == ("Rust", "7")


def test_acepta_cifras_y_terminos_de_las_fuentes() -> None:
    text = (
        "Con AWS y KUBERNETES en el horizonte, mantengo 4 APIs HTTP con python y "
        "postgresql para unos 2000 clientes al día; reduje un 30 % el tiempo de "
        "respuesta con PyTest y DOCKER desde 2022. Grado en Ingenieria Informatica "
        "por la universidad de ejemplo, 2021."
    )

    assert find_unsupported_claims(text, sources=_SOURCES) == ()


def test_las_plantillas_y_la_carta_adaptada_pasan_la_guarda() -> None:
    letter = (
        "# Carta de presentación\n\n"
        f"Hola, equipo de {_COMPANY}:\n\n"
        f"Os escribo por el puesto de {_TITLE}. Soy Ada Martín y llevo tres años "
        "en Ejemplo Software S.L. manteniendo APIs HTTP con Python y PostgreSQL.\n\n"
        "Un saludo,\n\nAda Martín\n"
    )

    assert find_unsupported_claims(_CV, sources=_SOURCES) == ()
    assert find_unsupported_claims(_LETTER, sources=_SOURCES) == ()
    assert find_unsupported_claims(letter, sources=_SOURCES) == ()


def test_ignora_numeracion_de_lista_y_principio_de_frase() -> None:
    text = (
        "# Logros\n"
        "## Resultados\n"
        "1. Mantengo APIs HTTP.\n"
        "  2) Reviso el código.\n"
        "10. Escribo pruebas.\n"
        "- Trabajo en remoto.\n"
        "* Cuido la calidad.\n"
        "> Nota breve.\n"
        "**Destaco** las pruebas. Además reviso código! Luego pregunto? Siempre.\n"
        "Lema: Calidad primero. ¿Hablamos? ¡Gracias!\n"
    )

    assert find_unsupported_claims(text, sources=_SOURCES) == ()


def test_mayuscula_fuera_de_principio_de_frase_es_termino() -> None:
    text = "Trabajo en remoto con Kotlin."

    assert find_unsupported_claims(text, sources=_SOURCES) == ("Kotlin",)


def test_fuentes_vacias_senalan_todo() -> None:
    text = "Uso PostgreSQL desde 2022."

    assert find_unsupported_claims(text, sources=()) == ("PostgreSQL", "2022")


def test_names_offer() -> None:
    letter = (
        "Hola, equipo de acme cloud s.l.:\n\n"
        "Os escribo por el puesto de DESARROLLADORA BACKEND."
    )

    assert names_offer(letter, company=_COMPANY, title=_TITLE)
    assert not names_offer(
        "Hola, equipo de Acme Cloud S.L.: os escribo por el puesto.",
        company=_COMPANY,
        title=_TITLE,
    )
    assert not names_offer(
        "Hola: os escribo por el puesto de Desarrolladora backend.",
        company=_COMPANY,
        title=_TITLE,
    )
    assert not names_offer(
        "Hola, equipo de Acme: puesto de Desarrolladora backend.",
        company=_COMPANY,
        title=_TITLE,
    )


def test_fuentes_del_cv_son_solo_el_cv_modelo() -> None:
    assert cv_claim_sources(cv=_CV) == (_CV,)


def test_fuentes_de_la_carta_no_llevan_la_descripcion() -> None:
    sources = cover_letter_claim_sources(
        cv=_CV, cover_letter=_LETTER, company=_COMPANY, title=_TITLE
    )

    assert sources == (_CV, _LETTER, _COMPANY, _TITLE)
    assert _DESCRIPTION not in sources
    assert _DESCRIPTION not in cv_claim_sources(cv=_CV)


_SCENARIO_CV = "# Ada Martín\n\n- Python y Django durante 3 años.\n"


@pytest.mark.parametrize(
    "sources",
    [
        pytest.param(cv_claim_sources(cv=_SCENARIO_CV), id="cv"),
        pytest.param(
            cover_letter_claim_sources(
                cv=_SCENARIO_CV, cover_letter=_LETTER, company=_COMPANY, title=_TITLE
            ),
            id="carta",
        ),
    ],
)
def test_requisito_de_la_oferta_ausente_del_cv_se_senala(
    sources: tuple[str, ...],
) -> None:
    text = _SCENARIO_CV + "- Despliegues con Kubernetes y AWS durante 5 años.\n"

    assert find_unsupported_claims(text, sources=sources) == ("Kubernetes", "AWS", "5")


def test_la_carta_puede_nombrar_empresa_y_puesto_pero_el_cv_no() -> None:
    company, title = "Zeta GmbH", "Ingeniera Kubernetes"
    text = f"Os escribo por el puesto de {title} en {company}."
    letter_sources = cover_letter_claim_sources(
        cv=_SCENARIO_CV, cover_letter=_LETTER, company=company, title=title
    )

    assert find_unsupported_claims(text, sources=letter_sources) == ()
    assert find_unsupported_claims(text, sources=cv_claim_sources(cv=_SCENARIO_CV)) == (
        "Ingeniera",
        "Kubernetes",
        "Zeta",
        "GmbH",
    )
