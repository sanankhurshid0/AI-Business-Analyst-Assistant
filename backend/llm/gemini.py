"""Google Gemini adapter."""

import logging
from typing import TYPE_CHECKING

from langchain_core.language_models.chat_models import BaseChatModel

from backend.llm.errors import LLMConfigurationError, LLMError, classify_exception
from backend.llm.langchain_provider import LangChainProvider

if TYPE_CHECKING:
    from backend.config import Settings


class GeminiProvider(LangChainProvider):
    """Gemini through the Google AI Studio API (free tier or paid)."""

    def __init__(self, *, model: str, chat_model: BaseChatModel) -> None:
        super().__init__(name="gemini", model=model, chat_model=chat_model)

    @classmethod
    def from_settings(cls, settings: "Settings") -> "GeminiProvider":
        """Build the provider. Raises ``LLMConfigurationError`` if the API key is missing."""
        if settings.gemini_api_key is None:
            raise LLMConfigurationError(
                "GEMINI_API_KEY is not set. Create a key in Google AI Studio and add it to .env."
            )
        # Imported here so the Google SDK is only loaded when Gemini is actually selected.
        from langchain_google_genai import ChatGoogleGenerativeAI

        # The SDK warns on every call about function calling, which this project never uses.
        logging.getLogger("google_genai.models").setLevel(logging.ERROR)

        chat_model = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            api_key=settings.gemini_api_key,
            temperature=settings.llm_temperature,
            timeout=settings.llm_timeout_seconds,
            retries=0,  # The gateway owns the retry policy.
            thinking_budget=settings.gemini_thinking_budget,
            include_thoughts=False,
        )
        return cls(model=settings.gemini_model, chat_model=chat_model)

    def _translate(self, exc: Exception) -> LLMError:
        return classify_exception(exc, provider=self.name, model=self.model)
