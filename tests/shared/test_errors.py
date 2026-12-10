"""Pruebas del catálogo en shared (escenarios 2 y 3; escenario 9 de la adaptación)."""

from pathlib import Path

import pytest

from job_helper.shared.errors import (
    REASONS,
    DomainError,
    Kind,
    domain_error,
    fail,
)


def test_catalog_is_shared() -> None:
    errors_path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "job_helper"
        / "shared"
        / "errors.py"
    )
    import job_helper.shared.errors as errors_module

    assert Path(errors_module.__file__).resolve() == errors_path.resolve()
    assert not (
        Path(__file__).resolve().parents[2]
        / "src"
        / "job_helper"
        / "domain"
        / "errors.py"
    ).exists()
    assert set(REASONS) == {
        "weights_sum",
        "no_roles",
        "unknown_location",
        "several_locations",
        "geo_mismatch",
        "invalid_posted_within",
        "unsupported_claims",
        "offer_not_named",
        "empty_text",
        "not_markable",
    }
    assert REASONS["weights_sum"].kind == Kind.VALIDATION
    assert all(spec.kind == Kind.VALIDATION for spec in REASONS.values())


def test_domain_error_factory() -> None:
    origin = RuntimeError("causa")
    error = domain_error("entity", "weights_sum", origin)
    assert isinstance(error, DomainError)
    assert error.code == "entity.weights_sum"
    assert error.kind == Kind.VALIDATION
    assert error.cause is origin

    with pytest.raises(DomainError) as exc_info:
        fail("rubric", "weights_sum")
    assert exc_info.value.code == "rubric.weights_sum"


@pytest.mark.parametrize(
    ("entity", "reason"),
    [
        ("cv.text", "unsupported_claims"),
        ("cover_letter.text", "unsupported_claims"),
        ("cover_letter.text", "offer_not_named"),
        ("cv.text", "empty_text"),
    ],
)
def test_motivos_de_la_adaptacion_son_de_validacion(entity: str, reason: str) -> None:
    assert REASONS[reason].kind == Kind.VALIDATION
    assert REASONS[reason].message

    with pytest.raises(DomainError) as exc_info:
        fail(entity, reason)
    assert exc_info.value.code == f"{entity}.{reason}"
    assert exc_info.value.kind == Kind.VALIDATION
    assert exc_info.value.message == REASONS[reason].message


def test_motivo_not_markable_es_de_validacion() -> None:
    spec = REASONS["not_markable"]
    assert spec.kind == Kind.VALIDATION
    assert spec.message

    with pytest.raises(DomainError) as exc_info:
        fail("offer.state", "not_markable")
    assert exc_info.value.code == "offer.state.not_markable"
    assert exc_info.value.kind == Kind.VALIDATION
    assert exc_info.value.message == spec.message


def test_mensaje_de_unsupported_claims_solo_da_los_modelos_por_fuente() -> None:
    message = REASONS["unsupported_claims"].message.lower()

    assert "modelos" in message
    assert "carta" in message
    assert "empresa" in message
    assert "puesto" in message
    assert "ni en la oferta" not in message
    assert "o en la oferta" not in message
    assert "están en la oferta" not in message
    assert "descripción" not in message
