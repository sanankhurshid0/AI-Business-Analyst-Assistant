"""Ollama adapter for local models (Llama, Qwen, DeepSeek distills and others)."""

from typing import TYPE_CHECKING

from langchain_core.language_models.chat_models import BaseChatModel

from backend.llm.errors import LLMConfigurationError, LLMError, classify_exception
from backend.llm.langchain_provider import LangChainProvider

if TYPE_CHECKING:
    from backend.config import Settings


class OllamaProvider(LangChainProvider):
    """A model served by a local Ollama instance."""

    def __init__(self, *, model: str, base_url: str, chat_model: BaseChatModel) -> None:
        super().__init__(name="ollama", model=model, chat_model=chat_model)
        self._base_url = base_url

    @classmethod
    def from_settings(cls, settings: "Settings") -> "OllamaProvider":
        """Build the provider. Raises ``LLMConfigurationError`` if langchain-ollama is missing."""
        try:
            from langchain_ollama import ChatOllama
        except ImportError as exc:
            raise LLMConfigurationError(
                "The Ollama integration is not installed. Run: pip install -e '.[ollama]'"
            ) from exc

        chat_model = ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=settings.llm_temperature,
            reasoning=settings.ollama_reasoning,
            client_kwargs={"timeout": settings.llm_timeout_seconds},
        )
        return cls(
            model=settings.ollama_model, base_url=settings.ollama_base_url, chat_model=chat_model
        )

    def _translate(self, exc: Exception) -> LLMError:
        return classify_exception(
            exc, provider=self.name, model=self.model, base_url=self._base_url
        )
