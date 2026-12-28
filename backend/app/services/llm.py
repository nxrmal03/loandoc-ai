"""Gemini access: embeddings, and chat with a fallback model."""
import logging

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMUnavailableError(RuntimeError):
    """The AI service did not give an answer or an embedding."""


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
            # Only the type: the message could repeat the text that was being embedded.
            logger.warning("Embedding failed: %s", type(exc).__name__)
            raise LLMUnavailableError(
                "The AI service is unavailable right now. Please try again."
            ) from exc


def build_embeddings() -> Embeddings:
    return _GuardedEmbeddings(
        GoogleGenerativeAIEmbeddings(
            model=settings.embedding_model,
            google_api_key=settings.google_api_key,
        )
    )


def build_chat_model(model: str) -> BaseChatModel:
    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=settings.google_api_key,
        # Gemini 3 models count their thinking against this limit.
        max_output_tokens=8192,
        max_retries=2,
        timeout=90,
    )


class LLMClient:
    def __init__(self) -> None:
        names = dict.fromkeys([settings.primary_llm, settings.fallback_llm])
        self._models = {name: build_chat_model(name) for name in names}

    def generate(self, messages: list[BaseMessage]) -> tuple[str, str]:
        """Return (answer text, name of the model that wrote it)."""
        for name, model in self._models.items():
            try:
                # .text, because Gemini 3 returns .content as a list of blocks
                text = str(model.invoke(messages).text).strip()
            except Exception as exc:
                logger.warning("Model %s failed: %s", name, exc)
                continue
            if text:
                return text, name
            logger.warning("Model %s returned an empty answer.", name)
        raise LLMUnavailableError("The AI service is unavailable right now. Please try again.")
