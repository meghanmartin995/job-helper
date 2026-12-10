"""Puerto de lectura de un modelo local: el CV o la carta de la persona."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class TemplateSource(Protocol):
    """Devuelve el texto del modelo. Un fallo de lectura lanza error técnico."""

    def load(self) -> str: ...
