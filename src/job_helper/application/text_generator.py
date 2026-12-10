"""Puerto del generador de texto y su error técnico."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from job_helper.domain.tailoring_prompt import TailoringPrompt


class TextGenerationError(Exception):
    """Error técnico al generar un texto.

    `message` es un texto seguro para mostrar: no incluye la clave de la API,
    el prompt ni el texto de los modelos. La causa, si la hay, va en
    `__cause__`.
    """

    def __init__(self, *, message: str, cause: BaseException | None = None) -> None:
        self.message = message
        super().__init__(message)
        if cause is not None:
            self.__cause__ = cause


@runtime_checkable
class TextGenerator(Protocol):
    """Genera un texto a partir de unas instrucciones y un contenido."""

    def generate(self, prompt: TailoringPrompt) -> str: ...
