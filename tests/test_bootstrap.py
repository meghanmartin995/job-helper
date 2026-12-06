"""Pruebas de la raíz de composición `job_helper.bootstrap` (issue #20, TASK-22).

Escenario 5: con una página doble y rutas ficticias, `build_daily_shortlist_service`
devuelve un caso de uso invocable sin abrir red ni navegador. El estado va a
`data_dir / "offer-state.sqlite"`, y la raíz no lee `.env` ni el entorno.

Todo es ficticio: la página no se usa, Mem0 se sustituye por un doble, la red
se corta con un socket que falla y los directorios son `tmp_path`. El doble de
`build_mem0_memory` registra sus argumentos para comprobar que recibe `data_dir`.
"""

from __future__ import annotations

import ast
import socket
from pathlib import Path
from typing import Any

import pytest

import job_helper.bootstrap as bootstrap_package
from job_helper.application.build_daily_shortlist import BuildDailyShortlistCommand
from job_helper.bootstrap import build_daily_shortlist_service
from job_helper.bootstrap import daily_shortlist as bootstrap_module
from job_helper.bootstrap import purge_old_offers as purge_module
from job_helper.infrastructure.ai.semantic_memory import (
    MEM0_HISTORY_FILE,
    AiSettings,
    Mem0SemanticMemory,
)
from job_helper.infrastructure.storage.profile import ProfileLoadError

FAKE_KEY = "clave-ficticia-no-real-0002"
FAKE_BASE_URL = "https://api.opencode.test/v1"
FAKE_ENV_VALUE = "valor-ficticio-de-entorno-0003"
REPO_ROOT = Path(__file__).resolve().parents[1]


class FakePage:
    """Página doble: cualquier uso (navegar, leer, evaluar) falla la prueba."""

    def __init__(self) -> None:
        self.used: list[str] = []

    def __getattr__(self, name: str) -> Any:
        self.used.append(name)
        raise AssertionError(f"La raíz no debe usar la página: {name}")


class FakeMem0:
    """Doble de `mem0.Memory`. No hace nada; solo existe para no crear el real."""

    def add(self, *_: Any, **__: Any) -> None:
        raise AssertionError("La raíz no debe escribir en la memoria")

    def delete_all(self, **_: Any) -> None:
        raise AssertionError("La raíz no debe escribir en la memoria")


class _NoNetworkSocket:
    def __init__(self, *_: Any, **__: Any) -> None:
        raise AssertionError("La raíz no debe abrir sockets")


@pytest.fixture
def mem0_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
    """Sustituye `build_mem0_memory` por un doble que registra sus argumentos."""
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def fake_build(*args: Any, **kwargs: Any) -> FakeMem0:
        calls.append((args, kwargs))
        return FakeMem0()

    monkeypatch.setattr(bootstrap_module, "build_mem0_memory", fake_build)
    return calls


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "socket", _NoNetworkSocket)
    monkeypatch.setattr(socket, "create_connection", _NoNetworkSocket)


def _ai() -> AiSettings:
    return AiSettings(base_url=FAKE_BASE_URL, api_key=FAKE_KEY)


def _build(tmp_path: Path, page: Any, ai: AiSettings | None = None) -> Any:
    return build_daily_shortlist_service(
        page=page,
        profile_path=tmp_path / "profile.md",
        criteria_path=tmp_path / "criteria.yaml",
        data_dir=tmp_path / "data",
        ai=ai or _ai(),
    )


