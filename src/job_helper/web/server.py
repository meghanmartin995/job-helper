"""Página web local de job-helper: un botón para buscar y la lista de ofertas.

Capa de presentación, como el notebook: solo llama a `job_helper.bootstrap`.
Escucha en 127.0.0.1 y rechaza peticiones con otro `Host` u `Origin`, para que
otra web abierta en el navegador no pueda lanzar una búsqueda.

Uso: `uv run job-helper` (o `--demo` para ver ofertas de ejemplo sin LinkedIn).
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
import webbrowser
from collections.abc import Callable, Mapping, MutableMapping
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
DEFAULT_PORT = 8780

_GENERIC_MESSAGE = "Algo falló. Revisa la configuración y vuelve a intentarlo."

_SUBSCORES = (
    ("stack_fit", "Stack"),
    ("seniority", "Seniority"),
    ("modality_and_location", "Modalidad y ubicación"),
    ("salary", "Salario"),
    ("company_trust", "Confianza"),
    ("company_size", "Tamaño de empresa"),
)

_MODALITIES = {
    "remote": "Remoto",
    "hybrid": "Híbrido",
    "onsite": "Presencial",
    "unknown": "",
}

_SIGNALS = {
    "verified_page": "Página verificada",
    "employee_count": "Plantilla visible",
    "company_age": "Empresa consolidada",
    "recruitment_agency_or_consultancy": "Consultora",
    "repost": "Republicada",
}


def find_root(start: Path) -> Path:
    """Sube desde `start` hasta la carpeta con `pyproject.toml`."""
    for folder in (start, *start.parents):
        if (folder / "pyproject.toml").is_file():
            return folder
    return start


def load_dotenv(path: Path, environ: MutableMapping[str, str]) -> None:
    """Carga `KEY=valor` de `.env` sin pisar lo que ya está en el entorno."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip("\"'")
        if key and value:
            environ.setdefault(key, value)


def offer_to_json(offer: Any) -> dict[str, Any]:
    """Convierte una oferta puntuada en lo que pinta la página."""
    fit = offer.fit
    return {
        "id": offer.linkedin_id,
        "title": offer.title,
        "company": offer.company,
        "location": offer.location or "",
        "modality": _MODALITIES.get(str(offer.modality), ""),
        "url": offer.url,
        "total": fit.total,
        "scores": [
            {"label": label, "value": getattr(fit, field)}
            for field, label in _SUBSCORES
        ],
        "signals": [_SIGNALS.get(s, s) for s in offer.company_trust_signals],
    }


def demo_offers() -> list[dict[str, Any]]:
    """Ofertas ficticias para enseñar la página sin LinkedIn."""
    samples = [
        ("Frontend Developer (React)", "Nimbus Labs", "Madrid", "Remoto", 91),
        ("Product Engineer", "Carta Viva", "Barcelona", "Híbrido", 84),
        ("Full Stack Developer", "Oleaje Tech", "Valencia", "Remoto", 79),
        ("UI Engineer", "Tinta Studio", "Madrid", "Híbrido", 72),
        ("Software Engineer", "Rumbo Data", "Madrid", "Presencial", 66),
    ]
    offers = []
    for index, (title, company, city, modality, total) in enumerate(samples):
        values = [min(100, total + d) for d in (8, 4, -6, -20, 10, 0)]
        offers.append(
            {
                "id": str(4000000000 + index),
                "title": title,
                "company": company,
                "location": city,
                "modality": modality,
                "url": "https://www.linkedin.com/jobs/",
                "total": total,
                "scores": [
                    {"label": label, "value": max(0, value)}
                    for (_, label), value in zip(_SUBSCORES, values, strict=True)
                ],
                "signals": ["Página verificada", "Plantilla visible"][: 2 - index % 2],
            }
        )
    return offers


