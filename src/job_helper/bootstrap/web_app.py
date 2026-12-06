"""Composición de las ayudas que usa la página web local.

`setup_status` dice qué falta para buscar. `start_chrome` abre Chrome con el
perfil dedicado en la página de inicio de sesión de LinkedIn. Los errores salen
como `DailyShortlistError`, con un mensaje seguro.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from job_helper.bootstrap.list_daily_shortlist import DailyShortlistError
from job_helper.infrastructure.browser.open_chrome import (
    OpenChromeError,
    chrome_running,
    open_chrome,
)

LINKEDIN_LOGIN_URL = "https://www.linkedin.com/login"


def setup_status(*, root: Path, environ: Mapping[str, str]) -> dict[str, bool]:
    """Devuelve qué está listo: las preferencias, Chrome y la memoria opcional."""
    return {
        "preferences": (root / "profile.md").is_file()
        and (root / "criteria.yaml").is_file(),
        "chrome": chrome_running(),
        "memory": bool(environ.get("OPENCODE_BASE_URL"))
        and bool(environ.get("OPENCODE_API_KEY")),
    }


def start_chrome() -> None:
    """Abre Chrome en el inicio de sesión de LinkedIn y espera a su puerto."""
    if chrome_running():
        return
    try:
        open_chrome(start_url=LINKEDIN_LOGIN_URL)
    except OpenChromeError as error:
        raise DailyShortlistError(str(error)) from error
    except Exception as error:
        raise DailyShortlistError("No se pudo abrir Chrome.") from error
