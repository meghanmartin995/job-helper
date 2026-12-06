"""Pruebas de open_chrome con lanzador, sonda HTTP y espera dobles.

Ningún test lanza Chrome ni abre una conexión de red: el proceso y el endpoint
`/json/version` son dobles, y `data/chrome-port` vive en `tmp_path`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from job_helper.infrastructure.browser import open_chrome as module
from job_helper.infrastructure.browser.open_chrome import (
    DEFAULT_PORT,
    OpenChromeError,
    open_chrome,
)
from job_helper.shared.project_paths import PROJECT_ROOT


class ProcessDouble:
    def __init__(self, returncode: int | None = None) -> None:
        self.returncode = returncode
        self.poll_calls = 0
        self.terminate_calls = 0
        self.wait_calls = 0

    def poll(self) -> int | None:
        self.poll_calls += 1
        return self.returncode

    def terminate(self) -> None:
        self.terminate_calls += 1
        self.returncode = 0

    def wait(self, timeout: float | None = None) -> int | None:
        del timeout
        self.wait_calls += 1
        return self.returncode


class LauncherDouble:
    def __init__(
        self, process: ProcessDouble | None = None, error: BaseException | None = None
    ) -> None:
        self.process = process if process is not None else ProcessDouble()
        self.error = error
        self.calls: list[list[str]] = []

    def __call__(self, arguments: list[str]) -> ProcessDouble:
        self.calls.append(arguments)
        if self.error is not None:
            raise self.error
        return self.process


class ReadinessDouble:
    """Responde no listo `not_ready` veces y después listo; registra el puerto."""

    def __init__(self, not_ready: int = 0, port_file: Path | None = None) -> None:
        self.not_ready = not_ready
        self.port_file = port_file
        self.ports: list[int] = []
        self.file_existed_during_probe: list[bool] = []

    def __call__(self, port: int) -> bool:
        self.ports.append(port)
        if self.port_file is not None:
            self.file_existed_during_probe.append(self.port_file.exists())
        if self.not_ready > 0:
            self.not_ready -= 1
            return False
        return True


class SleeperDouble:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


@pytest.fixture(autouse=True)
def fake_chrome_executable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "chrome_executable", lambda: "chrome")


def _run(
    tmp_path: Path,
    *,
    launcher: LauncherDouble,
    readiness: ReadinessDouble | None = None,
    sleeper: SleeperDouble | None = None,
    port: int = DEFAULT_PORT,
) -> int:
    return open_chrome(
        profile_dir=tmp_path / "chrome-profile",
        port=port,
        port_file=tmp_path / "data" / "chrome-port",
        launcher=launcher,
        port_ready=readiness if readiness is not None else ReadinessDouble(),
        sleeper=sleeper if sleeper is not None else SleeperDouble(),
    )


def test_open_chrome_lanza_con_perfil_y_puerto_y_escribe_el_puerto(
    tmp_path: Path,
) -> None:
    """Escenario 8: la línea auditada con el perfil absoluto y el puerto por defecto."""
    launcher = LauncherDouble()
    port_file = tmp_path / "data" / "chrome-port"

    port = _run(tmp_path, launcher=launcher)

    profile = (tmp_path / "chrome-profile").resolve()
    assert port == DEFAULT_PORT == 9222
    assert launcher.calls == [
        [
            "chrome",
            "--remote-debugging-port=9222",
            f"--user-data-dir={profile}",
            "about:blank",
        ]
    ]
    assert port_file.read_text(encoding="utf-8") == "9222\n"


def test_open_chrome_no_añade_banderas_ni_proxy_ni_calentamiento(
    tmp_path: Path,
) -> None:
    launcher = LauncherDouble()

    _run(tmp_path, launcher=launcher)

    arguments = launcher.calls[0]
    assert len(arguments) == 4
    assert not any(argument.startswith("--proxy") for argument in arguments)
    assert not any("headless" in argument for argument in arguments)
    assert not any("no-sandbox" in argument for argument in arguments)
    assert not any("automation" in argument.lower() for argument in arguments)
    assert not any("http" in argument for argument in arguments)
    assert arguments[-1] == "about:blank"


def test_perfil_relativo_explicito_se_pasa_como_ruta_absoluta(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    launcher = LauncherDouble()

    open_chrome(
        profile_dir=Path(".job-helper") / "chrome-profile",
        port_file=tmp_path / "data" / "chrome-port",
        launcher=launcher,
        port_ready=ReadinessDouble(),
        sleeper=SleeperDouble(),
    )

    expected = (tmp_path / ".job-helper" / "chrome-profile").resolve()
    assert f"--user-data-dir={expected}" in launcher.calls[0]
    assert expected.is_absolute()


def test_defaults_son_absolutos_y_no_dependen_del_cwd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert (PROJECT_ROOT / "pyproject.toml").is_file()
    assert module.DEFAULT_PROFILE_DIR == PROJECT_ROOT / ".job-helper" / "chrome-profile"
    assert module.DEFAULT_PORT_FILE == PROJECT_ROOT / "data" / "chrome-port"
    assert module.DEFAULT_PROFILE_DIR.is_absolute()
    assert module.DEFAULT_PORT_FILE.is_absolute()

    monkeypatch.chdir(tmp_path)
    launcher = LauncherDouble()

    # Se pasa `port_file` explícito para no tocar el `data/chrome-port` real.
    open_chrome(
        port_file=tmp_path / "data" / "chrome-port",
        launcher=launcher,
        port_ready=ReadinessDouble(),
        sleeper=SleeperDouble(),
    )

    assert (
        f"--user-data-dir={PROJECT_ROOT / '.job-helper' / 'chrome-profile'}"
        in (launcher.calls[0])
    )
    assert not (tmp_path / ".job-helper").exists()


def test_port_opcional_cambia_bandera_sondeo_y_fichero(tmp_path: Path) -> None:
    launcher = LauncherDouble()
    readiness = ReadinessDouble()

    port = _run(tmp_path, launcher=launcher, readiness=readiness, port=9333)

    assert port == 9333
    assert "--remote-debugging-port=9333" in launcher.calls[0]
    assert readiness.ports == [9333]
    assert (tmp_path / "data" / "chrome-port").read_text(encoding="utf-8") == "9333\n"


def test_espera_a_devtools_antes_de_escribir_el_puerto(tmp_path: Path) -> None:
    port_file = tmp_path / "data" / "chrome-port"
    readiness = ReadinessDouble(not_ready=2, port_file=port_file)
    sleeper = SleeperDouble()

    _run(tmp_path, launcher=LauncherDouble(), readiness=readiness, sleeper=sleeper)

    assert len(readiness.ports) == 3
    assert readiness.file_existed_during_probe == [False, False, False]
    assert len(sleeper.calls) == 2
    assert port_file.read_text(encoding="utf-8") == "9222\n"


def test_borra_el_puerto_anterior_antes_de_lanzar(tmp_path: Path) -> None:
    port_file = tmp_path / "data" / "chrome-port"
    port_file.parent.mkdir(parents=True)
    port_file.write_text("1111\n", encoding="utf-8")
    seen: list[bool] = []

    def launcher(arguments: list[str]) -> ProcessDouble:
        seen.append(port_file.exists())
        raise OSError("no arranca")

    with pytest.raises(OpenChromeError):
        open_chrome(
            profile_dir=tmp_path / "chrome-profile",
            port_file=port_file,
            launcher=launcher,
            port_ready=ReadinessDouble(),
            sleeper=SleeperDouble(),
        )

    assert seen == [False]
    assert not port_file.exists()


def test_chrome_que_termina_antes_de_responder_no_deja_puerto(tmp_path: Path) -> None:
    port_file = tmp_path / "data" / "chrome-port"
    port_file.parent.mkdir(parents=True)
    port_file.write_text("1111\n", encoding="utf-8")
    process = ProcessDouble(returncode=1)
    launcher = LauncherDouble(process)

    with pytest.raises(OpenChromeError, match="terminó antes de estar listo"):
        _run(tmp_path, launcher=launcher)

    assert not port_file.exists()
    assert process.terminate_calls == 0


def test_chrome_que_no_responde_en_el_plazo_se_termina_y_no_deja_puerto(
    tmp_path: Path,
) -> None:
    process = ProcessDouble()
    launcher = LauncherDouble(process)
    readiness = ReadinessDouble(not_ready=10**6)
    sleeper = SleeperDouble()

    with pytest.raises(OpenChromeError, match="no respondió"):
        _run(tmp_path, launcher=launcher, readiness=readiness, sleeper=sleeper)

    assert process.terminate_calls == 1
    assert process.wait_calls == 1
    assert not (tmp_path / "data" / "chrome-port").exists()
    assert len(readiness.ports) == len(sleeper.calls) + 1
    assert len(readiness.ports) > 1


def test_error_al_lanzar_no_expone_la_causa(tmp_path: Path) -> None:
    cause = OSError("detalle-interno-ruta-del-ejecutable")
    launcher = LauncherDouble(error=cause)

    with pytest.raises(OpenChromeError) as exc_info:
        _run(tmp_path, launcher=launcher)

    assert exc_info.value.__cause__ is cause
    assert "detalle-interno" not in str(exc_info.value)
    assert not (tmp_path / "data" / "chrome-port").exists()


def test_puerto_fuera_de_rango_no_lanza_nada(tmp_path: Path) -> None:
    launcher = LauncherDouble()

    with pytest.raises(OpenChromeError):
        _run(tmp_path, launcher=launcher, port=80)

    assert launcher.calls == []


def test_sonda_devtools_pide_json_version_y_exige_websocket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    urls: list[str] = []

    class ResponseDouble:
        def __init__(self, body: bytes) -> None:
            self._body = body

        def __enter__(self) -> ResponseDouble:
            return self

        def __exit__(self, *args: object) -> None:
            del args

        def read(self) -> bytes:
            return self._body

    def responder(body: bytes) -> Any:
        def fake_urlopen(url: str, timeout: float) -> ResponseDouble:
            urls.append(url)
            assert timeout > 0
            return ResponseDouble(body)

        return fake_urlopen

    valid = json.dumps({"webSocketDebuggerUrl": "ws://127.0.0.1:9222/x"}).encode()
    monkeypatch.setattr(module.urllib.request, "urlopen", responder(valid))
    assert module._devtools_ready(9222) is True
    assert urls == ["http://127.0.0.1:9222/json/version"]

    sin_ws = json.dumps({"Browser": "Chrome"}).encode()
    monkeypatch.setattr(module.urllib.request, "urlopen", responder(sin_ws))
    assert module._devtools_ready(9222) is False

    monkeypatch.setattr(module.urllib.request, "urlopen", responder(b"no-json"))
    assert module._devtools_ready(9222) is False


def test_sonda_devtools_con_error_de_red_no_esta_lista(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(url: str, timeout: float) -> None:
        del url, timeout
        raise ConnectionRefusedError("refused")

    monkeypatch.setattr(module.urllib.request, "urlopen", refused)

    assert module._devtools_ready(9222) is False


def test_main_pasa_el_puerto_y_devuelve_cero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    recorded: dict[str, Any] = {}

    def fake_open_chrome(**kwargs: Any) -> int:
        recorded.update(kwargs)
        return kwargs["port"]

    monkeypatch.setattr(module, "open_chrome", fake_open_chrome)

    assert module.main(["--port", "9333"]) == 0
    assert recorded == {"port": 9333}
    assert "9333" in capsys.readouterr().out


def test_main_sin_argumentos_usa_el_puerto_por_defecto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, Any] = {}

    def fake_open_chrome(**kwargs: Any) -> int:
        recorded.update(kwargs)
        return kwargs["port"]

    monkeypatch.setattr(module, "open_chrome", fake_open_chrome)

    assert module.main([]) == 0
    assert recorded == {"port": DEFAULT_PORT}


def test_main_devuelve_uno_si_el_arranque_falla(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def failing(**kwargs: Any) -> int:
        del kwargs
        raise OpenChromeError("Chrome no respondió en el puerto 9222 dentro del plazo.")

    monkeypatch.setattr(module, "open_chrome", failing)

    assert module.main([]) == 1
    assert "no respondió" in capsys.readouterr().err


def test_chrome_running_reescribe_el_puerto_si_falta(tmp_path) -> None:
    from job_helper.infrastructure.browser.open_chrome import (
        DEFAULT_PORT,
        chrome_running,
    )

    port_file = tmp_path / "data" / "chrome-port"
    asked: list[int] = []

    def ready(port: int) -> bool:
        asked.append(port)
        return True

    assert chrome_running(port_file, port_ready=ready) is True
    assert asked == [DEFAULT_PORT]
    assert port_file.read_text(encoding="utf-8") == f"{DEFAULT_PORT}\n"


def test_chrome_running_falso_si_no_responde(tmp_path) -> None:
    from job_helper.infrastructure.browser.open_chrome import chrome_running

    port_file = tmp_path / "chrome-port"
    port_file.write_text("9333\n", encoding="utf-8")
    assert chrome_running(port_file, port_ready=lambda port: False) is False


def test_chrome_arguments_admite_url_de_inicio(tmp_path) -> None:
    from job_helper.infrastructure.browser.open_chrome import chrome_arguments

    arguments = chrome_arguments(
        profile_dir=tmp_path, port=9222, start_url="https://www.linkedin.com/login"
    )
    assert arguments[-1] == "https://www.linkedin.com/login"
