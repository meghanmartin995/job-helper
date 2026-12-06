"""Abre Chrome con el perfil del repo y escribe su puerto de depuración.

Lanza Chrome con la línea de comandos auditada: `--remote-debugging-port` es la
única bandera añadida, con el perfil absoluto `.job-helper/chrome-profile` y
`about:blank`. Las rutas por defecto cuelgan de la raíz del proyecto, no del
directorio de trabajo. Espera a que el puerto responda como DevTools y solo
entonces escribe el número en `data/chrome-port`; `ChromeSession.connect()` lo
lee de ahí. El script no espera al cierre de Chrome ni lo termina: la ventana la cierra
la persona. Si el arranque falla, borra el puerto anterior y no escribe uno nuevo.
No importa Playwright.

Uso: `python -m job_helper.infrastructure.browser.open_chrome [--port N]`.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from job_helper.domain.session_policy import LOCAL_BIND_HOST
from job_helper.infrastructure.browser.sleep import sleep
from job_helper.shared.project_paths import PROJECT_ROOT

DEFAULT_PORT = 9222
DEFAULT_PROFILE_DIR = PROJECT_ROOT / ".job-helper" / "chrome-profile"
DEFAULT_PORT_FILE = PROJECT_ROOT / "data" / "chrome-port"

_MIN_PORT = 1024
_MAX_PORT = 65535
_READY_ATTEMPTS = 50
_READY_INTERVAL_SECONDS = 0.2
_READY_TIMEOUT_SECONDS = 0.5

_CHROME_CANDIDATES: dict[str, tuple[str, ...]] = {
    "darwin": ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",),
    "linux": ("google-chrome", "google-chrome-stable", "chromium-browser", "chromium"),
    "win32": (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ),
}


class OpenChromeError(Exception):
    """Error técnico del arranque de Chrome; su mensaje no lleva detalles internos."""


def valid_port(port: int) -> bool:
    """Dice si el puerto está en el rango que acepta el script."""
    return _MIN_PORT <= port <= _MAX_PORT


def chrome_executable() -> str:
    """Devuelve el ejecutable de Chrome de la plataforma actual."""
    candidates = _CHROME_CANDIDATES.get(sys.platform, ())
    for candidate in candidates:
        if Path(candidate).is_absolute():
            if Path(candidate).is_file():
                return candidate
        elif shutil.which(candidate) is not None:
            return candidate
    return candidates[0] if candidates else "google-chrome"


def chrome_arguments(
    *, profile_dir: Path, port: int, start_url: str = "about:blank"
) -> list[str]:
    """Devuelve la línea de comandos auditada, con su perfil y su puerto."""
    return [
        chrome_executable(),
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        start_url,
    ]


def _spawn(arguments: list[str]) -> Any:
    """Lanza Chrome en su propia sesión, sin heredar la salida del script."""
    return subprocess.Popen(
        arguments,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def chrome_running(
    port_file: str | Path = DEFAULT_PORT_FILE,
    port_ready: Callable[[int], bool] | None = None,
) -> bool:
    """Dice si el Chrome del perfil responde, y deja su puerto en `port_file`.

    Mira primero el puerto de `port_file` y después el puerto por defecto:
    `ChromeSession.close()` borra el fichero aunque Chrome siga abierto.
    """
    ready = port_ready if port_ready is not None else _devtools_ready
    port_path = Path(port_file)
    try:
        port = int(port_path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        port = DEFAULT_PORT
    if not valid_port(port) or not ready(port):
        return False
    port_path.parent.mkdir(parents=True, exist_ok=True)
    port_path.write_text(f"{port}\n", encoding="utf-8")
    return True


def _devtools_ready(port: int) -> bool:
    """Dice si el puerto responde como el endpoint de DevTools de Chrome."""
    url = f"http://{LOCAL_BIND_HOST}:{port}/json/version"
    try:
        with urllib.request.urlopen(url, timeout=_READY_TIMEOUT_SECONDS) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(body, dict) and "webSocketDebuggerUrl" in body


def open_chrome(
    *,
    profile_dir: str | Path = DEFAULT_PROFILE_DIR,
    port: int = DEFAULT_PORT,
    port_file: str | Path = DEFAULT_PORT_FILE,
    launcher: Callable[[list[str]], Any] = _spawn,
    port_ready: Callable[[int], bool] = _devtools_ready,
    sleeper: Callable[[float], None] = sleep,
    start_url: str = "about:blank",
) -> int:
    """Lanza Chrome, espera a su puerto y escribe `port_file`. Devuelve el puerto.

    Borra antes el puerto anterior, para que nunca quede uno obsoleto. Si Chrome
    termina antes de responder, o no responde dentro del plazo, termina el
    proceso que lanzó y lanza `OpenChromeError` sin escribir el puerto.
    """
    if not valid_port(port):
        raise OpenChromeError(f"El puerto debe estar entre {_MIN_PORT} y {_MAX_PORT}.")
    port_path = Path(port_file)
    port_path.unlink(missing_ok=True)
    arguments = chrome_arguments(
        profile_dir=Path(profile_dir).resolve(), port=port, start_url=start_url
    )
    try:
        process = launcher(arguments)
    except OSError as cause:
        raise OpenChromeError("No se pudo arrancar Chrome.") from cause

    for attempt in range(_READY_ATTEMPTS):
        if process.poll() is not None:
            raise OpenChromeError(
                "Chrome terminó antes de estar listo. Revisa que el puerto "
                f"{port} esté libre y que Chrome no esté ya abierto con este perfil."
            )
        if port_ready(port):
            port_path.parent.mkdir(parents=True, exist_ok=True)
            port_path.write_text(f"{port}\n", encoding="utf-8")
            return port
        if attempt + 1 < _READY_ATTEMPTS:
            sleeper(_READY_INTERVAL_SECONDS)

    process.terminate()
    process.wait()
    raise OpenChromeError(f"Chrome no respondió en el puerto {port} dentro del plazo.")


def main(argv: Sequence[str] | None = None) -> int:
    """Abre Chrome, escribe el puerto y devuelve el código de salida."""
    parser = argparse.ArgumentParser(
        description="Abre Chrome con el perfil del repo y escribe su puerto.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"puerto de depuración en 127.0.0.1 (por defecto {DEFAULT_PORT})",
    )
    args = parser.parse_args(argv)
    try:
        port = open_chrome(port=args.port)
    except OpenChromeError as error:
        print(str(error), file=sys.stderr)
        return 1
    print(f"Chrome abierto en {LOCAL_BIND_HOST}:{port}.")
    print(f"Puerto escrito en {DEFAULT_PORT_FILE}.")
    print("No cierres la ventana de Chrome mientras usas el listado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
