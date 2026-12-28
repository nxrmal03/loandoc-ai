"""Gemini access: embeddings, and chat with a fallback model."""
import logging
import time
from collections.abc import Callable
from typing import Any, TypeVar

from google import genai
from google.genai.types import HttpOptions
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

from app.core.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T")

EMBEDDING_TIMEOUT_SECONDS = 60
# The whole index sits in memory, and the model's full 3072 dimensions need four
# times as much of it. Changing this means re-indexing every document.
EMBEDDING_DIMENSIONS = 768
MAX_OUTPUT_TOKENS = 16384  # Gemini 3 models count their thinking against this
UNAVAILABLE = "The AI service is unavailable right now. Please try again."
QUOTA = (
    "Gemini's usage limit has been reached. Wait a minute and try again. "
    "If it keeps happening, the daily limit is used up and resets at midnight Pacific time."
)
QUOTA_WAIT_SECONDS = 20
QUOTA_TRIES = 5
TRUNCATED = (
    "The AI's reply was cut off at its length limit. "
    "Ask for less at once, or split the document."
)


def _status(exc: BaseException) -> Any:
    return getattr(exc, "code", None) or getattr(exc.__cause__, "code", None)


def _describe(exc: BaseException) -> str:
    """Exception type and status code only: a message can repeat document text."""
    status = _status(exc)
    return f"{type(exc).__name__} (status {status})" if status else type(exc).__name__


class LLMUnavailableError(RuntimeError):
    """The AI service did not give an answer or an embedding."""


class LLMQuotaError(LLMUnavailableError):
    """A usage limit was reached. Gemini's per-minute limits clear within a minute."""

    def __init__(self) -> None:
        super().__init__(QUOTA)


def wait_out_quota(call: Callable[[], T]) -> T:
    """Repeat a call that hits a per-minute limit. For uploads, not for questions."""
    for _ in range(QUOTA_TRIES - 1):
        try:
            return call()
        except LLMQuotaError:
            time.sleep(QUOTA_WAIT_SECONDS)
    return call()


class _GuardedEmbeddings(Embeddings):
    """Reports any failure of the embedding service as LLMUnavailableError."""

    def __init__(self, inner: Embeddings) -> None:
        self._inner = inner

    def embed_query(self, text: str) -> list[float]:
        return self._call(self._inner.embed_query, text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._call(self._inner.embed_documents, texts)

    @staticmethod
    def _call(method, value):
        try:
            return method(value)
        except Exception as exc:
            logger.warning("Embedding failed: %s", _describe(exc))
            if _status(exc) == 429:
                raise LLMQuotaError from exc
            raise LLMUnavailableError(UNAVAILABLE) from exc


def build_embeddings() -> Embeddings:
    embeddings = GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.google_api_key,
        output_dimensionality=EMBEDDING_DIMENSIONS,
    )
    # langchain-google-genai 4.6.1 ignores request_options, and google-genai turns
    # httpx's own timeouts off, so the client is replaced. The unit is milliseconds.
    embeddings.client = genai.Client(
        api_key=settings.google_api_key,
        http_options=HttpOptions(
            api_version="v1beta", timeout=EMBEDDING_TIMEOUT_SECONDS * 1000
        ),
    )
    return _GuardedEmbeddings(embeddings)


def build_chat_model(model: str) -> BaseChatModel:
    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=settings.google_api_key,
        max_output_tokens=MAX_OUTPUT_TOKENS,
        max_retries=2,
        timeout=90,
    )


class LLMClient:
    def __init__(self) -> None:
        names = dict.fromkeys([settings.primary_llm, settings.fallback_llm])
        self._models = {name: build_chat_model(name) for name in names}

    def generate(self, messages: list[BaseMessage]) -> tuple[str, str]:
        """Return (answer text, name of the model that wrote it)."""
        failure = LLMUnavailableError(UNAVAILABLE)
        for name, model in self._models.items():
            try:
                reply = model.invoke(messages)
                # .text, because Gemini 3 returns .content as a list of blocks
                text = str(reply.text).strip()
            except Exception as exc:
                logger.warning("Model %s failed: %s", name, _describe(exc))
                if _status(exc) == 429:
                    failure = LLMQuotaError()
                continue
            # Part of an answer, or of a page, must not pass for the whole.
            if reply.response_metadata.get("finish_reason") == "MAX_TOKENS":
                logger.warning("Model %s reached its output limit.", name)
                failure = LLMUnavailableError(TRUNCATED)
                continue
            if text:
                return text, name
            logger.warning("Model %s returned an empty answer.", name)
        raise failure
