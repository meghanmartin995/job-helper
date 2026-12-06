"""Pruebas de la página web local, con un `bootstrap` falso: sin red ni Chrome."""

from __future__ import annotations

import http.client
import json
import threading
import time
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from job_helper.bootstrap.list_daily_shortlist import DailyShortlistError
from job_helper.domain.fit_score import FitScore
from job_helper.domain.modality import Modality
from job_helper.domain.shortlist import ScoredOffer, Shortlist
from job_helper.web.server import App, load_dotenv, make_handler, offer_to_json

SECRET = "secreto-ficticio-web"


def _offer() -> ScoredOffer:
    return ScoredOffer(
        linkedin_id="4012345678",
        title="Backend <Developer>",
        company="Empresa Ficticia",
        modality=Modality.REMOTE,
        url="https://www.linkedin.test/jobs/view/4012345678/",
        location="Madrid",
        company_trust_signals=("verified_page",),
        company_size=None,
        fit=FitScore(
            stack_fit=80,
            seniority=100,
            modality_and_location=100,
            salary=50,
            company_trust=70,
            company_size=50,
            total=78,
        ),
    )


class FakeBootstrap:
    DailyShortlistError = DailyShortlistError

    def __init__(self) -> None:
        self.ready = True
        self.result = Shortlist(offers=(_offer(),))
        self.error: BaseException | None = None
        self.calls: list[dict[str, Any]] = []
        self.chrome_calls = 0

        self.memory = False
        self.saved: list[dict[str, Any]] = []

    def setup_status(self, **_: Any) -> dict[str, bool]:
        return {"preferences": True, "chrome": self.ready, "memory": self.memory}

    def load_setup(self, **_: Any) -> dict[str, Any] | None:
        return self.saved[-1] if self.saved else None

    def save_setup(self, *, root: Path, answers: dict[str, Any]) -> None:
        if not answers.get("role"):
            raise DailyShortlistError("Escribe el puesto que buscas.")
        self.saved.append(answers)

    def start_chrome(self) -> None:
        self.chrome_calls += 1
        self.ready = True

    def list_daily_shortlist(self, **kwargs: Any) -> Shortlist:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


@pytest.fixture
def fake() -> FakeBootstrap:
    return FakeBootstrap()


@pytest.fixture
def server(fake: FakeBootstrap, tmp_path: Path) -> Iterator[tuple[int, App]]:
    app = App(root=tmp_path, environ={}, bootstrap=fake)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, 0))
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(app, port)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield port, app
    httpd.shutdown()
    httpd.server_close()


def _request(
    port: int,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
) -> tuple[int, Any]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    sent = {"Host": f"127.0.0.1:{port}"}
    if method == "POST":
        sent["Content-Type"] = "application/json"
    sent.update(headers or {})
    conn.request(method, path, body="{}" if method == "POST" else None, headers=sent)
    response = conn.getresponse()
    raw = response.read()
    conn.close()
    if response.getheader("Content-Type", "").startswith("application/json"):
        return response.status, json.loads(raw)
    return response.status, raw.decode("utf-8")


def _wait_done(port: int) -> dict[str, Any]:
    for _ in range(100):
        _, state = _request(port, "GET", "/api/search")
        if state["status"] != "running":
            return state
        time.sleep(0.02)
    raise AssertionError("la búsqueda no terminó")


def test_sirve_la_pagina(server: tuple[int, App]) -> None:
    status, body = _request(server[0], "GET", "/")
    assert status == 200
    assert "Buscar ofertas" in body


def test_estado_dice_que_falta(server: tuple[int, App], fake: FakeBootstrap) -> None:
    fake.ready = False
    _, status = _request(server[0], "GET", "/api/status")
    assert status["chrome"] is False
    assert status["preferences"] is True


def test_abrir_chrome(server: tuple[int, App], fake: FakeBootstrap) -> None:
    fake.ready = False
    _, result = _request(server[0], "POST", "/api/chrome")
    assert result == {"ok": True}
    assert fake.chrome_calls == 1


