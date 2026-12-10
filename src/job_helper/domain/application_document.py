"""Documento de una candidatura: el CV o la carta."""

from __future__ import annotations

from enum import StrEnum


class ApplicationDocument(StrEnum):
    CV = "cv"
    COVER_LETTER = "cover_letter"
