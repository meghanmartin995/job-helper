"""Memoria semántica con Mem0: perfil y ofertas puntuadas, con la API de OpenCode.

Los embeddings van a la API de OpenCode y el chat de Mem0 no se usa: Mem0 se
llama sin inferencia. Los vectores van a una instancia de Qdrant propia,
separada del RAG de documentación. El contacto de contratación no entra en
ningún texto que se envíe o se guarde.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlparse

from job_helper.application.saved_offer_source import SavedOffer
from job_helper.application.semantic_memory import OfferMemory

if TYPE_CHECKING:
    from mem0 import Memory

DEFAULT_CHAT_MODEL = "opencode-go/hy4-flash"
DEFAULT_QDRANT_URL = "http://127.0.0.1:6334"
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMS = 1536
COLLECTION_NAME = "job_helper_memory"
PROFILE_USER_ID = "job-helper-profile"
OFFERS_USER_ID = "job-helper-offers"
MEM0_SUBDIR = "mem0"
MEM0_HISTORY_FILE = "mem0_history.db"
# Tope de `get_all` de Mem0: no pagina, así que el borrado lista hasta este número.
_LIST_LIMIT = 10_000
_TITLE_PREFIX = "Título: "
_DESCRIPTION_PREFIX = "Descripción: "
_NO_DESCRIPTION = "Sin descripción."


class AiSettingsError(Exception):
    """Falta una variable de la API de OpenCode. Nombra la variable, no su valor."""


class SemanticMemoryError(Exception):
    """Error técnico de la memoria. No incluye la clave, el perfil ni la oferta."""


@dataclass(frozen=True, slots=True)
class AiSettings:
    """Configuración de la API de OpenCode y de Qdrant para la memoria.

    La clave va con `repr=False` para que no aparezca en logs ni en errores.
    """

    base_url: str
    api_key: str = field(repr=False)
    chat_model: str = DEFAULT_CHAT_MODEL
    embedding_model: str = field(default=EMBEDDING_MODEL, init=False)
    qdrant_url: str = DEFAULT_QDRANT_URL

    def __post_init__(self) -> None:
        """Valida las URLs antes de que cualquier caso de uso abra LinkedIn.

        La validación no abre red: solo mira el esquema y el host. Los mensajes
        nombran el campo y nunca su valor.
        """
        if not _is_http_url(self.base_url):
            raise AiSettingsError(
                "OPENCODE_BASE_URL no es una URL http o https válida."
            )
        if not _is_http_url(self.qdrant_url):
            raise AiSettingsError("qdrant_url no es una URL http o https válida.")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> AiSettings:
        """Lee `OPENCODE_BASE_URL`, `OPENCODE_API_KEY` y `OPENCODE_CHAT_MODEL`.

        `OPENCODE_CHAT_MODEL` vale `opencode-go/hy4-flash` si no se define.
        """
        env = os.environ if environ is None else environ
        base_url = _required(env, "OPENCODE_BASE_URL")
        api_key = _required(env, "OPENCODE_API_KEY")
        chat_model = env.get("OPENCODE_CHAT_MODEL", "").strip() or DEFAULT_CHAT_MODEL
        return cls(base_url=base_url, api_key=api_key, chat_model=chat_model)


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise AiSettingsError(f"Falta la variable {name}.")
    return value


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.hostname)


class _Mem0Client(Protocol):
    """Lo que la memoria usa de Mem0; `mem0.Memory` lo cumple de forma estructural."""

    def add(
        self,
        messages: list[dict[str, str]],
        *,
        user_id: str,
        metadata: dict[str, Any] | None = None,
        infer: bool = True,
    ) -> Any: ...

    def delete_all(self, *, user_id: str) -> Any: ...

    def get_all(
        self,
        *,
        filters: dict[str, Any],
        top_k: int,
        show_expired: bool = False,
    ) -> Any: ...

    def delete(self, memory_id: str) -> Any: ...


class Mem0SemanticMemory:
    """Satisface los puertos `SemanticMemory` y `SavedOfferSource` de forma estructural.

    Recibe un objeto de Mem0 ya construido. `history_db_path` es el historial
    SQLite de Mem0: el borrado de ofertas quita ahí sus filas, porque Mem0 no
    tiene API para ello. `clock` fija `saved_at`. Los fallos se relanzan como
    `SemanticMemoryError` sin la causa original, que puede llevar el texto.
    """

    def __init__(
        self,
        memory: _Mem0Client,
        *,
        history_db_path: Path | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._memory = memory
        self._history_db_path = history_db_path
        self._clock = clock if clock is not None else _utc_now

    def remember_profile(self, text: str) -> None:
        """Borra el registro previo del perfil y guarda `text` sin inferencia."""
        try:
            self._memory.delete_all(user_id=PROFILE_USER_ID)
            result = self._memory.add(
                [{"role": "user", "content": text}],
                user_id=PROFILE_USER_ID,
                infer=False,
            )
        except Exception as cause:
            raise _memory_error("el perfil", cause) from None
        _stored_or_raise(result, "el perfil")

    def remember_offer(self, record: OfferMemory) -> None:
        """Guarda la oferta puntuada, sin contacto de contratación.

        A la API de OpenCode van solo el título y la descripción, en el texto.
        El ID de LinkedIn, la empresa, la URL, el total y la fecha de guardado
        (`saved_at`, UTC, ISO 8601) van como metadatos locales de Mem0.
        """
        saved_at = _format_utc(self._clock())
        try:
            result = self._memory.add(
                [{"role": "user", "content": _offer_text(record)}],
                user_id=OFFERS_USER_ID,
                metadata={
                    "linkedin_id": record.linkedin_id,
                    "company": record.company,
                    "url": record.url,
                    "total": record.total,
                    "saved_at": saved_at,
                },
                infer=False,
            )
        except Exception as cause:
            raise _memory_error("la oferta", cause) from None
        _stored_or_raise(result, "la oferta")

    def forget_offers_saved_before(self, cutoff: datetime) -> int:
        """Suprime las ofertas con `saved_at` anterior a `cutoff`.

        Por cada oferta: borra su vector en Qdrant con `delete` y quita sus
        filas del historial de Mem0 (`memory_id`). Las ofertas sin `saved_at`
        legible no se tocan ni se cuentan. El perfil no entra en el filtro.
        Un fallo a mitad deja suprimidas las ya borradas; repetir es seguro.
        """
        removed = 0
        try:
            listed = self._memory.get_all(
                filters={"user_id": OFFERS_USER_ID},
                top_k=_LIST_LIMIT,
                show_expired=True,
            )
            for item in _items(listed):
                saved_at = _saved_at(item)
                if saved_at is None or saved_at >= cutoff:
                    continue
                self._memory.delete(item["id"])
                self._forget_history(item["id"])
                removed += 1
        except Exception as cause:
            raise SemanticMemoryError(
                "La memoria semántica no pudo borrar las ofertas antiguas "
                f"({type(cause).__name__})."
            ) from None
        return removed

    def load_saved_offers(self, *, saved_since: datetime) -> tuple[SavedOffer, ...]:
        """Devuelve las ofertas con `saved_at` legible desde `saved_since`.

        Lee de Mem0, sin enviar nada a la API, el texto y los metadatos de cada
        oferta. El título y la descripción salen del texto guardado, la inversa
        de `_offer_text`. Se descartan los elementos sin texto, sin
        `linkedin_id`, con un texto que no empieza por el título o con
        `saved_at` sin zona, y los bloqueados. De un ID repetido cuenta la
        copia más reciente. El orden es de la más reciente a la más antigua.
        """
        try:
            listed = self._memory.get_all(
                filters={"user_id": OFFERS_USER_ID},
                top_k=_LIST_LIMIT,
                show_expired=True,
            )
            items = _items(listed)
        except Exception as cause:
            raise SemanticMemoryError(
                "La memoria semántica no pudo listar las ofertas guardadas "
                f"({type(cause).__name__})."
            ) from None

        latest: dict[str, SavedOffer] = {}
        for item in items:
            offer = _saved_offer(item)
            if offer is None or offer.saved_at < saved_since:
                continue
            current = latest.get(offer.linkedin_id)
            if current is None or offer.saved_at > current.saved_at:
                latest[offer.linkedin_id] = offer
        return tuple(
            sorted(latest.values(), key=lambda offer: offer.saved_at, reverse=True)
        )

    def _forget_history(self, memory_id: str) -> None:
        """Quita del historial SQLite de Mem0 las filas de `memory_id`.

        Mem0 no expone el historial por API; la tabla `history` existe desde
        `mem0ai==2.2.1` (mem0/memory/storage.py). Si no hay archivo o tabla, no
        hay nada que quitar.
        """
        path = self._history_db_path
        if path is None or not path.exists():
            return
        connection = sqlite3.connect(path)
        try:
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='history'"
            ).fetchone()
            if exists:
                connection.execute(
                    "DELETE FROM history WHERE memory_id = ?", (memory_id,)
                )
                connection.commit()
        finally:
            connection.close()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_utc(moment: datetime) -> str:
    """ISO 8601 en UTC con sufijo `Z`, sin fracciones de segundo."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _items(listed: Any) -> list[Mapping[str, Any]]:
    results = listed.get("results") if isinstance(listed, Mapping) else None
    if not isinstance(results, list):
        raise SemanticMemoryError(
            "La memoria semántica no devolvió la lista de ofertas."
        )
    return [item for item in results if isinstance(item, Mapping) and item.get("id")]


