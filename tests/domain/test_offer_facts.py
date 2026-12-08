"""Pruebas del salario y la antigüedad leídos del texto de una oferta."""

from __future__ import annotations

import pytest

from job_helper.domain.job_offer import AnnualSalary
from job_helper.domain.offer_detail import extract_offer_detail
from job_helper.domain.offer_facts import extract_posted_ago, extract_salary


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Madrid · 40.000 € - 50.000 €/año · Jornada completa", (40000, 50000)),
        ("40.000 €/año - 50.000 €/año", (40000, 50000)),
        ("€40,000/yr - €55,000/yr", (40000, 55000)),
        ("€50K - €60K a year", (50000, 60000)),
        ("30.000 € a 36.000 € brutos/año", (30000, 36000)),
        ("Salario: 45K€ brutos al año", (45000, 45000)),
        ("Hasta 35000€", (35000, 35000)),
        ("38.000 euros anuales", (38000, 38000)),
    ],
)
def test_lee_salarios_anuales(text: str, expected: tuple[int, int]) -> None:
    salary = extract_salary(text)
    assert salary is not None
    assert (salary.minimum, salary.maximum) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Sueldo 2.000 €/mes",
        "25 €/hora",
        "bonus de 5.000 €",
        "Equipo de 40 personas",
        "",
        None,
    ],
)
def test_ignora_lo_que_no_es_un_salario_anual(text: str | None) -> None:
    assert extract_salary(text) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Madrid, España · hace 3 días · 40 solicitudes", "hace 3 días"),
        ("Republicada hace una semana", "hace una semana"),
        ("hace 1 mes", "hace un mes"),
        ("hace 5 horas", "hace 5 horas"),
        ("2 weeks ago", "hace 2 semanas"),
        ("an hour ago", "hace una hora"),
        ("Posted 3 days ago", "hace 3 días"),
        ("Descripción", None),
        (None, None),
    ],
)
def test_lee_la_antiguedad(text: str | None, expected: str | None) -> None:
    assert extract_posted_ago(text) == expected


@pytest.mark.parametrize(
    ("salary", "label"),
    [
        (AnnualSalary(minimum=40000, maximum=50000), "40.000–50.000 €/año"),
        (AnnualSalary(minimum=45000, maximum=45000), "45.000 €/año"),
        (AnnualSalary(minimum=None, maximum=60000), "60.000 €/año"),
        (AnnualSalary(minimum=None, maximum=None), "no publicado"),
    ],
)
def test_etiqueta_del_salario(salary: AnnualSalary, label: str) -> None:
    assert salary.label() == label


def test_el_detalle_lee_salario_y_antiguedad_fuera_de_la_descripcion() -> None:
    html = (
        "<main><h1>Desarrolladora backend</h1>"
        "<p>Madrid, España · hace 2 días · 12 solicitudes</p>"
        "<p>40.000 € - 48.000 €/año</p>"
        "<h2>Descripción</h2><p>Empresa fundada hace 10 años.</p>"
        "</main>"
    )
    detail = extract_offer_detail(html)
    assert detail.salary == AnnualSalary(minimum=40000, maximum=48000)
    assert detail.posted_ago == "hace 2 días"


def test_el_salario_de_la_descripcion_sirve_si_no_hay_otro() -> None:
    html = (
        "<main><h1>Analista</h1>"
        "<h2>Descripción</h2><p>Salario: 32.000 € - 38.000 € brutos/año.</p>"
        "</main>"
    )
    detail = extract_offer_detail(html)
    assert detail.salary == AnnualSalary(minimum=32000, maximum=38000)
    assert detail.posted_ago is None