def test_builds_use_case_without_network(
    tmp_path: Path,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    page = FakePage()

    service = _build(tmp_path, page)

    assert callable(service)
    assert page.used == []
    assert len(mem0_calls) == 1


def test_state_file_is_under_data_dir(
    tmp_path: Path,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    data_dir = tmp_path / "data"

    _build(tmp_path, FakePage())

    assert (data_dir / "offer-state.sqlite").is_file()
    assert not (data_dir / "runs.jsonl").exists()
    assert not (data_dir / "run-block").exists()


def test_does_not_read_env_file_or_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """Un `.env` y una variable de entorno con valores ficticios no cambian nada."""
    (tmp_path / ".env").write_text(
        f"OPENCODE_API_KEY={FAKE_ENV_VALUE}\nOPENCODE_BASE_URL=https://otra.test\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENCODE_API_KEY", FAKE_ENV_VALUE)
    monkeypatch.setenv("OPENCODE_BASE_URL", "https://otra.test")

    ai = _ai()
    _build(tmp_path, FakePage(), ai=ai)

    args, _ = mem0_calls[0]
    assert args[0] is ai
    assert args[0].api_key == FAKE_KEY
    assert args[0].base_url == FAKE_BASE_URL


def test_module_has_no_environment_or_dotenv_access() -> None:
    """La raíz no importa ni lee el entorno ni `.env` (RF-13).

    Se mira el código, no los docstrings: nombres, atributos, imports y literales.
    """
    tree = ast.parse(Path(bootstrap_module.__file__).read_text(encoding="utf-8"))
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    words: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            words += [alias.name for alias in node.names]
            words += [node.module or ""]
        elif isinstance(node, ast.Name):
            words.append(node.id)
        elif isinstance(node, ast.Attribute):
            words.append(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in docstrings:
                words.append(node.value)

    joined = " ".join(words)
    for token in ("environ", "getenv", "dotenv", ".env"):
        assert token not in joined


def test_passes_received_ai_settings_to_mem0(
    tmp_path: Path,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    ai = _ai()

    _build(tmp_path, FakePage(), ai=ai)

    args, _ = mem0_calls[0]
    assert args[0] is ai
    assert args[0].base_url == FAKE_BASE_URL


def test_service_is_invocable_and_stops_before_the_page(
    tmp_path: Path,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """Invocar con un perfil ausente falla antes de tocar la página o el freno."""
    data_dir = tmp_path / "data"
    (tmp_path / "criteria.yaml").write_text(
        (REPO_ROOT / "criteria.example.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    page = FakePage()
    service = _build(tmp_path, page)

    with pytest.raises(ProfileLoadError) as info:
        service(BuildDailyShortlistCommand())

    assert str(tmp_path / "profile.md") in str(info.value)
    assert page.used == []
    assert not (data_dir / "runs.jsonl").exists()
    assert not (data_dir / "run-block").exists()


def test_passes_absolute_data_dir_to_mem0(
    tmp_path: Path,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """El bootstrap pasa `data_dir` absoluto a Mem0; de él salen `mem0/` e historial."""
    _build(tmp_path, FakePage())

    assert len(mem0_calls) == 1
    args, kwargs = mem0_calls[0]
    assert kwargs == {"data_dir": tmp_path / "data"}
    assert kwargs["data_dir"].is_absolute()
    assert len(args) == 1


def test_memory_is_the_mem0_adapter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """El caso de uso recibe la memoria envuelta en `Mem0SemanticMemory`."""
    captured: dict[str, Any] = {}
    original = bootstrap_module.build_daily_shortlist

    def spy(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(bootstrap_module, "build_daily_shortlist", spy)

    _build(tmp_path, FakePage())

    assert isinstance(captured["memory"], Mem0SemanticMemory)


# --- Ronda 2: borrado manual (`build_purge_old_offers_service`, RF-06, RF-03) ---


@pytest.fixture
def purge_mem0_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
    """Sustituye `build_mem0_memory` del borrado por un doble que registra."""
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def fake_build(*args: Any, **kwargs: Any) -> FakeMem0:
        calls.append((args, kwargs))
        return FakeMem0()

    monkeypatch.setattr(purge_module, "build_mem0_memory", fake_build)
    return calls


def test_bootstrap_exporta_build_purge_old_offers_service() -> None:
    """Escenario 10: la función pública está en la lista de exportaciones."""
    assert "build_purge_old_offers_service" in bootstrap_package.__all__
    assert callable(bootstrap_package.build_purge_old_offers_service)


def test_construir_el_borrado_no_lee_el_entorno(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    purge_mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """Escenario 10: construir el borrado no lee `.env` ni variables de entorno."""
    (tmp_path / ".env").write_text(
        f"OPENCODE_API_KEY={FAKE_ENV_VALUE}\nOPENCODE_BASE_URL=https://otra.test\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENCODE_API_KEY", FAKE_ENV_VALUE)
    monkeypatch.setenv("OPENCODE_BASE_URL", "https://otra.test")
    ai = _ai()

    bootstrap_package.build_purge_old_offers_service(data_dir=tmp_path / "data", ai=ai)

    assert len(purge_mem0_calls) == 1
    args, _ = purge_mem0_calls[0]
    assert args[0] is ai
    assert args[0].api_key == FAKE_KEY
    assert args[0].base_url == FAKE_BASE_URL


def test_borrado_resuelve_data_dir_a_ruta_absoluta(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    purge_mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """RF-03: un `data_dir` relativo llega a Mem0 como ruta absoluta."""
    monkeypatch.chdir(tmp_path)

    bootstrap_package.build_purge_old_offers_service(data_dir=Path("data"), ai=_ai())

    _, kwargs = purge_mem0_calls[0]
    assert kwargs == {"data_dir": (tmp_path / "data").resolve()}
    assert kwargs["data_dir"].is_absolute()


def test_borrado_pasa_el_historial_bajo_data_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    purge_mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """El historial de Mem0 que purga el adaptador es `data_dir / mem0_history.db`."""
    captured: dict[str, Any] = {}

    class SpyMemory:
        def __init__(self, memory: Any, **kwargs: Any) -> None:
            captured.update(kwargs)
            self.memory = memory

    monkeypatch.setattr(purge_module, "Mem0SemanticMemory", SpyMemory)
    data_dir = tmp_path / "data"

    bootstrap_package.build_purge_old_offers_service(data_dir=data_dir, ai=_ai())

    assert captured["history_db_path"] == data_dir / MEM0_HISTORY_FILE


def test_sin_ajustes_de_ia_no_crea_mem0(
    tmp_path: Path,
    mem0_calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    no_network: None,
) -> None:
    """Con `ai=None` no se usa la API de OpenCode ni Qdrant (página web)."""
    service = build_daily_shortlist_service(
        page=FakePage(),
        profile_path=tmp_path / "profile.md",
        criteria_path=tmp_path / "criteria.yaml",
        data_dir=tmp_path / "data",
        ai=None,
    )
    assert callable(service)
    assert mem0_calls == []


def test_no_semantic_memory_no_guarda_nada() -> None:
    from datetime import datetime, timezone

    from job_helper.application.semantic_memory import SemanticMemory
    from job_helper.infrastructure.storage.no_memory import NoSemanticMemory

    memory = NoSemanticMemory()
    assert isinstance(memory, SemanticMemory)
    assert memory.forget_offers_saved_before(datetime.now(timezone.utc)) == 0
