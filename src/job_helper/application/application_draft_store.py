"""Puerto del almacén de candidaturas: el CV y la carta generados de una oferta."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from job_helper.domain.application_document import ApplicationDocument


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


@runtime_checkable
class ApplicationDraftStore(Protocol):
    """Guarda un documento de la candidatura de una oferta y dice cuáles existen.

    `save` escribe solo el documento pedido, sustituye el que hubiera y
    devuelve su ruta. `find_drafts` devuelve los documentos ya escritos.
    """

    def save(
        self, *, linkedin_id: str, document: ApplicationDocument, text: str
    ) -> Path: ...

    def find_drafts(self, linkedin_id: str) -> frozenset[ApplicationDocument]: ...
