"""Puerto del almacén de candidaturas: el CV y la carta generados de una oferta."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable


class ApplicationDraftStoreError(Exception):
    """Error técnico al guardar una candidatura.

    `message` es un texto seguro para mostrar: no incluye el texto del CV ni
    de la carta. La causa, si la hay, va en `__cause__`.
    """

    def __init__(self, *, message: str, cause: BaseException | None = None) -> None:
        self.message = message
        super().__init__(message)
        if cause is not None:
            self.__cause__ = cause


@dataclass(frozen=True, slots=True)
class SavedApplication:
    """Rutas de los dos ficheros escritos de una candidatura."""

    cv_path: Path
    cover_letter_path: Path


@runtime_checkable
class ApplicationDraftStore(Protocol):
    """Guarda el CV y la carta de una oferta y sustituye los que hubiera."""

    def save(
        self, *, linkedin_id: str, cv: str, cover_letter: str
    ) -> SavedApplication: ...