class App:
    """Estado de la página: la búsqueda en curso y su resultado."""

    def __init__(
        self,
        *,
        root: Path,
        environ: Mapping[str, str],
        bootstrap: Any,
        demo: bool = False,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.root = root
        self.environ = environ
        self.bootstrap = bootstrap
        self.demo = demo
        self._clock = clock
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {"status": "idle"}
        self._started = 0.0
        self._demo_setup: dict[str, Any] | None = None
        self._demo_chrome = False

    def status(self) -> dict[str, Any]:
        if self.demo:
            checks = {
                "preferences": self._demo_setup is not None,
                "chrome": self._demo_chrome,
                "memory": False,
            }
            setup = self._demo_setup
        else:
            checks = self.bootstrap.setup_status(root=self.root, environ=self.environ)
            setup = self.bootstrap.load_setup(root=self.root)
        return {
            "demo": self.demo,
            "preferences": checks["preferences"],
            "chrome": checks["chrome"],
            "setup": setup,
        }

    def save_setup(self, answers: Any) -> dict[str, Any]:
        if not isinstance(answers, dict):
            return {"ok": False, "message": "Revisa el formulario."}
        try:
            if self.demo:
                self._demo_setup = self.bootstrap.clean_answers(answers)
            else:
                self.bootstrap.save_setup(root=self.root, answers=answers)
        except self.bootstrap.DailyShortlistError as error:
            return {"ok": False, "message": error.message}
        except Exception:
            return {"ok": False, "message": _GENERIC_MESSAGE}
        return {"ok": True}

    def open_chrome(self) -> dict[str, Any]:
        if self.demo:
            self._demo_chrome = True
            return {"ok": True}
        try:
            self.bootstrap.start_chrome()
        except self.bootstrap.DailyShortlistError as error:
            return {"ok": False, "message": error.message}
        except Exception:
            return {"ok": False, "message": _GENERIC_MESSAGE}
        return {"ok": True}

    def run(self) -> dict[str, Any]:
        with self._lock:
            if self._state["status"] == "running":
                return self._snapshot()
            self._state = {"status": "running"}
            self._started = self._clock()
        thread = threading.Thread(target=self._search, daemon=True)
        thread.start()
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot()

    def _snapshot(self) -> dict[str, Any]:
        state = dict(self._state)
        if state["status"] == "running":
            state["elapsed"] = int(self._clock() - self._started)
        return state

    def _memory_enabled(self) -> bool:
        checks = self.bootstrap.setup_status(root=self.root, environ=self.environ)
        return bool(checks.get("memory"))

    def _search(self) -> None:
        try:
            if self.demo:
                time.sleep(2.5)
                offers = demo_offers()
            else:
                shortlist = self.bootstrap.list_daily_shortlist(
                    environ=self.environ,
                    profile_path=self.root / "profile.md",
                    criteria_path=self.root / "criteria.yaml",
                    data_dir=self.root / "data",
                    semantic_memory=self._memory_enabled(),
                )
                offers = [offer_to_json(offer) for offer in shortlist.offers]
            result: dict[str, Any] = {"status": "done", "offers": offers}
        except self.bootstrap.DailyShortlistError as error:
            result = {"status": "error", "message": error.message}
        except Exception:
            result = {"status": "error", "message": _GENERIC_MESSAGE}
        with self._lock:
            self._state = result


def _page() -> bytes:
    return resources.files("job_helper.web").joinpath("index.html").read_bytes()


def make_handler(app: App, port: int) -> type[BaseHTTPRequestHandler]:
    allowed_hosts = {f"{HOST}:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://{host}" for host in allowed_hosts}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _allowed(self) -> bool:
            if self.headers.get("Host") not in allowed_hosts:
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin in allowed_origins

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _body(self) -> Any:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 20_000:
                return None
            try:
                return json.loads(self.rfile.read(length))
            except ValueError:
                return None

        def do_GET(self) -> None:  # noqa: N802
            if not self._allowed():
                self._json({"error": "forbidden"}, HTTPStatus.FORBIDDEN)
            elif self.path == "/":
                self._send(HTTPStatus.OK, _page(), "text/html; charset=utf-8")
            elif self.path == "/api/status":
                self._json(app.status())
            elif self.path == "/api/search":
                self._json(app.snapshot())
            else:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            is_json = self.headers.get("Content-Type", "").startswith(
                "application/json"
            )
            if not self._allowed() or not is_json:
                self._json({"error": "forbidden"}, HTTPStatus.FORBIDDEN)
            elif self.path == "/api/search":
                self._json(app.run())
            elif self.path == "/api/chrome":
                self._json(app.open_chrome())
            elif self.path == "/api/setup":
                self._json(app.save_setup(self._body()))
            else:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Abre la página de job-helper.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--demo", action="store_true", help="ofertas de ejemplo")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    from job_helper import bootstrap

    root = find_root(Path.cwd())
    load_dotenv(root / ".env", os.environ)
    app = App(root=root, environ=os.environ, bootstrap=bootstrap, demo=args.demo)
    server = ThreadingHTTPServer((HOST, args.port), make_handler(app, args.port))
    url = f"http://{HOST}:{args.port}/"
    print(f"job-helper en {url}  (Ctrl+C para salir)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
