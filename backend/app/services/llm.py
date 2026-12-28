"""The AI models: chat through Groq (or Gemini), and search embeddings made locally."""
import logging
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from app.core.config import settings

logger = logging.getLogger(__name__)

# Thinking counts against these. Groq's free tier allows 8,000 tokens a minute for
# question and answer together, so its limit is low.
GROQ_MAX_TOKENS = 2048
GEMINI_MAX_TOKENS = 16384
EMBEDDING_BATCH = 4  # chunks at a time; memory use grows with it
UNAVAILABLE = "The AI service is unavailable right now. Please try again."
QUOTA = (
    "The AI service's usage limit has been reached. Wait a minute and try again. "
    "If it keeps happening, the daily limit is used up."
)
TRUNCATED = "The AI's reply was cut off at its length limit. Ask for less at once."


def _status(exc: BaseException) -> Any:
    for error in (exc, exc.__cause__):
        status = getattr(error, "status_code", None) or getattr(error, "code", None)
        if status:
            return status
    return None


def _describe(exc: BaseException) -> str:
    """Exception type and status code only: a message can repeat document text."""
    status = _status(exc)
    return f"{type(exc).__name__} (status {status})" if status else type(exc).__name__


class LLMUnavailableError(RuntimeError):
    """The AI service did not give an answer."""


class LocalEmbeddings(Embeddings):
    """all-MiniLM-L6-v2, run on this machine. It reads the first 256 tokens of a chunk.

    Another model needs a new Chroma collection and every document uploaded again.
    """

    def __init__(self) -> None:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        self._model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
        self._model.DOWNLOAD_PATH = settings.model_dir_abs
        self.embed_query("ready")  # downloads the model (80 MB) the first time

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), EMBEDDING_BATCH):
            vectors += [v.tolist() for v in self._model(texts[i : i + EMBEDDING_BATCH])]
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def build_embeddings() -> Embeddings:
    return LocalEmbeddings()


def build_chat_model(model: str) -> BaseChatModel:
    """Names that start with "gemini" go to Google, and all others to Groq."""
    if model.startswith("gemini"):
        if not settings.google_api_key:
            raise ValueError(f"GOOGLE_API_KEY is not set, and {model} needs it.")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model,
            google_api_key=settings.google_api_key,
            max_output_tokens=GEMINI_MAX_TOKENS,
            max_retries=2,
            timeout=90,
        )

    if not settings.groq_api_key:
        raise ValueError(
            f"GROQ_API_KEY is not set, and {model} needs it. "
            "Create a key at https://console.groq.com/keys"
        )
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=model,
        api_key=settings.groq_api_key,
        max_tokens=GROQ_MAX_TOKENS,
        reasoning_effort="low" if model.startswith("openai/gpt-oss") else None,
        # No retries: a wait can be a minute long, and the backup model can answer now.
        max_retries=0,
        timeout=60,
    )


class LLMClient:
    def __init__(self) -> None:
        names = dict.fromkeys([settings.answer_model, settings.backup_model])
        self._models = {name: build_chat_model(name) for name in names}

    def generate(
        self, messages: list[BaseMessage], backup_first: bool = False
    ) -> tuple[str, str]:
        """Return (answer text, name of the model that wrote it)."""
        failure = UNAVAILABLE
        models = list(self._models.items())
        for name, model in reversed(models) if backup_first else models:
            try:
                reply = model.invoke(messages)
                # .text, because some models return .content as a list of blocks
                text = str(reply.text).strip()
            except Exception as exc:
                logger.warning("Model %s failed: %s", name, _describe(exc))
                if _status(exc) == 429:
                    failure = QUOTA
                continue
            # Part of an answer must not pass for the whole.
            if reply.response_metadata.get("finish_reason") in ("length", "MAX_TOKENS"):
                logger.warning("Model %s reached its output limit.", name)
                failure = TRUNCATED
                continue
            if text:
                return text, name
            logger.warning("Model %s returned an empty answer.", name)
        raise LLMUnavailableError(failure)