def _saved_at(item: Mapping[str, Any]) -> datetime | None:
    """Lee `saved_at` de los metadatos; None si falta, no se lee o no tiene zona."""
    metadata = item.get("metadata")
    if not isinstance(metadata, Mapping):
        return None
    raw = metadata.get("saved_at")
    if not isinstance(raw, str):
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _offer_text(record: OfferMemory) -> str:
    """Texto de la oferta que se envía a la API: solo título y descripción."""
    description = record.description or _NO_DESCRIPTION
    return "\n".join(
        [f"{_TITLE_PREFIX}{record.title}", f"{_DESCRIPTION_PREFIX}{description}"]
    )


def _saved_offer(item: Mapping[str, Any]) -> SavedOffer | None:
    """Oferta guardada de un elemento de Mem0, o None si no se puede leer."""
    saved_at = _saved_at(item)
    metadata = item.get("metadata")
    text = item.get("memory")
    if saved_at is None or not isinstance(metadata, Mapping):
        return None
    linkedin_id = metadata.get("linkedin_id")
    if not isinstance(linkedin_id, str) or not linkedin_id.strip():
        return None
    parsed = _parse_offer_text(text)
    if parsed is None:
        return None
    title, description = parsed
    company = metadata.get("company")
    return SavedOffer(
        linkedin_id=linkedin_id,
        title=title,
        company=company if isinstance(company, str) else "",
        description=description,
        saved_at=saved_at,
    )


