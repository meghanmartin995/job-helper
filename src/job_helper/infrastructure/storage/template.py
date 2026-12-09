"""Lectura de un modelo (CV o carta) desde un fichero Markdown local."""

from __future__ import annotations

from pathlib import Path


class TemplateLoadError(Exception):
    """Error técnico al leer un modelo. Nombra la ruta; la causa va en `__cause__`."""

    def __init__(self, *, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"No se pudo leer el modelo desde {path}: {reason}")


class FileTemplateSource:
    """Satisface el puerto `TemplateSource` leyendo el texto en UTF-8."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def load(self) -> str:
        try:
            text = self._path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as cause:
            raise TemplateLoadError(
                path=self._path, reason="fichero ausente o ilegible"
            ) from cause

        if not text.strip():
            raise TemplateLoadError(path=self._path, reason="fichero vacío")
        return text
