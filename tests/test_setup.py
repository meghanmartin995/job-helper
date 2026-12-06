"""Pruebas de la configuración desde el formulario (`job_helper.bootstrap.setup`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from job_helper.bootstrap import DailyShortlistError, load_setup, save_setup
from job_helper.domain.profile_terms import parse_profile_terms
from job_helper.domain.seniority import Seniority
from job_helper.infrastructure.storage.criteria import (
    CriteriaLoadError,
    load_criteria,
    save_criteria,
)


def _answers(**changes: Any) -> dict[str, Any]:
    answers = {
        "role": "Frontend developer",
        "location": "Madrid",
        "modality": "hybrid",
        "seniority": "mid",
        "salary": "32.000",
        "skills": "React, TypeScript y CSS",
        "learning": "",
    }
    answers.update(changes)
    return answers


def test_escribe_criterios_y_perfil_que_cargan(tmp_path: Path) -> None:
    save_setup(root=tmp_path, answers=_answers())

    criteria = load_criteria(tmp_path / "criteria.yaml")
    assert criteria.searches[0].roles == ("Frontend developer",)
    assert criteria.preferences.salary.minimum == 32000
    assert criteria.preferences.desired_seniority == Seniority.MID

    terms = parse_profile_terms((tmp_path / "profile.md").read_text("utf-8"))
    assert terms.dominated == ("react", "typescript", "css")
    assert terms.learning == ()


def test_guarda_las_respuestas_para_editarlas(tmp_path: Path) -> None:
    assert load_setup(root=tmp_path) is None
    save_setup(root=tmp_path, answers=_answers(learning="Go"))
    assert load_setup(root=tmp_path) == {
        "role": "Frontend developer",
        "location": "Madrid",
        "modality": "hybrid",
        "seniority": "mid",
        "salary": 32000,
        "skills": "React, TypeScript y CSS",
        "learning": "Go",
    }


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"role": "  "}, "Escribe el puesto que buscas."),
        ({"location": "Lima"}, "Elige dónde buscar."),
        ({"modality": "luna"}, "Elige la modalidad."),
        ({"seniority": "jefe"}, "Elige tu nivel."),
        ({"salary": "mucho"}, "El salario debe ser un número."),
        ({"salary": "-5"}, "El salario debe ser un número."),
        ({"skills": ""}, "Escribe al menos una tecnología que domines."),
    ],
)
def test_respuestas_invalidas_no_escriben_nada(
    tmp_path: Path, changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(DailyShortlistError) as caught:
        save_setup(root=tmp_path, answers=_answers(**changes))
    assert caught.value.message == message
    assert list(tmp_path.iterdir()) == []


def test_save_criteria_no_pisa_un_fichero_valido_con_uno_invalido(
    tmp_path: Path,
) -> None:
    target = tmp_path / "criteria.yaml"
    target.write_text("original\n", encoding="utf-8")
    with pytest.raises(CriteriaLoadError):
        save_criteria({"searches": []}, target)
    assert target.read_text(encoding="utf-8") == "original\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["criteria.yaml"]