def test_busqueda_devuelve_las_ofertas(
    server: tuple[int, App], fake: FakeBootstrap, tmp_path: Path
) -> None:
    _request(server[0], "POST", "/api/search")
    state = _wait_done(server[0])
    assert state["status"] == "done"
    assert state["offers"][0]["title"] == "Backend <Developer>"
    assert state["offers"][0]["modality"] == "Remoto"
    assert fake.calls[0]["data_dir"] == tmp_path / "data"
    assert fake.calls[0]["semantic_memory"] is False


def test_error_conocido_muestra_su_mensaje(
    server: tuple[int, App], fake: FakeBootstrap
) -> None:
    fake.error = DailyShortlistError("No hay sesión de LinkedIn guardada.")
    _request(server[0], "POST", "/api/search")
    state = _wait_done(server[0])
    assert state == {
        "status": "error",
        "message": "No hay sesión de LinkedIn guardada.",
    }


def test_error_tecnico_no_muestra_detalles(
    server: tuple[int, App], fake: FakeBootstrap
) -> None:
    fake.error = RuntimeError(SECRET)
    _request(server[0], "POST", "/api/search")
    state = _wait_done(server[0])
    assert state["status"] == "error"
    assert SECRET not in state["message"]


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://otra-web.test"},
        {"Host": "evil.test"},
        {"Content-Type": "text/plain"},
    ],
)
def test_rechaza_peticiones_de_otra_web(
    server: tuple[int, App], fake: FakeBootstrap, headers: dict[str, str]
) -> None:
    status, _ = _request(server[0], "POST", "/api/search", headers=headers)
    assert status == 403
    assert fake.calls == []


def test_offer_to_json_traduce_senales() -> None:
    data = offer_to_json(_offer())
    assert data["signals"] == ["Página verificada"]
    assert [s["value"] for s in data["scores"]] == [80, 100, 100, 50, 70, 50]


def test_load_dotenv_no_pisa_el_entorno(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        '# comentario\nOPENCODE_API_KEY="clave"\nOPENCODE_BASE_URL=url\nVACIA=\n',
        encoding="utf-8",
    )
    environ = {"OPENCODE_BASE_URL": "ya-estaba"}
    load_dotenv(env_file, environ)
    assert environ == {"OPENCODE_BASE_URL": "ya-estaba", "OPENCODE_API_KEY": "clave"}


def test_modo_demo_recorre_la_configuracion(tmp_path: Path) -> None:
    from job_helper import bootstrap

    app = App(root=tmp_path, environ={}, bootstrap=bootstrap, demo=True)
    assert app.status()["preferences"] is False
    assert app.save_setup({"role": ""})["ok"] is False
    answers = {
        "role": "Frontend",
        "location": "Madrid",
        "modality": "remote",
        "seniority": "junior",
        "salary": "30000",
        "skills": "React",
    }
    assert app.save_setup(answers) == {"ok": True}
    assert app.status()["preferences"] is True
    assert app.status()["chrome"] is False
    assert app.open_chrome() == {"ok": True}
    assert app.status()["chrome"] is True
    assert list(tmp_path.iterdir()) == []


def test_guarda_la_configuracion(server: tuple[int, App], fake: FakeBootstrap) -> None:
    port = server[0]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    body = json.dumps({"role": "Frontend"})
    conn.request(
        "POST",
        "/api/setup",
        body=body,
        headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
    )
    assert json.loads(conn.getresponse().read()) == {"ok": True}
    conn.close()
    _, status = _request(port, "GET", "/api/status")
    assert status["setup"] == {"role": "Frontend"}


def test_configuracion_invalida_muestra_su_mensaje(
    server: tuple[int, App], fake: FakeBootstrap
) -> None:
    _, result = _request(server[0], "POST", "/api/setup")
    assert result == {"ok": False, "message": "Escribe el puesto que buscas."}
