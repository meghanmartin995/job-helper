"""Generador de texto con el modelo de chat de la API de OpenCode.

Llama a la API compatible con OpenAI (`/chat/completions`) con la biblioteca
estándar. Los mensajes de error no incluyen la clave, el prompt ni el cuerpo
de la respuesta; cuando hay excepción de origen, la causa va en `__cause__`.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from job_helper.application.text_generator import TextGenerationError
from job_helper.domain.tailoring_prompt import TailoringPrompt
from job_helper.infrastructure.ai.semantic_memory import AiSettings

DEFAULT_TIMEOUT = 120.0

_HTTP_STATUS_MESSAGE = "La API de OpenCode respondió con el estado HTTP {status}."
_NETWORK_MESSAGE = "No se pudo conectar con la API de OpenCode."
_INVALID_RESPONSE_MESSAGE = "La API de OpenCode devolvió una respuesta no válida."
_EMPTY_RESPONSE_MESSAGE = "La API de OpenCode devolvió una respuesta sin texto."

Send = Callable[[urllib.request.Request, float], bytes]


def _send_with_urlopen(request: urllib.request.Request, timeout: float) -> bytes:
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class OpenCodeChatGenerator:
    """Satisface el puerto `TextGenerator` con el modelo de `OPENCODE_CHAT_MODEL`."""

    def __init__(
        self,
        settings: AiSettings,
        *,
        send: Send | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self._settings = settings
        self._send = send if send is not None else _send_with_urlopen
        self._timeout = timeout

    def __repr__(self) -> str:
        return f"{type(self).__name__}(chat_model={self._settings.chat_model!r})"

    def generate(self, prompt: TailoringPrompt) -> str:
        request = self._build_request(prompt)
        try:
            raw = self._send(request, self._timeout)
        except urllib.error.HTTPError as cause:
            raise TextGenerationError(
                message=_HTTP_STATUS_MESSAGE.format(status=cause.code),
                cause=cause,
            ) from cause
        except (urllib.error.URLError, TimeoutError, OSError) as cause:
            raise TextGenerationError(message=_NETWORK_MESSAGE, cause=cause) from cause

        return _first_message_text(raw)

    def _build_request(self, prompt: TailoringPrompt) -> urllib.request.Request:
        body = {
            "model": self._settings.chat_model,
            "messages": [
                {"role": "system", "content": prompt.instructions},
                {"role": "user", "content": prompt.content},
            ],
            "temperature": 0,
        }
        return urllib.request.Request(
            self._settings.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._settings.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )


def _first_message_text(raw: bytes) -> str:
    try:
        payload: Any = json.loads(raw)
    except (ValueError, TypeError) as cause:
        raise TextGenerationError(
            message=_INVALID_RESPONSE_MESSAGE, cause=cause
        ) from cause

    try:
        text = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as cause:
        raise TextGenerationError(
            message=_EMPTY_RESPONSE_MESSAGE, cause=cause
        ) from cause

    if not isinstance(text, str) or not text.strip():
        raise TextGenerationError(message=_EMPTY_RESPONSE_MESSAGE)
    return text
