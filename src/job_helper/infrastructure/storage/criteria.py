"""Carga de criterios desde un fichero YAML local."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from job_helper.domain.criteria import Criteria
from job_helper.domain.modality import Modality
from job_helper.shared.errors import DomainError


class CriteriaLoadError(Exception):
    def __init__(self, *, path: Path, field: str) -> None:
        self.path = path
        self.field = field
        parts = [f"No se pudieron cargar los criterios desde {path}"]
        if field:
            parts.append(f"campo: {field}")
        super().__init__(". ".join(parts))


class FileCriteriaSource:
    """Satisface el puerto `CriteriaSource` con el cargador de `load_criteria`."""

    def __init__(self, path: str | Path = "criteria.yaml") -> None:
        self._path = Path(path)

    def load(self) -> Criteria:
        return load_criteria(self._path)


def load_criteria(path: str | Path = "criteria.yaml") -> Criteria:
    criteria_path = Path(path)

    try:
        text = criteria_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as cause:
        raise CriteriaLoadError(path=criteria_path, field="") from cause

    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as cause:
        raise CriteriaLoadError(path=criteria_path, field="") from cause

    if not isinstance(document, dict):
        raise CriteriaLoadError(path=criteria_path, field="")

    mapped = _map_searches_modalities(document, criteria_path)

    try:
        return Criteria.model_validate(mapped)
    except DomainError as cause:
        field = _domain_error_field(cause)
        raise CriteriaLoadError(path=criteria_path, field=field) from cause
    except ValidationError as cause:
        field = _validation_error_field(cause)
        raise CriteriaLoadError(path=criteria_path, field=field) from cause


def _domain_error_field(error: DomainError) -> str:
    if error.field:
        return f"{error.entity}.{error.field}"
    return error.entity


def _validation_error_field(error: ValidationError) -> str:
    first = error.errors()[0]
    return _format_loc(tuple(first["loc"]))


def _format_loc(loc: tuple[Any, ...]) -> str:
    parts: list[str] = []
    for segment in loc:
        if isinstance(segment, int):
            parts.append(str(segment))
            continue
        name = str(segment)
        if (
            name == "modalities"
            and len(loc) >= 3
            and loc[0] == "searches"
            and isinstance(loc[1], int)
        ):
            name = "modality"
        parts.append(name)
    return ".".join(parts)


def _map_searches_modalities(document: dict[str, Any], path: Path) -> dict[str, Any]:
    searches = document.get("searches")
    if not isinstance(searches, list):
        return document

    mapped = dict(document)
    new_searches: list[Any] = []
    for index, search in enumerate(searches):
        if not isinstance(search, dict):
            _raise(path, f"searches.{index}")
        has_modality = "modality" in search
        has_modalities = "modalities" in search
        if has_modality and has_modalities:
            _raise(path, f"searches.{index}.modality")
        if has_modalities and not has_modality:
            _raise(path, f"searches.{index}.modalities")
        if not has_modality:
            _raise(path, f"searches.{index}.modality")

        raw = search["modality"]
        updated = dict(search)
        if raw is None:
            _raise(path, f"searches.{index}.modality")

        if isinstance(raw, str):
            try:
                Modality(raw)
            except ValueError as cause:
                _raise(path, f"searches.{index}.modality", cause)
            del updated["modality"]
            updated["modalities"] = [raw]
        elif isinstance(raw, list):
            modalities: list[str] = []
            for item_index, item in enumerate(raw):
                if not isinstance(item, str):
                    _raise(path, f"searches.{index}.modality.{item_index}")
                try:
                    Modality(item)
                except ValueError as cause:
                    _raise(path, f"searches.{index}.modality.{item_index}", cause)
                modalities.append(item)
            del updated["modality"]
            updated["modalities"] = modalities
        else:
            _raise(path, f"searches.{index}.modality")

        new_searches.append(updated)

    mapped["searches"] = new_searches
    return mapped


def _raise(path: Path, field: str, cause: BaseException | None = None) -> None:
    if cause is None:
        raise CriteriaLoadError(path=path, field=field)
    raise CriteriaLoadError(path=path, field=field) from cause


def save_criteria(document: dict[str, Any], path: str | Path) -> Criteria:
    """Escribe `document` como YAML en `path` solo si carga como `Criteria`.

    Escribe primero un fichero temporal al lado y lo valida con `load_criteria`;
    si no carga, lo borra y `path` queda como estaba.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_name(target.name + ".tmp")
    draft.write_text(
        yaml.safe_dump(document, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    try:
        criteria = load_criteria(draft)
    except CriteriaLoadError:
        draft.unlink(missing_ok=True)
        raise
    draft.replace(target)
    return criteria