def _parse_offer_text(text: Any) -> tuple[str, str | None] | None:
    """Título y descripción del texto de `_offer_text`; None si no encaja."""
    if not isinstance(text, str) or not text.startswith(_TITLE_PREFIX):
        return None
    title_line, _, rest = text.partition("\n")
    title = title_line.removeprefix(_TITLE_PREFIX).strip()
    if not title:
        return None
    if not rest.startswith(_DESCRIPTION_PREFIX):
        return title, None
    description = rest.removeprefix(_DESCRIPTION_PREFIX).strip()
    if not description or description == _NO_DESCRIPTION:
        return title, None
    return title, description


def _memory_error(subject: str, cause: BaseException) -> SemanticMemoryError:
    return SemanticMemoryError(
        f"La memoria semántica no pudo guardar {subject} ({type(cause).__name__})."
    )


def _stored_or_raise(result: Any, subject: str) -> None:
    """Falla si Mem0 no devuelve ningún resultado con ID para el dato guardado."""
    results = result.get("results") if isinstance(result, Mapping) else None
    if not isinstance(results, list) or not any(
        isinstance(item, Mapping) and item.get("id") for item in results
    ):
        raise SemanticMemoryError(
            f"La memoria semántica no confirmó que guardó {subject}."
        )


def build_mem0_memory(settings: AiSettings, *, data_dir: Path) -> Memory:
    """Construye Mem0 con la API de OpenCode para la configuración del chat
    y los embeddings, y Qdrant.

    La carpeta de Mem0 (`config.json` y el resto de sus artefactos) es
    `data_dir/mem0` y el historial es `data_dir/MEM0_HISTORY_FILE` (RF-03,
    RF-24). Ninguno cae en `~/.mem0/` ni en el directorio de trabajo. La
    telemetría se desactiva (RF-25).

    `data_dir` debe ser absoluto. Si no se puede crear la carpeta, el `OSError`
    se relanza como `SemanticMemoryError` sin la ruta y sin causa encadenada
    (`from None`).
    """
    if not data_dir.is_absolute():
        raise SemanticMemoryError("La carpeta de datos de la memoria no es absoluta.")
    mem0_dir = data_dir / MEM0_SUBDIR
    try:
        mem0_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise SemanticMemoryError(
            "No se pudo crear la carpeta de la memoria semántica."
        ) from None
    memory_class = _load_mem0_class(mem0_dir)

    api = {"api_key": settings.api_key, "openai_base_url": settings.base_url}
    config = {
        "history_db_path": str(data_dir / MEM0_HISTORY_FILE),
        "llm": {
            "provider": "openai",
            "config": {"model": settings.chat_model, **api},
        },
        "embedder": {
            "provider": "openai",
            "config": {
                "model": settings.embedding_model,
                "embedding_dims": EMBEDDING_DIMS,
                **api,
            },
        },
        "vector_store": {
            "provider": "qdrant",
            "config": {
                "collection_name": COLLECTION_NAME,
                "embedding_model_dims": EMBEDDING_DIMS,
                "url": settings.qdrant_url,
            },
        },
    }
    return memory_class.from_config(config)


def _load_mem0_class(mem0_dir: Path) -> type[Memory]:
    """Importa `Memory` con `MEM0_DIR` y `MEM0_TELEMETRY` ya fijados.

    Mem0 lee `MEM0_TELEMETRY` y `MEM0_DIR` en su primera importación del proceso
    (mem0/memory/telemetry.py y mem0/memory/setup.py). Por eso el import va aquí
    y no en la cabecera del módulo: importar `job_helper` no crea ficheros de
    Mem0 ni carga `mem0`. La asignación es directa, sin depender del entorno de
    la persona (RF-25, RF-28).

    Limitación: la primera composición del proceso fija la carpeta. Una
    composición posterior con otro `data_dir` reutiliza el módulo ya importado,
    así que la carpeta de `config.json` sigue siendo la primera.
    """
    os.environ["MEM0_TELEMETRY"] = "False"
    os.environ["MEM0_DIR"] = str(mem0_dir)
    from mem0 import Memory as MemoryClass

    return MemoryClass
