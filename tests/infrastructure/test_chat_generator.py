"""Pruebas de OpenCodeChatGenerator con un transporte falso (escenarios 10 y 11).

Ninguna prueba abre red: `send` es un doble y `urlopen` se sustituye cuando se
prueba el transporte por defecto. La clave es ficticia.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message

import pytest

from job_helper.application.text_generator import TextGenerationError, TextGenerator
from job_helper.domain.tailoring_prompt import TailoringPrompt
from job_helper.infrastructure.ai import chat_generator as module
from job_helper.infrastructure.ai.chat_generator import OpenCodeChatGenerator
from job_helper.infrastructure.ai.semantic_memory import AiSettings

_KEY = "sk-ficticia-0000"
_SETTINGS = AiSettings(
    base_url="https://opencode.example.test/v1/",
    api_key=_KEY,
    chat_model="opencode-go/modelo-ficticio",
)
_PROMPT = TailoringPrompt(
    instructions="Instrucciones privadas de adaptación.",
    content="Contenido privado: CV de Ada Martín.",
)


def _response(text: object) -> bytes:
    return json.dumps(
        {"choices": [{"message": {"role": "assistant", "content": text}}]}
    ).encode("utf-8")


class RecordingSend:
    def __init__(self, reply: bytes) -> None:
        self.reply = reply
        self.calls: list[tuple[urllib.request.Request, float]] = []

    def __call__(self, request: urllib.request.Request, timeout: float) -> bytes:
        self.calls.append((request, timeout))
        return self.reply


def test_cumple_el_puerto() -> None:
    assert isinstance(
        OpenCodeChatGenerator(_SETTINGS, send=RecordingSend(b"")), TextGenerator
    )


def test_peticion_al_chat_de_opencode() -> None:
    send = RecordingSend(_response("# CV adaptado"))
    generator = OpenCodeChatGenerator(_SETTINGS, send=send, timeout=7.5)

    text = generator.generate(_PROMPT)

    assert text == "# CV adaptado"
    [(request, timeout)] = send.calls
    assert timeout == 7.5
    assert request.full_url == "https://opencode.example.test/v1/chat/completions"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == f"Bearer {_KEY}"
    assert request.get_header("Content-type") == "application/json"
    assert isinstance(request.data, bytes)
    body = json.loads(request.data.decode("utf-8"))
    assert body["model"] == "opencode-go/modelo-ficticio"
    assert body["messages"] == [
        {"role": "system", "content": _PROMPT.instructions},
        {"role": "user", "content": _PROMPT.content},
    ]


def test_transporte_por_defecto_usa_urlopen_con_el_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[str, float]] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        seen.append((request.full_url, timeout))
        return io.BytesIO(_response("hola"))

    monkeypatch.setattr(module.urllib.request, "urlopen", fake_urlopen)

    assert OpenCodeChatGenerator(_SETTINGS, timeout=3.0).generate(_PROMPT) == "hola"
    assert seen == [("https://opencode.example.test/v1/chat/completions", 3.0)]


def test_repr_no_muestra_la_clave() -> None:
    assert _KEY not in repr(OpenCodeChatGenerator(_SETTINGS, send=RecordingSend(b"")))


def _http_error(status: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://opencode.example.test/v1/chat/completions",
        code=status,
        msg="Unauthorized",
        hdrs=Message(),
        fp=io.BytesIO(f'{{"error": "clave {_KEY} no válida"}}'.encode()),
    )


def _raising(error: BaseException):
    def send(request: urllib.request.Request, timeout: float) -> bytes:
        raise error

    return send


def _replying(reply: bytes):
    def send(request: urllib.request.Request, timeout: float) -> bytes:
        return reply

    return send


@pytest.mark.parametrize(
    ("send", "cause_type"),
    [
        pytest.param(_raising(_http_error(401)), urllib.error.HTTPError, id="http-401"),
        pytest.param(_raising(_http_error(500)), urllib.error.HTTPError, id="http-500"),
        pytest.param(
            _raising(urllib.error.URLError("sin red")), urllib.error.URLError, id="red"
        ),
        pytest.param(_raising(TimeoutError()), TimeoutError, id="timeout"),
        pytest.param(_replying(b"no es json"), ValueError, id="json-invalido"),
        pytest.param(_replying(b'{"choices": []}'), IndexError, id="sin-choices"),
        pytest.param(_replying(b"{}"), KeyError, id="sin-clave-choices"),
    ],
)
def test_errores_sin_clave_ni_prompt(send, cause_type: type[BaseException]) -> None:
    generator = OpenCodeChatGenerator(_SETTINGS, send=send)

    with pytest.raises(TextGenerationError) as exc_info:
        generator.generate(_PROMPT)

    error = exc_info.value
    for shown in (error.message, str(error)):
        assert _KEY not in shown
        assert _PROMPT.instructions not in shown
        assert _PROMPT.content not in shown
        assert 'no válida"' not in shown
    assert isinstance(error.__cause__, cause_type)


@pytest.mark.parametrize("status", [401, 503])
def test_error_http_nombra_el_estado(status: int) -> None:
    generator = OpenCodeChatGenerator(_SETTINGS, send=_raising(_http_error(status)))

    with pytest.raises(TextGenerationError) as exc_info:
        generator.generate(_PROMPT)

    assert str(status) in exc_info.value.message


@pytest.mark.parametrize(
    "content", ["", "   \n", None, 42], ids=["vacio", "espacios", "null", "numero"]
)
def test_respuesta_sin_texto_es_error(content: object) -> None:
    generator = OpenCodeChatGenerator(_SETTINGS, send=_replying(_response(content)))

    with pytest.raises(TextGenerationError) as exc_info:
        generator.generate(_PROMPT)

    assert _KEY not in exc_info.value.message
